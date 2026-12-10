#!/usr/bin/env python3
"""selftest-zdict-worktree.py — gate-of-the-gate for the tk2/tk7/tk8/tk9/tk10/tk11/tk13/tk6/tk12/tk14-tk18 layer.

Covers the internal primitives (worktree lifecycle, sync lock, fetch-under-lock,
LocalDictBase define/resolve, divergent/stale recompute) at the git-visible-
outcome level, *and* the MCP seams tk8/tk10/tk14-tk16 wired — ``sync_base``,
``propose_add``/``propose_revise``, and the read tools ``lookup``/``list_domain``/
``scan``/``search_by_state``/``review_diff`` — driven against
``ZDICT_REPO``=temp (+ ``ZDICT_ACTOR``) so the real git behavior is exercised
without touching the caller's clone. (tk1/tk2 alone exposed no seam; that changed
once handlers landed. ``open_pr`` etc. stay not_implemented until tk18.)

Everything runs against throwaway temp repos — **never the real clone**. The
final guard asserts the real repo still has no ``.git/zdict`` side effects.

Prior art: mirrors ``selftest-check-dictionary.py`` (build fixtures in temp
dirs, assert the outcome, exit non-zero on any violation).

Run: python3 scripts/selftest-zdict-worktree.py
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import date
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent / "zdict-mcp"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR))

import actor  # noqa: E402
import base  # noqa: E402
import flags  # noqa: E402
import lock  # noqa: E402
import pr  # noqa: E402
import propose  # noqa: E402
import read  # noqa: E402
import server  # noqa: E402
import sync  # noqa: E402
import tools  # noqa: E402
import worktree  # noqa: E402

try:
    import fcntl  # noqa: E402
    _HAS_FCNTL = True
except ImportError:  # pragma: no cover — Windows
    _HAS_FCNTL = False

_CFG_DIR = Path(tempfile.mkdtemp(prefix="zdict-cfg-"))
_CFG = _CFG_DIR / "gitconfig"
_CFG.write_text("")  # a real, writable file — git may lock/write global config

GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_CONFIG_GLOBAL": str(_CFG), "GIT_CONFIG_SYSTEM": str(_CFG),
}

_failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok  - {name}")
    else:
        print(f"  FAIL- {name}  {detail}")
        _failures.append(name)


def _raises(exc, fn, *a, **k):
    try:
        fn(*a, **k)
        return False
    except exc:
        return True


def g(args, cwd, *, check_ok=True, stdin=None):
    proc = subprocess.run(["git", *args], cwd=str(cwd), env=GIT_ENV,
                          capture_output=True, text=True, input=stdin)
    if check_ok and proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc


def make_fixture(root):
    """origin.git (bare) + repo (clone tracking it, tagged ``base``) + a way to
    add an upstream commit. Returns dict of paths."""
    origin = Path(root) / "origin.git"
    repo = Path(root) / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    (repo / "a.md").write_text("first\n")
    g(["add", "a.md"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["tag", "base"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["push", "-q", "origin", "base"], cwd=repo)
    return {"origin": origin, "repo": repo}


def add_upstream_commit(root):
    """Clone origin, commit a unique file, push → origin/main moves ahead of
    ``repo``. Returns the new upstream sha. (Unique filename so repeated calls
    always produce a real commit rather than 'nothing to commit'.)"""
    work2 = Path(root) / "work2"
    g(["clone", "-q", "file://" + str(Path(root) / "origin.git"), str(work2)], cwd=root)
    fname = f"upstream-{uuid.uuid4().hex[:8]}.md"
    (work2 / fname).write_text(f"{fname}\n")
    g(["add", fname], cwd=work2)
    g(["commit", "-q", "-m", f"upstream {fname}"], cwd=work2)
    g(["push", "-q", "origin", "main"], cwd=work2)
    sha = g(["rev-parse", "HEAD"], cwd=work2).stdout.strip()
    shutil.rmtree(work2, ignore_errors=True)
    return sha


# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk2-") as tmp:
    root = Path(tmp)
    fx = make_fixture(root)
    repo = fx["repo"]

    # --- 1. ensure_worktree: attach from base_ref (a param, not resolved here) ---
    binding = actor.resolve_binding("human:alice", repo_root=repo)
    # worktree path is under the temp repo's .git — verify it's the derived one.
    check("binding.worktree is under temp repo", str(binding.worktree).startswith(str(repo)),
          binding.worktree)
    check("not attached yet", not worktree.worktree_exists(binding, repo_root=repo))
    check("branch absent yet", not worktree.branch_exists(binding.branch, repo_root=repo))

    res = worktree.ensure_worktree(binding, "base", repo_root=repo)
    check("ensure created=True", res["created"] is True, str(res))
    check("ensure attached", worktree.worktree_exists(binding, repo_root=repo))
    check("branch now exists", worktree.branch_exists(binding.branch, repo_root=repo))
    check("worktree dir on disk", Path(binding.worktree).is_dir(), binding.worktree)

    # branch starts at base tag's commit.
    wt_head = g(["rev-parse", "HEAD"], cwd=Path(binding.worktree)).stdout.strip()
    base_sha = g(["rev-parse", "base"], cwd=repo).stdout.strip()
    check("branch starts at base_ref", wt_head == base_sha, f"{wt_head} != {base_sha}")

    # --- 2. idempotent: a second ensure is a no-op ---
    res2 = worktree.ensure_worktree(binding, "base", repo_root=repo)
    check("ensure idempotent", res2["created"] is False and res2["reason"] == "already-attached",
          str(res2))

    # --- 3. list reflects the worktree + branch ---
    listed = worktree.worktree_list(repo_root=repo)
    check("worktree_list includes actor branch",
          any(b == f"refs/heads/{binding.branch}" for _p, b in listed), str(listed))

    # --- 4. remove is explicit; branch survives (remove != delete branch) ---
    rm = worktree.remove_worktree(binding, repo_root=repo)
    check("remove ok", rm["removed"] is True)
    check("worktree gone", not worktree.worktree_exists(binding, repo_root=repo))
    check("branch still exists after remove",
          worktree.branch_exists(binding.branch, repo_root=repo))

    # re-attach (branch already exists → add without -b), then prune.
    res3 = worktree.ensure_worktree(binding, "base", repo_root=repo)
    check("re-attach existing branch ok", res3["created"] is True, str(res3))
    pruned = worktree.prune_worktrees(repo_root=repo)
    check("prune ok", pruned["pruned"] is True)

    # --- 5. agent id uses the same machinery, different kind ---
    ab = actor.resolve_binding("agent:claude", repo_root=repo)
    check("agent branch differs", ab.branch == "zdict/agent/claude" and ab.branch != binding.branch)
    worktree.ensure_worktree(ab, "base", repo_root=repo)
    check("agent worktree attached", worktree.worktree_exists(ab, repo_root=repo))
    worktree.remove_worktree(ab, repo_root=repo)

    # --- 6. sync lock: fcntl mutual exclusion (POSIX) ---
    lp = lock.lock_path(repo)
    check("lock path under .git", str(lp).startswith(str(repo / ".git")), str(lp))
    if _HAS_FCNTL:
        with lock.sync_lock(repo):
            check("lock file created", lp.exists(), str(lp))
            fd2 = os.open(str(lp), os.O_RDWR)
            blocked = False
            try:
                try:
                    fcntl.flock(fd2, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    blocked = True
                check("sync_lock mutually excludes", blocked, "second LOCK_EX unexpectedly succeeded")
            finally:
                os.close(fd2)
        # after release, a fresh acquire must succeed.
        with lock.sync_lock(repo):
            check("re-acquire after release", True)

    # --- 7. lockfile backend (force the Windows fallback on POSIX) ---
    lfb = lock.lock_path(repo / "lf")
    with lock.sync_lock(repo / "lf", backend="lockfile"):
        check("lockfile backend holds", lfb.exists(), str(lfb))
    check("lockfile backend releases", not lfb.exists(), str(lfb))

    # --- 8. sync_fetch runs under the lock and actually advances origin/main ---
    old_remote = g(["rev-parse", "origin/main"], cwd=repo).stdout.strip()
    new_sha = add_upstream_commit(root)
    proc = sync.sync_fetch(repo_root=repo, remote="origin")
    check("sync_fetch rc 0", proc.returncode == 0, proc.stderr)
    got_remote = g(["rev-parse", "origin/main"], cwd=repo).stdout.strip()
    check("sync_fetch advanced origin/main", got_remote == new_sha,
          f"{got_remote} != {new_sha}")
    check("sync_fetch created lock file", lock.lock_path(repo).exists(), "no sync.lock")

    # base tag / local main must be untouched by a bare fetch (tk2 never advances base)
    check("local main unchanged by fetch",
          g(["rev-parse", "main"], cwd=repo).stdout.strip() == old_remote,
          "tk2 must not move base/main")

    # =====================================================================
    # tk7 — LocalDictBase definition + resolve (no creation, no advance)
    # =====================================================================

    # 9. absent before init: tk7 never materializes the ref.
    check("resolve_base raises when absent",
          _raises(base.BaseAbsentError, base.resolve_base, repo))

    # is_base_ref classification: only the base branch, not actor branches/tags.
    check("is_base_ref(zdict/base)", base.is_base_ref(base.BASE_REF_NAME))
    check("is_base_ref(qualified)", base.is_base_ref("refs/heads/zdict/base"))
    check("is_base_ref rejects actor branch", not base.is_base_ref("zdict/human/alice"))
    check("is_base_ref rejects a literal 'base' tag", not base.is_base_ref("base"))
    check("is_base_ref rejects None", not base.is_base_ref(None))

    # materialize zdict/base as tk8's sync_base *would* — not via tk7.
    g(["branch", base.BASE_REF_NAME, "base"], cwd=repo)
    br = base.resolve_base(repo_root=repo)
    check("resolve_base name", br.name == "zdict/base", br.name)
    check("resolve_base sha == base commit", br.sha == base_sha, br.sha)
    check("BaseRef.to_dict", br.to_dict() == {"name": "zdict/base", "sha": base_sha},
          str(br.to_dict()))

    # 10. upstream default mapping (origin/HEAD -> branch short name).
    # clone records origin/HEAD; our fixture used init+push, so set it as clone would.
    g(["symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"], cwd=repo)
    up = base.upstream_default_ref(repo_root=repo)
    check("upstream_default_ref == main", up == "main", str(up))
    # unresolved origin/HEAD -> None (a fresh temp repo without the symbolic ref).
    norepo = Path(tmp) / "nohead"
    norepo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=norepo)
    (norepo / "x").write_text("x\n")
    g(["add", "x"], cwd=norepo)
    g(["commit", "-q", "-m", "c"], cwd=norepo)
    check("upstream_default_ref None when unresolved",
          base.upstream_default_ref(repo_root=norepo) is None)

    # =====================================================================
    # tk8 — sync_base advance (unit do_sync_base + MCP seam via ZDICT_REPO)
    # =====================================================================

    # 11. unit: fast-forward (base @ base_sha is ancestor of origin/main @ new_sha).
    rep = sync.do_sync_base(repo_root=repo)
    check("sync_base fast-forward",
          rep["advanced"] is True and rep["created"] is False
          and rep["from"] == base_sha and rep["to"] == new_sha and rep["upstream"] == "main",
          str(rep))
    check("zdict/base moved to new_sha",
          g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == new_sha)

    rep_again = sync.do_sync_base(repo_root=repo)
    check("sync_base already up to date",
          rep_again["already_up_to_date"] is True and rep_again["advanced"] is False,
          str(rep_again))

    # init path: remove the ref, sync_base re-creates it.
    g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
    rep_init = sync.do_sync_base(repo_root=repo)
    check("sync_base inits when absent",
          rep_init["created"] is True and rep_init["from"] is None
          and rep_init["to"] == new_sha, str(rep_init))

    # divergence: base at an orphan commit is NOT an ancestor of upstream → refuse, no force.
    empty_tree = g(["mktree"], cwd=repo, stdin="").stdout.strip()
    orphan = g(["commit-tree", empty_tree, "-m", "orphan"], cwd=repo, stdin="").stdout.strip()
    g(["update-ref", base.BASE_BRANCH_FULL, orphan], cwd=repo)
    try:
        sync.do_sync_base(repo_root=repo)
        check("sync_base refuses non-ff", False, "no exception raised")
    except sync.BaseDiverged:
        check("sync_base refuses non-ff", True)
    check("base unchanged after refusal",
          g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == orphan,
          "must never force/rewind base")

    # restore base == new_sha (ancestor) for the seam advance.
    g(["update-ref", base.BASE_BRANCH_FULL, new_sha], cwd=repo)

    # 12. MCP seam: tools/call sync_base against ZDICT_REPO=repo with a bound actor.
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    bound = {"ok": True, "actor": "human:alice", "kind": "human", "id": "alice",
             "branch": "zdict/human/alice",
             "worktree": str(repo / ".git/zdict/worktrees/human-alice")}
    new_sha2 = add_upstream_commit(root)
    call = server.handle_message(
        {"jsonrpc": "2.0", "id": 20, "method": "tools/call",
         "params": {"name": "sync_base", "arguments": {}}}, bound)
    body = call["result"]
    payload = json.loads(body["content"][0]["text"])
    check("seam sync_base isError False", body.get("isError") is False, str(body))
    check("seam sync_base advanced", payload.get("ok") is True and payload.get("advanced") is True
          and payload.get("to") == new_sha2, str(payload))
    check("seam base ref now new_sha2",
          g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == new_sha2)

    # unbound write (sync_base is a write tool) -> actor_not_bound (server gate).
    call_nb = server.handle_message(
        {"jsonrpc": "2.0", "id": 21, "method": "tools/call",
         "params": {"name": "sync_base", "arguments": {}}},
        {"ok": False, "error": "ZDICT_ACTOR is not set"})
    check("seam unbound sync_base -> actor_not_bound",
          call_nb["result"].get("isError") is True
          and server.ACTOR_NOT_BOUND_CODE in call_nb["result"]["content"][0]["text"],
          str(call_nb))

    if _saved_repo is None:
        os.environ.pop("ZDICT_REPO", None)
    else:
        os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk9 — divergent/stale recompute (pure git; folded into sync_base's report)
# ===========================================================================
# Fresh, isolated fixture: base has two units (token, afk); alice/claude both
# rewrite token *differently* (divergent); bob rewrites afk, then upstream moves
# afk (bob goes stale); carol only touches a non-dictionary file (ignored). All
# temp — the real repo is never written.
def _mk_unit(repo, domain, slug, en):
    d = repo / "dictionary" / domain / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "sense.json").write_text(json.dumps({"id": f"{domain}/{slug}", "domain": domain}))
    (d / "en.md").write_text(en)


def _commit_on(repo, branch, from_ref, files):
    """Create ``branch`` at ``from_ref``, write ``files`` (rel->text), commit,
    detach HEAD so later branch work is independent."""
    g(["checkout", "-q", "-b", branch, from_ref], cwd=repo)
    for rel, txt in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(txt)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", f"{branch} change"], cwd=repo)
    g(["checkout", "-q", "--detach"], cwd=repo)


def _with_gate_layout(repo):
    """Seed a fixture with the repo files the structural gate reads (schema +
    domains.json). Since tk13 the append gate validates the FULL worktree tree,
    so every fixture that drives a real propose needs the same layout as the
    real repo (which CI guarantees)."""
    (repo / "schema").mkdir(exist_ok=True)
    shutil.copy(REPO_ROOT / "schema" / "sense.schema.json", repo / "schema")
    shutil.copy(REPO_ROOT / "schema" / "facet.schema.json", repo / "schema")
    if not (repo / "domains.json").exists():
        (repo / "domains.json").write_text(json.dumps(
            {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))


with tempfile.TemporaryDirectory(prefix="zdict-tk9-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    _mk_unit(repo, "ai-coding", "token", "original\n")
    _mk_unit(repo, "ai-coding", "afk", "original\n")
    (repo / "a.md").write_text("base\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["tag", "base"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "base"], cwd=repo)

    # two actors rewrite the SAME unit (token) with DIFFERENT content -> divergent
    _commit_on(repo, "zdict/human/alice", "base",
               {"dictionary/ai-coding/token/en.md": "alice version\n"})
    _commit_on(repo, "zdict/agent/claude", "base",
               {"dictionary/ai-coding/token/en.md": "claude version\n"})
    # bob rewrites afk (a unit upstream will also move) -> stale candidate
    _commit_on(repo, "zdict/human/bob", "base",
               {"dictionary/ai-coding/afk/en.md": "bob version\n"})
    # carol only touches a non-dictionary file -> never a unit, never flagged
    _commit_on(repo, "zdict/human/carol", "base", {"a.md": "carol note\n"})

    old_base = g(["rev-parse", "base"], cwd=repo).stdout.strip()

    # --- pure-unit helpers (called directly, no git-side effects) ---
    check("unit_of collapses to sense dir",
          flags.unit_of("dictionary/ai-coding/token/en.md") == "dictionary/ai-coding/token")
    check("unit_of drops non-dictionary path", flags.unit_of("schema/x.json") is None)
    check("unit_of drops too-shallow dictionary path",
          flags.unit_of("dictionary/ai-coding") is None)
    check("changed_units ignores non-units",
          flags.changed_units(repo, "base", "zdict/human/carol") == set())
    check("changed_units maps facet to unit",
          flags.changed_units(repo, "base", "zdict/human/alice")
          == {"dictionary/ai-coding/token"})

    # --- branch enumeration excludes base, keeps actors (not main) ---
    abs_ = sorted(flags.list_actor_branches(repo))
    check("list_actor_branches == 4 actors, no zdict/base, no main",
          abs_ == ["zdict/agent/claude", "zdict/human/alice", "zdict/human/bob",
                   "zdict/human/carol"], str(abs_))

    # --- divergent: token on alice+claude (afk/carol absent) ---
    div = flags.compute_divergent(repo, old_base)
    div_units = {d["unit"]: d["branches"] for d in div}
    check("divergent has exactly token", set(div_units) == {"dictionary/ai-coding/token"},
          str(div))
    check("divergent token branches == alice,claude",
          div_units.get("dictionary/ai-coding/token")
          == ["zdict/agent/claude", "zdict/human/alice"], str(div))

    # --- identical rewrites are NOT divergent ---
    dup = root / "dup"
    g(["init", "-q", "-b", "main", str(dup)], cwd=root)
    _mk_unit(dup, "d", "u", "orig\n")
    (dup / "x.md").write_text("x\n")
    g(["add", "-A"], cwd=dup)
    g(["commit", "-q", "-m", "base"], cwd=dup)
    g(["tag", "base"], cwd=dup)
    _commit_on(dup, "zdict/human/a1", "base", {"dictionary/d/u/en.md": "same\n"})
    _commit_on(dup, "zdict/human/a2", "base", {"dictionary/d/u/en.md": "same\n"})
    check("identical unit content is not divergent",
          flags.compute_divergent(dup, g(["rev-parse", "base"], cwd=dup).stdout.strip()) == [],
          "same blob on 2 branches must not count as divergent")

    # --- stale before sync_base: none, base has not moved ---
    check("no stale while base is at fork point",
          flags.compute_stale(repo, old_base) == [], str(flags.compute_stale(repo, old_base)))

    # --- upstream advances origin/main by moving afk, then sync_base ff ---
    g(["checkout", "-q", "main"], cwd=repo)
    (repo / "dictionary" / "ai-coding" / "afk" / "en.md").write_text("upstream afk\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "upstream moves afk"], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    new_base = g(["rev-parse", "main"], cwd=repo).stdout.strip()
    g(["checkout", "-q", "--detach"], cwd=repo)

    # stale now: bob changed afk AND afk moved upstream (alice/claude/carol clean)
    stale = flags.compute_stale(repo, new_base)
    stale_by = {s["branch"]: s["units"] for s in stale}
    check("stale is exactly bob/afk",
          set(stale_by) == {"zdict/human/bob"}
          and stale_by.get("zdict/human/bob") == ["dictionary/ai-coding/afk"],
          str(stale))

    # --- sync_base report carries both flags (spec acceptance #23) ---
    rep = sync.do_sync_base(repo_root=repo, upstream="main")
    check("sync_base still fast-forwards base",
          rep["advanced"] is True and rep["to"] == new_base
          and g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == new_base,
          str(rep))
    check("sync_base report carries divergent list",
          isinstance(rep.get("divergent"), list)
          and {d["unit"] for d in rep["divergent"]} == {"dictionary/ai-coding/token"},
          str(rep.get("divergent")))
    check("sync_base report carries stale list",
          isinstance(rep.get("stale"), list)
          and [s["branch"] for s in rep["stale"]] == ["zdict/human/bob"],
          str(rep.get("stale")))

    # --- MCP seam: tools/call sync_base returns flags in the JSON payload ---
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    bound = {"ok": True, "actor": "human:alice", "kind": "human", "id": "alice",
             "branch": "zdict/human/alice",
             "worktree": str(repo / ".git/zdict/worktrees/human-alice")}
    # advance once more so the seam path exercises the advanced case
    g(["checkout", "-q", "main"], cwd=repo)
    (repo / "more.md").write_text("more\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "more upstream"], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    g(["checkout", "-q", "--detach"], cwd=repo)
    call = server.handle_message(
        {"jsonrpc": "2.0", "id": 30, "method": "tools/call",
         "params": {"name": "sync_base", "arguments": {}}}, bound)
    payload = json.loads(call["result"]["content"][0]["text"])
    check("seam sync_base payload has divergent+stale keys",
          call["result"].get("isError") is False
          and payload.get("ok") is True
          and "divergent" in payload and "stale" in payload, str(payload))
    check("seam sync_base divergent survives JSON round-trip",
          {d["unit"] for d in payload["divergent"]} == {"dictionary/ai-coding/token"},
          str(payload["divergent"]))
    if _saved_repo is None:
        os.environ.pop("ZDICT_REPO", None)
    else:
        os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk10 — propose_add / propose_revise (proposal = commit + trailers, append-only)
# ===========================================================================
def _facet_md(sid, lang, word, body):
    return f"---\nsense: {sid}\nlang: {lang}\nword: {word}\nstatus: draft\n---\n{body}\n"


with tempfile.TemporaryDirectory(prefix="zdict-tk10-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)          # identity so commits work
    g(["config", "user.email", "t@t"], cwd=repo)
    _with_gate_layout(repo)
    seed = repo / "dictionary" / "ai-coding" / "seed"
    seed.mkdir(parents=True, exist_ok=True)
    (seed / "sense.json").write_text(json.dumps({
        "schema_version": "1", "id": "ai-coding/seed", "domain": "ai-coding",
        "equivalents": {"en": "Seed"}, "langs": ["en"],
        "alignment": {"reviewed_by": None, "reviewed_on": None}}))
    (seed / "en.md").write_text(
        "---\nsense: ai-coding/seed\nlang: en\nword: Seed\nstatus: ready\n---\nseed\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_ACTOR"] = "human:alice"
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        # --- propose_add over the dispatch -> real handler path ---
        add_args = {
            "sense": {
                "schema_version": "1", "id": "ai-coding/greedy", "domain": "ai-coding",
                "equivalents": {"en": "Greedy", "zh": "贪心"}, "langs": ["en", "zh"],
                "alignment": {"reviewed_by": None, "reviewed_on": None},
            },
            "facets": {
                "en": _facet_md("ai-coding/greedy", "en", "Greedy", "always take the max"),
                "zh": _facet_md("ai-coding/greedy", "zh", "贪心", "总是取最大"),
            },
        }
        add_res = json.loads(tools.dispatch("propose_add", add_args)["content"][0]["text"])
        check("propose_add ok", add_res.get("ok") is True, str(add_res))
        check("propose_add intent/unit",
              add_res.get("intent") == "add" and add_res.get("unit") == "ai-coding/greedy",
              str(add_res))
        check("propose_add parent_base == zdict/base",
              add_res.get("parent_base") == base_sha, str(add_res.get("parent_base")))
        actor_branch = "zdict/human/alice"
        check("propose_add commit == actor branch head",
              g(["rev-parse", f"refs/heads/{actor_branch}"], cwd=repo).stdout.strip()
              == add_res["commit"], str(add_res))
        body = g(["show", "--no-patch", "--format=%B", add_res["commit"]], cwd=repo).stdout
        tr = propose.parse_trailers(body)
        check("trailers round-trip actor/intent/parent-base",
              tr == {"Zdict-Actor": "human:alice", "Zdict-Intent": "add",
                     "Zdict-Parent-Base": base_sha}, str(tr))
        check("sense.json committed on branch",
              g(["cat-file", "-e", f"{add_res['commit']}:dictionary/ai-coding/greedy/sense.json"],
                cwd=repo, check_ok=False).returncode == 0)
        check("both facets committed on branch",
              g(["ls-tree", "--name-only", f"{add_res['commit']}:dictionary/ai-coding/greedy"],
                cwd=repo).stdout.split() == ["en.md", "sense.json", "zh.md"])

        # --- base + main untouched by a proposal (append onto actor only) ---
        check("zdict/base unchanged by propose_add",
              g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == base_sha)
        check("main unchanged by propose_add",
              g(["rev-parse", "main"], cwd=repo).stdout.strip() == base_sha)

        # --- propose_revise is a CHILD commit (append-only), full-file replace ---
        new_zh = _facet_md("ai-coding/greedy", "zh", "贪心", "贪心 = 局部最优")
        rev_res = json.loads(tools.dispatch(
            "propose_revise", {"unit": "ai-coding/greedy", "changes": {"zh": new_zh}}
        )["content"][0]["text"])
        check("propose_revise ok", rev_res.get("ok") is True and rev_res.get("intent") == "revise",
              str(rev_res))
        check("revise commit parent == add commit",
              g(["rev-parse", f"{rev_res['commit']}^"], cwd=repo).stdout.strip()
              == add_res["commit"], "revise must append, not rewrite")
        check("revise replaced zh facet",
              g(["show", f"{rev_res['commit']}:dictionary/ai-coding/greedy/zh.md"],
                cwd=repo).stdout == new_zh)
        check("revise left en facet untouched",
              g(["show", f"{rev_res['commit']}:dictionary/ai-coding/greedy/en.md"],
                cwd=repo).stdout
              == add_args["facets"]["en"])
        check("revise trailers carry parent-base",
              propose.parse_trailers(
                  g(["show", "--no-patch", "--format=%B", rev_res["commit"]], cwd=repo).stdout
              )["Zdict-Intent"] == "revise")
        check("zdict/base still unchanged by propose_revise",
              g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip() == base_sha)

        # --- deprecate/retract are not tk10 (deferred to tk11/tk12) ---
        dep = json.loads(tools.dispatch(
            "propose_revise", {"unit": "ai-coding/greedy", "changes": {}}
        )["content"][0]["text"])
        check("empty changes rejected (bad_proposal_input)",
              dep.get("ok") is False and dep.get("code") == "bad_proposal_input", str(dep))

        # --- no base -> refused, no branch/write side effects ---
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nobase = json.loads(tools.dispatch("propose_add", add_args)["content"][0]["text"])
        check("propose with no base -> no_base (refused)",
              nobase.get("ok") is False and nobase.get("code") == "no_base", str(nobase))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk14 — lookup (base content + pending proposals + flags; pending != aligned)
# ===========================================================================
def _mk_sense(repo, domain, slug, en, zh, reviewed_by=None):
    d = repo / "dictionary" / domain / slug
    d.mkdir(parents=True, exist_ok=True)
    sense = {
        "schema_version": "1", "id": f"{domain}/{slug}", "domain": domain,
        "equivalents": {"en": en, "zh": zh}, "langs": ["en", "zh"],
        "alignment": {"reviewed_by": reviewed_by, "reviewed_on": None},
    }
    (d / "sense.json").write_text(json.dumps(sense, ensure_ascii=False))
    (d / "en.md").write_text(
        f"---\nsense: {domain}/{slug}\nlang: en\nword: {en}\nstatus: ready\n---\n{en} body\n")
    (d / "zh.md").write_text(
        f"---\nsense: {domain}/{slug}\nlang: zh\nword: {zh}\nstatus: ready\n---\n{zh} 正文\n")


with tempfile.TemporaryDirectory(prefix="zdict-tk14-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    # token: consensus, not signed off -> base.state == pending
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")
    # gloss: human-signed-off -> base.state == aligned
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表", reviewed_by="human:hum")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        # --- pure read helpers over the base snapshot (no git mutation) ---
        os.environ.pop("ZDICT_ACTOR", None)  # reads need no actor (Q1)
        hits = read.resolve_unit(repo, base_sha, "token")  # case-insensitive
        check("resolve_unit word matches equivalents (case-insensitive)",
              hits == ["ai-coding/token"], str(hits))
        check("resolve_unit zh equivalent matches",
              read.resolve_unit(repo, base_sha, "词元") == ["ai-coding/token"],
              str(read.resolve_unit(repo, base_sha, "词元")))
        check("resolve_unit domain narrowing excludes",
              read.resolve_unit(repo, base_sha, "token", domain="other") == [],
              "unexpected cross-domain hit")
        check("resolve_unit facet narrows to a language",
              read.resolve_unit(repo, base_sha, "词元", facet="en") == []
              and read.resolve_unit(repo, base_sha, "词元", facet="zh") == ["ai-coding/token"],
              "facet filter mismatched")
        bb = read.read_base_unit(repo, base_sha, "ai-coding/token")
        check("base.state pending when reviewed_by null", bb["state"] == "pending", str(bb["state"]))
        check("base reads both facets", set(bb["facets"]) == {"en", "zh"}, str(set(bb["facets"])))
        gb = read.read_base_unit(repo, base_sha, "ai-coding/gloss")
        check("base.state aligned when reviewed_by set (human sign-off)",
              gb["state"] == "aligned", str(gb["state"]))
        check("no pending on an untouched unit",
              read.pending_for_unit(repo, base_sha, "ai-coding/gloss") == [])

        # --- two actors revise token *differently* -> pending on both + divergent ---
        os.environ["ZDICT_ACTOR"] = "human:alice"
        a1 = json.loads(tools.dispatch(
            "propose_revise",
            {"unit": "ai-coding/token",
             "changes": {"en": "---\nsense: ai-coding/token\nlang: en\nword: Token\nstatus: draft\n---\nalice en\n"}}
        )["content"][0]["text"])
        check("tk14 fixture: alice revise ok", a1.get("ok") is True, str(a1))
        a2 = json.loads(tools.dispatch(
            "propose_revise",
            {"unit": "ai-coding/token",
             "changes": {"en": "---\nsense: ai-coding/token\nlang: en\nword: Token\nstatus: draft\n---\nalice en v2\n"}}
        )["content"][0]["text"])
        check("tk14 fixture: alice second revise appends", a2.get("ok") is True, str(a2))
        os.environ["ZDICT_ACTOR"] = "agent:claude"
        c1 = json.loads(tools.dispatch(
            "propose_revise",
            {"unit": "ai-coding/token",
             "changes": {"zh": "---\nsense: ai-coding/token\nlang: zh\nword: 词元\nstatus: draft\n---\nclaude zh\n"}}
        )["content"][0]["text"])
        check("tk14 fixture: claude revise ok", c1.get("ok") is True, str(c1))

        pend = read.pending_for_unit(repo, base_sha, "ai-coding/token")
        by_branch = {p["branch"]: p for p in pend}
        check("pending lists both actor branches",
              set(by_branch) == {"zdict/human/alice", "zdict/agent/claude"}, str(set(by_branch)))
        check("pending actor/intent/parent_base present",
              by_branch["zdict/human/alice"]["actor"] == "human:alice"
              and by_branch["zdict/human/alice"]["intent"] == "revise"
              and by_branch["zdict/human/alice"]["parent_base"] == base_sha,
              str(by_branch["zdict/human/alice"]))
        check("pending count reflects append-only history (alice=2)",
              by_branch["zdict/human/alice"]["count"] == 2
              and by_branch["zdict/agent/claude"]["count"] == 1,
              str({k: v["count"] for k, v in by_branch.items()}))
        check("pending newest commit == branch head (alice)",
              by_branch["zdict/human/alice"]["commit"] == g(
                  ["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip(),
              "headline should be the latest proposal")

        # --- lookup end-to-end (function level) ---
        lk = read.do_lookup("Token", repo_root=repo)
        check("lookup returns exactly the token unit",
              lk["ok"] is True and [m["unit"] for m in lk["matches"]] == ["ai-coding/token"],
              str(lk.get("matches")))
        tok = lk["matches"][0]
        check("lookup base is consensus (pending), not the proposals",
              tok["base"]["state"] == "pending", str(tok["base"]["state"]))
        check("lookup pending != aligned invariant (US #3): a proposal never flips base to aligned",
              len(tok["pending"]) == 2 and tok["base"]["state"] != "aligned",
              str(tok["base"]["state"]))
        check("lookup flags token divergent (alice vs claude)",
              tok["flags"]["divergent"] is True
              and set(tok["flags"]["divergent_branches"])
              == {"zdict/human/alice", "zdict/agent/claude"},
              str(tok["flags"]))
        check("gloss (untouched) is not divergent/stale",
              read.do_lookup("Gloss", repo_root=repo)["matches"][0]["flags"]["divergent"] is False)

        # --- MCP seam: tools/call lookup, no actor binding required ---
        seam = server.handle_message(
            {"jsonrpc": "2.0", "id": 40, "method": "tools/call",
             "params": {"name": "lookup", "arguments": {"word": "Token"}}}, None)
        sp = json.loads(seam["result"]["content"][0]["text"])
        check("seam lookup unbound -> isError False, one match, carries pending+flags",
              seam["result"].get("isError") is False and sp["ok"] is True
              and len(sp["matches"]) == 1 and sp["matches"][0]["pending"]
              and sp["matches"][0]["flags"]["divergent"], str(sp))

        # --- no base -> structured no_base (isError), never falls back to worktree ---
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("lookup", {"word": "Token"})["content"][0]["text"])
        check("lookup with no base -> no_base (refused)",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk15 — list_domain / scan (coverage + cross-domain homograph; base state only)
# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk15-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}, {"slug": "networking"}]}))
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")                     # pending
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表", reviewed_by="human:hum")  # aligned
    _mk_sense(repo, "networking", "token", "Token", "令牌")                    # cross-domain homograph
    solo = repo / "dictionary" / "ai-coding" / "solo"                          # single-facet -> single-lang
    solo.mkdir(parents=True)
    (solo / "sense.json").write_text(json.dumps(
        {"schema_version": "1", "id": "ai-coding/solo", "domain": "ai-coding",
         "equivalents": {"en": "Solo"}, "langs": ["en"],
         "alignment": {"reviewed_by": None, "reviewed_on": None}}))
    (solo / "en.md").write_text(
        "---\nsense: ai-coding/solo\nlang: en\nword: Solo\nstatus: ready\n---\nSolo body\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)

    ld = read.do_list_domain("ai-coding", repo_root=repo)
    states = {s["unit"]: s["state"] for s in ld["senses"]}
    check("list_domain lists every sense in the domain",
          ld["ok"] is True and ld["count"] == 3 and set(states) ==
          {"ai-coding/token", "ai-coding/gloss", "ai-coding/solo"}, str(ld["senses"]))
    check("list_domain derives aligned / pending / single-lang",
          states == {"ai-coding/token": "pending", "ai-coding/gloss": "aligned",
                     "ai-coding/solo": "single-lang"}, str(states))
    check("list_domain domain_known True for a real domain", ld["domain_known"] is True, str(ld))
    check("list_domain lists the other domain too",
          read.do_list_domain("networking", repo_root=repo)["count"] == 1)
    ghost = read.do_list_domain("ghost-domain", repo_root=repo)
    check("list_domain unknown -> empty senses + domain_known False",
          ghost["senses"] == [] and ghost["count"] == 0 and ghost["domain_known"] is False, str(ghost))

    sc = read.do_scan("token", repo_root=repo)
    check("scan finds a word across ALL domains (homograph)",
          sc["ok"] is True and [m["unit"] for m in sc["matches"]] ==
          ["ai-coding/token", "networking/token"]
          and sc["domains"] == ["ai-coding", "networking"], str(sc["matches"]))
    check("scan carries base state per hit",
          [m["state"] for m in sc["matches"]] == ["pending", "pending"], str(sc["matches"]))
    check("scan is case-insensitive",
          read.do_scan("TOKEN", repo_root=repo)["count"] == 2)
    check("scan matches a zh equivalent",
          [m["unit"] for m in read.do_scan("令牌", repo_root=repo)["matches"]] == ["networking/token"],
          "zh-equivalent scan mismatched")
    none = read.do_scan("zzz-nonexistent", repo_root=repo)
    check("scan no hit -> empty matches (not an error)",
          none["ok"] is True and none["matches"] == [] and none["count"] == 0, str(none))

    # --- MCP seam (read tools need no actor binding) ---
    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    os.environ.pop("ZDICT_ACTOR", None)
    try:
        sld = server.handle_message(
            {"jsonrpc": "2.0", "id": 50, "method": "tools/call",
             "params": {"name": "list_domain", "arguments": {"domain": "ai-coding"}}}, None)
        pld = json.loads(sld["result"]["content"][0]["text"])
        check("seam list_domain unbound -> isError False, 3 senses",
              sld["result"].get("isError") is False and pld["ok"] is True and pld["count"] == 3, str(pld))
        sscan = server.handle_message(
            {"jsonrpc": "2.0", "id": 51, "method": "tools/call",
             "params": {"name": "scan", "arguments": {"word": "token"}}}, None)
        pscan = json.loads(sscan["result"]["content"][0]["text"])
        check("seam scan unbound -> both domains",
              sscan["result"].get("isError") is False
              and pscan["domains"] == ["ai-coding", "networking"], str(pscan))
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb_ld = json.loads(tools.dispatch("list_domain", {"domain": "ai-coding"})["content"][0]["text"])
        nb_sc = json.loads(tools.dispatch("scan", {"word": "token"})["content"][0]["text"])
        check("list_domain with no base -> no_base",
              nb_ld.get("ok") is False and nb_ld.get("code") == "no_base", str(nb_ld))
        check("scan with no base -> no_base",
              nb_sc.get("ok") is False and nb_sc.get("code") == "no_base", str(nb_sc))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk16 — search_by_state (pending / divergent / stale; one output shape)
# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk16-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")                 # pending
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表", reviewed_by="human:hum")  # aligned
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)

    # alice + claude revise the SAME unit (token) DIFFERENTLY -> divergent + pending
    _commit_on(repo, "zdict/human/alice", "main", {"dictionary/ai-coding/token/en.md": "alice en\n"})
    _commit_on(repo, "zdict/agent/claude", "main", {"dictionary/ai-coding/token/zh.md": "claude zh\n"})
    # bob revises gloss -> pending (not divergent: only one branch touches it)
    _commit_on(repo, "zdict/human/bob", "main", {"dictionary/ai-coding/gloss/en.md": "bob gloss\n"})

    # advance base by moving gloss UPSTREAM only -> bob's fork lags -> gloss goes STALE.
    # token is untouched upstream, so alice/claude are NOT stale (the pending-vs-behind trap).
    g(["checkout", "-q", "main"], cwd=repo)
    (repo / "dictionary" / "ai-coding" / "gloss" / "zh.md").write_text("upstream gloss zh move\n")
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "upstream gloss move"], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    g(["branch", "-f", base.BASE_REF_NAME, "main"], cwd=repo)

    pend = read.do_search_by_state("pending", repo_root=repo)
    pmap = {r["unit"]: r["branches"] for r in pend["results"]}
    check("search pending = units a branch itself changed (merge-base, not behind)",
          set(pmap) == {"ai-coding/token", "ai-coding/gloss"}, str(pmap))
    check("search pending token proposed by alice+claude, gloss by bob",
          pmap.get("ai-coding/token") == ["zdict/agent/claude", "zdict/human/alice"]
          and pmap.get("ai-coding/gloss") == ["zdict/human/bob"], str(pmap))
    check("search pending uses clean sense ids (no dictionary/ prefix)",
          all(not u.startswith("dictionary/") for u in pmap), str(pmap))

    div = read.do_search_by_state("divergent", repo_root=repo)
    dmap = {r["unit"]: r["branches"] for r in div["results"]}
    check("search divergent = token only (gloss has a single proposer)",
          set(dmap) == {"ai-coding/token"}
          and dmap["ai-coding/token"] == ["zdict/agent/claude", "zdict/human/alice"], str(dmap))

    stale = read.do_search_by_state("stale", repo_root=repo)
    smap = {r["unit"]: r["branches"] for r in stale["results"]}
    check("search stale = gloss:bob only (alice/claude are behind on an UNmoved unit, not stale)",
          smap == {"ai-coding/gloss": ["zdict/human/bob"]}, str(smap))

    check("search_by_state rejects an unknown state",
          _raises(read.LookupError, read.do_search_by_state, "bogus", repo_root=repo))

    # --- MCP seam (read tool, no actor) ---
    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    os.environ.pop("ZDICT_ACTOR", None)
    try:
        s = server.handle_message(
            {"jsonrpc": "2.0", "id": 60, "method": "tools/call",
             "params": {"name": "search_by_state", "arguments": {"state": "pending"}}}, None)
        sp = json.loads(s["result"]["content"][0]["text"])
        check("seam search_by_state unbound -> isError False, pending hits",
              s["result"].get("isError") is False and sp["ok"] is True
              and {r["unit"] for r in sp["results"]} == {"ai-coding/token", "ai-coding/gloss"},
              str(sp))
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("search_by_state", {"state": "divergent"})["content"][0]["text"])
        check("search_by_state with no base -> no_base",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk17 — review_diff (per-unit union of local proposals + divergent/stale flags)
# ===========================================================================
def _rev_md(sid, lang, word, body):
    return f"---\nsense: {sid}\nlang: {lang}\nword: {word}\nstatus: draft\n---\n{body}\n"


with tempfile.TemporaryDirectory(prefix="zdict-tk17-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        # real proposals via the dispatch->handler path, so commits carry trailers
        os.environ["ZDICT_ACTOR"] = "human:alice"
        tools.dispatch("propose_revise", {"unit": "ai-coding/token",
                                          "changes": {"en": _rev_md("ai-coding/token", "en", "Token", "alice")}})
        os.environ["ZDICT_ACTOR"] = "agent:claude"
        tools.dispatch("propose_revise", {"unit": "ai-coding/token",
                                          "changes": {"zh": _rev_md("ai-coding/token", "zh", "词元", "claude")}})
        os.environ["ZDICT_ACTOR"] = "human:bob"
        tools.dispatch("propose_revise", {"unit": "ai-coding/gloss",
                                          "changes": {"en": _rev_md("ai-coding/gloss", "en", "Gloss", "bob")}})

        # advance base by moving gloss upstream -> bob goes stale; token untouched
        g(["checkout", "-q", "main"], cwd=repo)
        (repo / "dictionary" / "ai-coding" / "gloss" / "zh.md").write_text("upstream gloss zh\n")
        g(["add", "-A"], cwd=repo)
        g(["commit", "-q", "-m", "upstream gloss move"], cwd=repo)
        g(["push", "-q", "origin", "main"], cwd=repo)
        g(["branch", "-f", base.BASE_REF_NAME, "main"], cwd=repo)

        os.environ.pop("ZDICT_ACTOR", None)  # review_diff is a read: no actor needed
        rv = read.do_review_diff(repo_root=repo)
        by = {u["unit"]: u for u in rv["units"]}
        check("review_diff unions every unit with a local proposal",
              rv["ok"] is True and set(by) == {"ai-coding/token", "ai-coding/gloss"}, str(set(by)))

        tok = by["ai-coding/token"]
        check("review_diff token: divergent with both branches",
              tok["divergent"] is True
              and tok["divergent_branches"] == ["zdict/agent/claude", "zdict/human/alice"],
              str(tok["divergent_branches"]))
        check("review_diff token not stale (token did not move upstream)",
              tok["stale"] is False and tok["stale_branches"] == [], str(tok["stale_branches"]))
        check("review_diff token has both proposals with actor+intent",
              {(p["actor"], p["intent"]) for p in tok["proposals"]}
              == {("human:alice", "revise"), ("agent:claude", "revise")}, str(tok["proposals"]))
        check("review_diff proposal carries commit + parent_base",
              all(p.get("commit") and p.get("parent_base") for p in tok["proposals"]), str(tok["proposals"]))
        files_by_actor = {p["actor"]: p["changed_files"] for p in tok["proposals"]}
        check("review_diff changed_files = that branch's unit delta vs base",
              files_by_actor.get("human:alice") == ["dictionary/ai-coding/token/en.md"]
              and files_by_actor.get("agent:claude") == ["dictionary/ai-coding/token/zh.md"],
              str(files_by_actor))

        gl = by["ai-coding/gloss"]
        check("review_diff gloss: single proposer -> not divergent",
              gl["divergent"] is False and len(gl["proposals"]) == 1, str(gl))
        check("review_diff gloss: bob is stale (gloss moved upstream)",
              gl["stale"] is True and gl["stale_branches"] == ["zdict/human/bob"], str(gl["stale_branches"]))

        # --- actor filter: my proposals only, but conflict markers stay global ---
        rv_a = read.do_review_diff(actor="human:alice", repo_root=repo)
        by_a = {u["unit"]: u for u in rv_a["units"]}
        check("review_diff actor=alice drops bob-only gloss",
              set(by_a) == {"ai-coding/token"}, str(set(by_a)))
        check("review_diff actor=alice keeps only her proposal",
              [p["actor"] for p in by_a["ai-coding/token"]["proposals"]] == ["human:alice"],
              str(by_a["ai-coding/token"]["proposals"]))
        check("review_diff actor filter keeps GLOBAL divergent_branches",
              by_a["ai-coding/token"]["divergent_branches"]
              == ["zdict/agent/claude", "zdict/human/alice"], str(by_a["ai-coding/token"]["divergent_branches"]))

        # --- MCP seam (read tool, unbound) ---
        s = server.handle_message(
            {"jsonrpc": "2.0", "id": 70, "method": "tools/call",
             "params": {"name": "review_diff", "arguments": {}}}, None)
        sp = json.loads(s["result"]["content"][0]["text"])
        check("seam review_diff unbound -> isError False, 2 units",
              s["result"].get("isError") is False and sp["ok"] is True and sp["count"] == 2, str(sp))

        # --- no base -> no_base ---
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("review_diff", {})["content"][0]["text"])
        check("review_diff with no base -> no_base",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk18 — open_pr (push own branch + |unit|base|diff| body + best-effort gh)
# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk18-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        os.environ["ZDICT_ACTOR"] = "human:alice"
        tools.dispatch("propose_revise", {"unit": "ai-coding/token",
                                          "changes": {"en": _rev_md("ai-coding/token", "en", "Token", "alice")}})
        os.environ["ZDICT_ACTOR"] = "human:bob"
        tools.dispatch("propose_revise", {"unit": "ai-coding/gloss",
                                          "changes": {"en": _rev_md("ai-coding/gloss", "en", "Gloss", "bob")}})

        # --- open_pr as alice: pushes HER branch only, degrades on gh ---
        os.environ["ZDICT_ACTOR"] = "human:alice"
        res = json.loads(tools.dispatch("open_pr", {})["content"][0]["text"])
        check("open_pr ok with push (alice)", res.get("ok") is True and res.get("pushed") is True
              and res.get("branch") == "zdict/human/alice", str({k: v for k, v in res.items() if k != "body"}))
        check("open_pr degrades on non-GitHub remote (pr_created False + reason)",
              res.get("pr_created") is False and isinstance(res.get("reason"), str) and res.get("reason"),
              str(res.get("pr_created")))
        check("open_pr units = alice's proposals only",
              res.get("units") == ["ai-coding/token"], str(res.get("units")))
        body = res.get("body") or ""
        check("open_pr body is the |unit|base|diff| table with parent-base column",
              "| atomic unit | base | diff | flags |" in body
              and "| ai-coding/token |" in body and base_sha[:8] in body, body[:120])
        check("open_pr body carries the full proposal content (details)",
              "Proposal contents" in body and "<details>" in body and "alice" in body
              and "Token" in body, body[-200:])

        # --- the branch actually left the device: origin now has it ---
        remote_sha = g(["ls-remote", "origin", "refs/heads/zdict/human/alice"], cwd=repo).stdout.split()[0]
        check("open_pr pushed the actor branch to origin",
              remote_sha == g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip(),
              remote_sha)

        # --- foreign actor refused (never push for someone else) ---
        fy = json.loads(tools.dispatch("open_pr", {"actor": "human:bob"})["content"][0]["text"])
        check("open_pr refuses a foreign actor argument",
              fy.get("ok") is False and fy.get("code") == "not_your_actor", str(fy))

        # --- no proposals -> refuse (no empty PRs) ---
        os.environ["ZDICT_ACTOR"] = "human:carol"
        np = json.loads(tools.dispatch("open_pr", {})["content"][0]["text"])
        check("open_pr with no proposals -> no_proposals",
              np.get("ok") is False and np.get("code") == "no_proposals", str(np))

        # --- unbound caller is stopped by the server write gate ---
        ub = server.handle_message({"jsonrpc": "2.0", "id": 80, "method": "tools/call",
                                    "params": {"name": "open_pr", "arguments": {}}},
                                   {"ok": False, "error": "ZDICT_ACTOR is not set"})
        check("open_pr unbound -> actor_not_bound (server write gate)",
              ub["result"].get("isError") is True
              and server.ACTOR_NOT_BOUND_CODE in ub["result"]["content"][0]["text"], str(ub))

        # --- pure renderer, no git: table row + flags + details content ---
        rb = pr.render_pr_body([{
            "unit": "d/u", "divergent": True, "stale": False,
            "proposals": [{"actor": "human:x", "intent": "revise",
                           "parent_base": "abcdef1234567890",
                           "changed_files": ["dictionary/d/u/en.md"],
                           "contents": {"dictionary/d/u/en.md": "hello body"}}],
        }])
        check("render_pr_body row carries flags + short parent-base + files",
              "| d/u | abcdef12 | en.md — 1 file(s) | ⚠divergent |" in rb, rb)
        check("render_pr_body details carry the file content verbatim",
              "hello body" in rb and "<details>" in rb, rb[-160:])

        # --- no base -> no_base ---
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("open_pr", {})["content"][0]["text"])
        check("open_pr with no base -> no_base",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk13 — hard gate at append (reject BEFORE the commit; branch HEAD never moves)
# ===========================================================================
def _alice_wt(repo):
    return repo / ".git" / "zdict" / "worktrees" / "human-alice"


with tempfile.TemporaryDirectory(prefix="zdict-tk13-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")
    # gloss is ALIGNED in the base (signed) — the branch tree inherits it legally
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表", reviewed_by="human:m")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        os.environ["ZDICT_ACTOR"] = "human:alice"
        wt_dir = _alice_wt(repo)

        # --- legal add passes the gate and lands ---
        good = json.loads(tools.dispatch("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/eager", "domain": "ai-coding",
                      "equivalents": {"en": "Eager", "zh": "急切"}, "langs": ["en", "zh"],
                      "alignment": {"reviewed_by": None, "reviewed_on": None}},
            "facets": {"en": _rev_md("ai-coding/eager", "en", "Eager", "take it all now"),
                       "zh": _rev_md("ai-coding/eager", "zh", "急切", "立即全取")},
        })["content"][0]["text"])
        check("tk13 legal add passes the gate",
              good.get("ok") is True and good.get("gate", {}).get("ok") is True, str(good))
        head0 = g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip()

        # --- carrying a reviewed_by is rejected at append; HEAD unchanged ---
        forged = json.loads(tools.dispatch("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/forge", "domain": "ai-coding",
                      "equivalents": {"en": "Forge", "zh": "伪造"}, "langs": ["en"],
                      "alignment": {"reviewed_by": "human:fake", "reviewed_on": None}},
            "facets": {"en": _rev_md("ai-coding/forge", "en", "Forge", "x")},
        })["content"][0]["text"])
        check("tk13 carrying reviewed_by -> gate_rejected, isError",
              forged.get("ok") is False and forged.get("code") == "gate_rejected"
              and "reviewed_by" in forged.get("error", ""), str(forged))
        check("tk13 rejected add never lands (HEAD unchanged)",
              g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip() == head0,
              "HEAD must not move on a rejected proposal")
        check("tk13 worktree restored after rejection (no residue)",
              g(["status", "--porcelain"], cwd=wt_dir).stdout.strip() == "",
              g(["status", "--porcelain"], cwd=wt_dir).stdout)

        # --- full-tree structural failure -> rejected + restored ---
        bad_shape = json.loads(tools.dispatch("propose_revise", {
            "unit": "ai-coding/eager", "changes": {"en": "no front matter here"}
        })["content"][0]["text"])
        check("tk13 structural violation -> gate_rejected (full-tree gate)",
              bad_shape.get("ok") is False and bad_shape.get("code") == "gate_rejected",
              str(bad_shape))
        check("tk13 structural rejection leaves HEAD + worktree clean",
              g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip() == head0
              and g(["status", "--porcelain"], cwd=wt_dir).stdout.strip() == "")

        # --- combination semantics: revising a SIGNED sense's facet is legal ---
        signed_facet = json.loads(tools.dispatch("propose_revise", {
            "unit": "ai-coding/gloss",
            "changes": {"en": _rev_md("ai-coding/gloss", "en", "Gloss", "alice update")},
        })["content"][0]["text"])
        check("tk13 revising a signed sense's FACET is legal (inherited sign-off untouched)",
              signed_facet.get("ok") is True and signed_facet.get("gate", {}).get("ok") is True,
              str(signed_facet))

        # --- rewriting that signed sense.json while PRESERVING the sign-off is legal
        #     (tk11 refinement: reviewed_by is read-only for proposals — inherit OK) ---
        keep = json.loads(tools.dispatch("propose_revise", {
            "unit": "ai-coding/gloss",
            "changes": {"sense": {"schema_version": "1", "id": "ai-coding/gloss",
                                  "domain": "ai-coding",
                                  "equivalents": {"en": "Gloss", "zh": "术语表"},
                                  "langs": ["en", "zh"],
                                  "alignment": {"reviewed_by": "human:m", "reviewed_on": "2026-12-10"}}},
        })["content"][0]["text"])
        check("tk13/tk11 preserved sign-off on a rewritten manifest -> legal",
              keep.get("ok") is True, str(keep))
        # --- but TAMPERING it is rejected and the branch does not move ---
        head_k = g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip()
        tamper = json.loads(tools.dispatch("propose_revise", {
            "unit": "ai-coding/gloss",
            "changes": {"sense": {"schema_version": "1", "id": "ai-coding/gloss",
                                  "domain": "ai-coding",
                                  "equivalents": {"en": "Gloss", "zh": "术语表"},
                                  "langs": ["en", "zh"],
                                  "alignment": {"reviewed_by": "human:mallory", "reviewed_on": "2026-12-10"}}},
        })["content"][0]["text"])
        check("tk11 tampering the sign-off -> gate_rejected, HEAD unchanged",
              tamper.get("ok") is False and tamper.get("code") == "gate_rejected"
              and g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip() == head_k,
              str(tamper))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk11 — propose_deprecate (dual-track: deprecated field + Avoid in every facet)
# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk11-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    _mk_sense(repo, "ai-coding", "token", "Token", "词元")
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语表", reviewed_by="human:m")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_BRANCH_FULL], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        os.environ["ZDICT_ACTOR"] = "human:alice"
        wtp = repo / ".git" / "zdict" / "worktrees" / "human-alice"

        dep = json.loads(tools.dispatch("propose_deprecate", {
            "unit": "ai-coding/token",
            "avoid": "use 'vector id' for the numeric sense",
            "reason": "collides with embedding-vector usage",
            "replacement": "ai-coding/token-alt",
        })["content"][0]["text"])
        check("tk11 deprecate commits, gate ok",
              dep.get("ok") is True and dep.get("intent") == "deprecate"
              and dep.get("gate", {}).get("ok") is True, str(dep))
        sdoc = json.loads((wtp / "dictionary" / "ai-coding" / "token" / "sense.json").read_text())
        check("tk11 sense.json gained deprecated{since,replacement,reason}",
              sdoc.get("deprecated", {}).get("reason") == "collides with embedding-vector usage"
              and sdoc["deprecated"].get("replacement") == "ai-coding/token-alt"
              and sdoc["deprecated"].get("since") == date.today().isoformat(),
              str(sdoc.get("deprecated")))
        check("tk11 null sign-off untouched", sdoc["alignment"]["reviewed_by"] is None)
        for lg in ("en", "zh"):
            txt = (wtp / "dictionary" / "ai-coding" / "token" / f"{lg}.md").read_text()
            check(f"tk11 facet {lg} carries exactly one Avoid section",
                  txt.lower().count("avoid:") == 1 and "vector id" in txt, txt)
        tr = propose.parse_trailers(
            g(["show", "--no-patch", "--format=%B", dep["commit"]], cwd=repo).stdout)
        check("tk11 trailer intent=deprecate with actor + parent-base",
              tr.get("Zdict-Intent") == "deprecate" and tr.get("Zdict-Actor") == "human:alice"
              and tr.get("Zdict-Parent-Base") == base_sha, str(tr))
        check("tk11 proposal lands on the BRANCH only (base sense.json unchanged)",
              json.loads(g(["show", f"{base_sha}:dictionary/ai-coding/token/sense.json"],
                           cwd=repo).stdout).get("deprecated") is None)

        # second deprecate UPDATES the guidance, never stacks
        dep2 = json.loads(tools.dispatch("propose_deprecate", {
            "unit": "ai-coding/token", "avoid": "now say 'vector id'",
            "reason": "second thought"})["content"][0]["text"])
        txt2 = (wtp / "dictionary" / "ai-coding" / "token" / "en.md").read_text()
        check("tk11 re-deprecate replaces (not stacks) the Avoid section",
              dep2.get("ok") is True and txt2.lower().count("avoid:") == 1
              and "vector id" in txt2 and "use 'vector id'" not in txt2, txt2)

        # deprecating a SIGNED sense: inherited sign-off preserved (tk11 refinement)
        deps = json.loads(tools.dispatch("propose_deprecate", {
            "unit": "ai-coding/gloss", "avoid": "prefer 'terminology'",
            "reason": "ambiguous"})["content"][0]["text"])
        gdoc = json.loads((wtp / "dictionary" / "ai-coding" / "gloss" / "sense.json").read_text())
        check("tk11 deprecating a signed sense is legal (inherit != carry)",
              deps.get("ok") is True, str(deps))
        check("tk11 signed sense keeps its sign-off through the deprecate",
              gdoc["alignment"]["reviewed_by"] == "human:m"
              and gdoc["deprecated"]["reason"] == "ambiguous", str(gdoc["alignment"]))

        # read side: review_diff shows the intent; lookup passes deprecated through
        rv = read.do_review_diff(repo_root=repo)
        intents = {u["unit"]: [p["intent"] for p in u["proposals"]] for u in rv["units"]}
        check("tk11 review_diff surfaces deprecate intent",
              intents.get("ai-coding/token") == ["deprecate"]
              and intents.get("ai-coding/gloss") == ["deprecate"], str(intents))

        # input refusals (bad_proposal_input on all three)
        codes = [json.loads(tools.dispatch("propose_deprecate", a)["content"][0]["text"]).get("code")
                 for a in ({"unit": "ai-coding/token", "reason": "r"},
                           {"unit": "ai-coding/token", "avoid": "a"},
                           {"unit": "ai-coding/ghost", "avoid": "a", "reason": "r"})]
        check("tk11 refusals: missing avoid / missing reason / unknown unit",
              codes == ["bad_proposal_input"] * 3, str(codes))

        # gate still guards the ledger: a hand-broken deprecation (flag without
        # guidance) fails the full-tree check — proof the tk5 rule protects #11
        b2 = repo / ".git" / "zdict" / "worktrees" / "raw-b2"  # fresh branch off base
        g(["branch", "zdict/human/raw", base.BASE_BRANCH_FULL], cwd=repo)
        g(["worktree", "add", "-q", str(b2), "zdict/human/raw"], cwd=repo)
        raw = b2 / "dictionary" / "ai-coding" / "token" / "sense.json"
        rd = json.loads(raw.read_text())
        rd["deprecated"] = {"since": "2026-12-10", "replacement": None, "reason": "no guidance"}
        raw.write_text(json.dumps(rd))
        raw_errs, _ = tools.check_gate(b2)
        check("tk11+tk5: flag-without-Avoid tree fails the gate (both tracks required)",
              any("Avoid" in e for e in raw_errs), str(raw_errs[:2]))
        g(["worktree", "remove", "-f", str(b2)], cwd=repo, check_ok=False)

        # no base -> no_base
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("propose_deprecate",
            {"unit": "ai-coding/token", "avoid": "a", "reason": "r"})["content"][0]["text"])
        check("tk11 deprecate with no base -> no_base",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk6 — retract tombstone gate (branch deletes a referenced unit; real removal at merge)
# ===========================================================================
# A retract deletes a unit's files on the actor branch, but ADR 0003 defers the
# real removal to maintainer merge. So a surviving facet may still see_also -> the
# retracted unit; the append/review gate tolerates a reference that resolves against
# base (``extra_registered``), while a CI/base check (empty extra) stays strict.
with tempfile.TemporaryDirectory(prefix="zdict-tk6-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))

    def _single_en(sid, word, see_also=()):
        dom, slug = sid.split("/")
        d = repo / "dictionary" / dom / slug
        d.mkdir(parents=True, exist_ok=True)
        (d / "sense.json").write_text(json.dumps({
            "schema_version": "1", "id": sid, "domain": dom,
            "equivalents": {"en": word}, "langs": ["en"],
            "alignment": {"reviewed_by": None, "reviewed_on": None}}, ensure_ascii=False))
        fm = f"sense: {sid}\nlang: en\nword: {word}\nstatus: ready\n"
        if see_also:
            fm += "see_also: [" + ", ".join(see_also) + "]\n"
        (d / "en.md").write_text(f"---\n{fm}---\n# {word}\nbody\n")

    _single_en("ai-coding/alpha", "Alpha", ["ai-coding/beta"])   # references beta
    _single_en("ai-coding/beta", "Beta")                          # to be retracted
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_REF_NAME], cwd=repo).stdout.strip()

    e0, _ = tools.check_gate(repo)
    check("tk6 base tree (alpha->beta, both present) is clean", e0 == [], str(e0))

    # The actor tombstones beta on its branch (delete the unit dir in its worktree).
    b = actor.resolve_binding("human:alice", repo_root=repo)
    worktree.ensure_worktree(b, base.BASE_REF_NAME, repo_root=repo)
    wtp = Path(b.worktree)
    shutil.rmtree(wtp / "dictionary" / "ai-coding" / "beta")

    tomb = flags.tombstoned_ids(repo, base_sha, wtp)
    check("tk6 tombstoned_ids = the retracted unit (checker id, no dictionary/ prefix)",
          tomb == {"ai-coding/beta"}, str(tomb))

    ok_errs, _ = tools.check_gate(wtp, extra_registered=tomb)
    check("tk6 gate with extra_registered tolerates the dangling see_also (append/review)",
          ok_errs == [], str(ok_errs))
    strict_errs, _ = tools.check_gate(wtp)
    check("tk6 gate without extra (CI/base) rejects the now-dangling see_also",
          any("see_also target 'ai-coding/beta'" in e for e in strict_errs), str(strict_errs))

    # end-to-end: the append gate wired through propose tolerates the branch tombstone,
    # so a subsequent legal proposal on the same branch is not rejected for beta's absence.
    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_ACTOR"] = "human:alice"
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        res = json.loads(tools.dispatch("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/gamma", "domain": "ai-coding",
                      "equivalents": {"en": "Gamma"}, "langs": ["en"],
                      "alignment": {"reviewed_by": None, "reviewed_on": None}},
            "facets": {"en": _rev_md("ai-coding/gamma", "en", "Gamma", "a new term")},
        })["content"][0]["text"])
        check("tk6 append gate tolerates the branch tombstone (propose lands, gate ok)",
              res.get("ok") is True and res.get("gate", {}).get("ok") is True, str(res))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

    # the tombstone is branch-local: base still registers beta (real removal deferred).
    check("tk6 real removal deferred — base still has beta",
          g(["cat-file", "-e", f"{base_sha}:dictionary/ai-coding/beta/sense.json"],
            cwd=repo, check_ok=False).returncode == 0)

# ===========================================================================
# tk12 — propose_retract (tombstone delete commit; real removal deferred to merge)
# ===========================================================================
with tempfile.TemporaryDirectory(prefix="zdict-tk12-") as tmp:
    root = Path(tmp)
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    # alpha (single-facet) references beta via see_also — the tk6 dangling case.
    ad = repo / "dictionary" / "ai-coding" / "alpha"
    ad.mkdir(parents=True)
    (ad / "sense.json").write_text(json.dumps({
        "schema_version": "1", "id": "ai-coding/alpha", "domain": "ai-coding",
        "equivalents": {"en": "Alpha"}, "langs": ["en"],
        "alignment": {"reviewed_by": None, "reviewed_on": None}}))
    (ad / "en.md").write_text(
        "---\nsense: ai-coding/alpha\nlang: en\nword: Alpha\nstatus: ready\n"
        "see_also: [ai-coding/beta]\n---\n# Alpha\nbody\n")
    _mk_sense(repo, "ai-coding", "beta", "Beta", "贝塔")        # whole-unit retract target
    _mk_sense(repo, "ai-coding", "gamma", "Gamma", "伽马")      # facet retract target
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    base_sha = g(["rev-parse", base.BASE_REF_NAME], cwd=repo).stdout.strip()

    _saved_actor = os.environ.get("ZDICT_ACTOR")
    _saved_repo = os.environ.get("ZDICT_REPO")
    os.environ["ZDICT_ACTOR"] = "human:alice"
    os.environ["ZDICT_REPO"] = str(repo)
    try:
        # --- whole-unit retract of a see_also-referenced unit passes the gate (tk6) ---
        rw = json.loads(tools.dispatch("propose_retract", {
            "unit": "ai-coding/beta", "reason": "obsolete; folded into ai-coding/gamma",
        })["content"][0]["text"])
        check("tk12 whole-unit retract commits, gate ok",
              rw.get("ok") is True and rw.get("intent") == "retract"
              and rw.get("gate", {}).get("ok") is True, str(rw))
        branch_files = g(["ls-tree", "-r", "--name-only", f"{rw['commit']}:dictionary/ai-coding/beta"],
                         cwd=repo, check_ok=False).stdout.strip()
        check("tk12 branch tree no longer has beta", branch_files == "", str(branch_files))
        check("tk12 real removal deferred — base still has beta",
              g(["cat-file", "-e", f"{base_sha}:dictionary/ai-coding/beta/sense.json"],
                cwd=repo, check_ok=False).returncode == 0)
        body = g(["show", "--no-patch", "--format=%B", rw["commit"]], cwd=repo).stdout
        tr = propose.parse_trailers(body)
        check("tk12 trailers carry retract intent + actor + parent-base",
              tr == {"Zdict-Actor": "human:alice", "Zdict-Intent": "retract",
                     "Zdict-Parent-Base": base_sha}, str(tr))
        check("tk12 reason recorded in the commit body",
              "Reason: obsolete; folded into ai-coding/gamma" in body, body)

        # --- single-facet retract keeps the unit + drops the language from the manifest ---
        rf = json.loads(tools.dispatch("propose_retract", {
            "unit": "ai-coding/gamma", "facet": "en", "reason": "zh-only for now",
        })["content"][0]["text"])
        check("tk12 facet retract commits, gate ok",
              rf.get("ok") is True and rf.get("intent") == "retract", str(rf))
        gpath = "dictionary/ai-coding/gamma"
        gdoc = json.loads(g(["show", f"{rf['commit']}:{gpath}/sense.json"], cwd=repo).stdout)
        check("tk12 facet retract drops lang from langs + equivalents",
              gdoc["langs"] == ["zh"] and gdoc.get("equivalents") == {"zh": "伽马"}, str(gdoc))
        check("tk12 facet retract deletes only that facet file",
              g(["cat-file", "-e", f"{rf['commit']}:{gpath}/en.md"], cwd=repo,
                check_ok=False).returncode != 0
              and g(["cat-file", "-e", f"{rf['commit']}:{gpath}/zh.md"],
                    cwd=repo, check_ok=False).returncode == 0,
              "en.md should be gone, zh.md kept")
        check("tk12 facet retract leaves reviewed_by untouched",
              gdoc["alignment"]["reviewed_by"] is None, str(gdoc["alignment"]))
        check("tk12 gamma (facet-retracted) still registered on the branch",
              g(["cat-file", "-e", f"{rf['commit']}:{gpath}/sense.json"],
                cwd=repo, check_ok=False).returncode == 0)

        # --- input refusals (bad_proposal_input), branch HEAD unmoved ---
        head_before = g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip()
        codes = [json.loads(tools.dispatch("propose_retract", a)["content"][0]["text"]).get("code")
                 for a in (
                     {"unit": "ai-coding/ghost", "reason": "r"},                 # unknown unit
                     {"unit": "ai-coding/gamma", "facet": "en", "reason": "r"},   # facet already gone
                     {"unit": "ai-coding/gamma", "reason": ""},                  # blank reason
                 )]
        check("tk12 refusals: unknown unit / absent facet / blank reason all bad_proposal_input",
              codes == ["bad_proposal_input"] * 3, str(codes))
        check("tk12 a refused retract never moves the branch HEAD",
              g(["rev-parse", "zdict/human/alice"], cwd=repo).stdout.strip() == head_before,
              "refused retract must not commit")

        # --- removing the last facet must be refused (retract the whole unit instead) ---
        last = json.loads(tools.dispatch("propose_retract", {
            "unit": "ai-coding/gamma", "facet": "zh", "reason": "drop zh too",
        })["content"][0]["text"])
        check("tk12 retracting the last facet -> bad_proposal_input (whole-unit instead)",
              last.get("ok") is False and last.get("code") == "bad_proposal_input", str(last))

        # --- no base -> no_base ---
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nb = json.loads(tools.dispatch("propose_retract",
              {"unit": "ai-coding/alpha", "reason": "r"})["content"][0]["text"])
        check("tk12 retract with no base -> no_base",
              nb.get("ok") is False and nb.get("code") == "no_base", str(nb))
    finally:
        if _saved_actor is None:
            os.environ.pop("ZDICT_ACTOR", None)
        else:
            os.environ["ZDICT_ACTOR"] = _saved_actor
        if _saved_repo is None:
            os.environ.pop("ZDICT_REPO", None)
        else:
            os.environ["ZDICT_REPO"] = _saved_repo

# ===========================================================================
# tk19 — rebase_branch (explicit; only the caller's branch; re-runs the gate)
# ===========================================================================
# A stale actor branch can be replayed onto the advanced base. Three outcomes are
# git-observable: a clean replay (branch moves, gate re-run passes), a conflict
# (branch restored to its old tip), and a re-gate rejection (branch restored).
# It must never touch base/main or another actor, and never fire implicitly.
def _rb_fm(slug, word, body, see_also=()):
    fm = f"---\nsense: ai-coding/{slug}\nlang: en\nword: {word}\nstatus: ready\n"
    if see_also:
        fm += "see_also: [" + ", ".join(see_also) + "]\n"
    return f"{fm}---\n{body}\n"


def _rb_unit(repo, slug, word, see_also=(), body="orig"):
    d = repo / "dictionary" / "ai-coding" / slug
    d.mkdir(parents=True, exist_ok=True)
    (d / "sense.json").write_text(json.dumps({
        "schema_version": "1", "id": f"ai-coding/{slug}", "domain": "ai-coding",
        "equivalents": {"en": word}, "langs": ["en"],
        "alignment": {"reviewed_by": None, "reviewed_on": None}}, ensure_ascii=False))
    (d / "en.md").write_text(_rb_fm(slug, word, body, see_also))


def _rb_repo(root):
    origin = root / "origin.git"
    repo = root / "repo"
    g(["init", "-q", "--bare", "-b", "main", str(origin)], cwd=root)
    repo.mkdir()
    g(["init", "-q", "-b", "main"], cwd=repo)
    g(["config", "user.name", "t"], cwd=repo)
    g(["config", "user.email", "t@t"], cwd=repo)
    (repo / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _rb_unit(repo, "token", "Token")
    _rb_unit(repo, "afk", "Afk")
    _with_gate_layout(repo)
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "base commit"], cwd=repo)
    g(["remote", "add", "origin", str(origin)], cwd=repo)
    g(["push", "-q", "-u", "origin", "main"], cwd=repo)
    g(["branch", base.BASE_REF_NAME, "main"], cwd=repo)
    return repo


def _rb_advance(repo, rel, text, msg):
    """Move (or delete, when ``text`` is None) an upstream file on main and fast-forward
    ``zdict/base`` onto it. Returns the new base sha."""
    g(["checkout", "-q", "main"], cwd=repo)
    p = repo / rel
    if text is None:
        g(["rm", "-q", "-r", rel], cwd=repo)
    else:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", msg], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    g(["branch", "-f", base.BASE_REF_NAME, "main"], cwd=repo)
    g(["checkout", "-q", "--detach"], cwd=repo)
    return g(["rev-parse", base.BASE_REF_NAME], cwd=repo).stdout.strip()


def _rb_env(repo, actor_id):
    os.environ["ZDICT_REPO"] = str(repo)
    os.environ["ZDICT_ACTOR"] = actor_id


def _rb_restore(saved_actor, saved_repo):
    if saved_actor is None:
        os.environ.pop("ZDICT_ACTOR", None)
    else:
        os.environ["ZDICT_ACTOR"] = saved_actor
    if saved_repo is None:
        os.environ.pop("ZDICT_REPO", None)
    else:
        os.environ["ZDICT_REPO"] = saved_repo


def _rb_s(args, cwd, ok=True):
    """Run git and return stripped stdout (the file's ``g`` returns the process)."""
    return g(args, cwd=cwd, check_ok=ok).stdout.strip()


# --- clean replay + already-up-to-date + conflict ---
with tempfile.TemporaryDirectory(prefix="zdict-tk19a-") as tmp:
    root = Path(tmp)
    repo = _rb_repo(root)
    sa, sr = os.environ.get("ZDICT_ACTOR"), os.environ.get("ZDICT_REPO")
    try:
        _rb_env(repo, "human:alice")
        tools.dispatch("propose_revise", {"unit": "ai-coding/token",
                       "changes": {"en": _rb_fm("token", "Token", "alice token")}})
        main_tip = _rb_s(["rev-parse", "main"], repo)
        new_base = _rb_advance(repo, "dictionary/ai-coding/afk/en.md",
                               _rb_fm("afk", "Afk", "upstream afk"), "upstream afk")
        base_at_rebase = _rb_s(["rev-parse", base.BASE_REF_NAME], repo)
        main_at_rebase = _rb_s(["rev-parse", "main"], repo)
        rv = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        check("tk19 clean rebase: ok, rebased, gate re-run ok",
              rv.get("ok") is True and rv.get("rebased") is True
              and rv.get("already_up_to_date") is False and rv.get("commits") >= 1
              and rv.get("gate", {}).get("ok") is True, str(rv))
        check("tk19 branch tip moved to `to`",
              rv.get("to") == _rb_s(["rev-parse", "zdict/human/alice"], repo), str(rv))
        check("tk19 alice kept her token edit across the rebase",
              _rb_s(["show", "zdict/human/alice:dictionary/ai-coding/token/en.md"], repo)
              .endswith("alice token"), "token edit lost")
        check("tk19 branch now carries the moved afk (base content)",
              _rb_s(["show", "zdict/human/alice:dictionary/ai-coding/afk/en.md"], repo)
              .endswith("upstream afk"), "afk not synced")
        check("tk19 rebase itself never moves base or main",
              _rb_s(["rev-parse", base.BASE_REF_NAME], repo) == base_at_rebase == new_base
              and _rb_s(["rev-parse", "main"], repo) == main_at_rebase, "rebase moved base/main")
        rv2 = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        check("tk19 second rebase is a no-op (already_up_to_date, not rebased)",
              rv2.get("ok") is True and rv2.get("already_up_to_date") is True
              and rv2.get("rebased") is False, str(rv2))
        _rb_advance(repo, "dictionary/ai-coding/token/en.md",
                    _rb_fm("token", "Token", "upstream token"), "upstream token move")
        tip_before = _rb_s(["rev-parse", "zdict/human/alice"], repo)
        rvc = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        wt_alice = Path(actor.resolve_binding("human:alice", repo_root=repo).worktree)
        check("tk19 conflicting rebase -> rebase_conflict (isError)",
              rvc.get("ok") is False and rvc.get("code") == "rebase_conflict", str(rvc))
        check("tk19 conflict left the branch at its old tip + clean worktree",
              _rb_s(["rev-parse", "zdict/human/alice"], repo) == tip_before
              and _rb_s(["status", "--porcelain"], wt_alice) == "", "not rolled back")
    finally:
        _rb_restore(sa, sr)

# --- rebase re-runs the gate: an upstream removal that strands the branch -> reject ---
with tempfile.TemporaryDirectory(prefix="zdict-tk19b-") as tmp:
    root = Path(tmp)
    repo = _rb_repo(root)
    _rb_unit(repo, "note", "Note", see_also=["ai-coding/afk"])   # note -> afk
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "seed note"], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    g(["branch", "-f", base.BASE_REF_NAME, "main"], cwd=repo)
    sa, sr = os.environ.get("ZDICT_ACTOR"), os.environ.get("ZDICT_REPO")
    try:
        _rb_env(repo, "human:alice")
        tools.dispatch("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/zzz", "domain": "ai-coding",
                      "equivalents": {"en": "Zzz"}, "langs": ["en"],
                      "alignment": {"reviewed_by": None, "reviewed_on": None}},
            "facets": {"en": _rb_fm("zzz", "Zzz", "a fresh term")}})
        tip = _rb_s(["rev-parse", "zdict/human/alice"], repo)
        _rb_advance(repo, "dictionary/ai-coding/afk", None, "upstream retracts afk")
        rv = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        check("tk19 re-gate after upstream removal -> gate_rejected (branch restored)",
              rv.get("ok") is False and rv.get("code") == "gate_rejected"
              and "afk" in rv.get("error", "")
              and _rb_s(["rev-parse", "zdict/human/alice"], repo) == tip, str(rv))
    finally:
        _rb_restore(sa, sr)

# --- no_branch (actor never proposed) + no_base ---
with tempfile.TemporaryDirectory(prefix="zdict-tk19c-") as tmp:
    root = Path(tmp)
    repo = _rb_repo(root)
    sa, sr = os.environ.get("ZDICT_ACTOR"), os.environ.get("ZDICT_REPO")
    try:
        _rb_env(repo, "human:bob")   # bob has no branch yet
        nb = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        check("tk19 actor with no branch -> no_branch",
              nb.get("ok") is False and nb.get("code") == "no_branch", str(nb))
        g(["update-ref", "-d", base.BASE_BRANCH_FULL], cwd=repo)
        nob = json.loads(tools.dispatch("rebase_branch", {})["content"][0]["text"])
        check("tk19 rebase with no base -> no_base",
              nob.get("ok") is False and nob.get("code") == "no_base", str(nob))
    finally:
        _rb_restore(sa, sr)

# ===========================================================================
# tk23 — the single seam: a full lifecycle driven ONLY through the MCP tool surface
# ===========================================================================
# spec L157-164 ("one new seam, the ideal"): every externally observable behavior —
# propose/append gating (legal + illegal reviewed_by), read base+pending with
# provenance (pending != aligned), divergent/stale via review_diff, the retract
# tombstone, sync_base advance + recompute, and an only-caller rebase — exercised
# through ``server.handle_message`` (tools/call) against one throwaway repo seeded
# with a base branch + per-actor worktrees. We assert on returned payloads and
# git-visible refs/commits only, never internal calls.
def _seam_call(name, args, binding):
    r = server.handle_message({"jsonrpc": "2.0", "id": 0, "method": "tools/call",
                               "params": {"name": name, "arguments": args}}, binding)
    return r["result"]


def _seam_json(name, args, binding):
    return json.loads(_seam_call(name, args, binding)["content"][0]["text"])


with tempfile.TemporaryDirectory(prefix="zdict-tk23-") as tmp:
    root = Path(tmp)
    repo = _rb_repo(root)          # origin + repo(main) seeded token/afk, zdict/base -> main
    g(["symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main"], cwd=repo)
    base_bind = {"ok": True, "actor": "human:alice", "kind": "human", "id": "alice",
                 "branch": "zdict/human/alice",
                 "worktree": str(repo / ".git/zdict/worktrees/human-alice")}
    claude_bind = {"ok": True, "actor": "agent:claude", "kind": "agent", "id": "claude",
                   "branch": "zdict/agent/claude",
                   "worktree": str(repo / ".git/zdict/worktrees/agent-claude")}
    unbound = {"ok": False, "error": "ZDICT_ACTOR is not set"}
    sa, sr = os.environ.get("ZDICT_ACTOR"), os.environ.get("ZDICT_REPO")
    try:
        # Pin the seam to the temp clone BEFORE any write tool runs — a stray
        # sync_base against the real repo would create .git/zdict + zdict/base there.
        os.environ["ZDICT_REPO"] = str(repo)
        os.environ["ZDICT_ACTOR"] = "human:alice"
        # (1) write gate: an unbound caller is refused before any handler runs.
        ub = _seam_call("propose_add", {"sense": {"id": "ai-coding/x"}, "facets": {}}, unbound)
        check("tk23 unbound write -> actor_not_bound (server gate)",
              ub.get("isError") is True and server.ACTOR_NOT_BOUND_CODE in ub["content"][0]["text"],
              str(ub))

        # (2) sync_base through the seam reaches the handler (already up to date here).
        sb = _seam_json("sync_base", {}, base_bind)
        check("tk23 sync_base via seam reaches handler (ok)", sb.get("ok") is True, str(sb))

        # (3) legal add commits on the caller's branch only.
        add = _seam_json("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/eager", "domain": "ai-coding",
                      "equivalents": {"en": "Eager"}, "langs": ["en"],
                      "alignment": {"reviewed_by": None, "reviewed_on": None}},
            "facets": {"en": _rb_fm("eager", "Eager", "take now")}}, base_bind)
        head_after_add = _rb_s(["rev-parse", "zdict/human/alice"], repo)
        check("tk23 legal add via seam -> ok + lands on branch, not base/main",
              add.get("ok") is True
              and g(["cat-file", "-e", "zdict/human/alice:dictionary/ai-coding/eager/sense.json"],
                    cwd=repo, check_ok=False).returncode == 0
              and g(["cat-file", "-e", f"{base.BASE_REF_NAME}:dictionary/ai-coding/eager/sense.json"],
                    cwd=repo, check_ok=False).returncode != 0, str(add))


        # (4) illegal add (carries reviewed_by) rejected at append; HEAD unmoved.
        forged = _seam_json("propose_add", {
            "sense": {"schema_version": "1", "id": "ai-coding/forge", "domain": "ai-coding",
                      "equivalents": {"en": "Forge"}, "langs": ["en"],
                      "alignment": {"reviewed_by": "human:fake", "reviewed_on": None}},
            "facets": {"en": _rb_fm("forge", "Forge", "x")}}, base_bind)
        check("tk23 forged reviewed_by via seam -> gate_rejected, HEAD unmoved",
              forged.get("ok") is False and forged.get("code") == "gate_rejected"
              and _rb_s(["rev-parse", "zdict/human/alice"], repo) == head_after_add, str(forged))

        # (5) read base+pending with provenance; a pending proposal is NOT aligned.
        rev = _seam_json("propose_revise", {"unit": "ai-coding/token",
                        "changes": {"en": _rb_fm("token", "Token", "alice token")}}, base_bind)
        lk = _seam_json("lookup", {"word": "Token"}, None)   # read: no binding needed
        tok = next(m for m in lk["matches"] if m["unit"] == "ai-coding/token")
        check("tk23 lookup via seam: base not aligned + your proposal w/ provenance",
              rev.get("ok") is True and tok["base"]["state"] != "aligned"
              and any(p["actor"] == "human:alice" and p["intent"] == "revise"
                      and p.get("parent_base") for p in tok["pending"]), str(tok))


        # (6) a second actor's different edit -> review_diff flags divergent through the seam.
        os.environ["ZDICT_ACTOR"] = "agent:claude"
        _seam_json("propose_revise", {"unit": "ai-coding/token",
                   "changes": {"en": _rb_fm("token", "Token", "claude token")}}, claude_bind)
        os.environ["ZDICT_ACTOR"] = "human:alice"
        rd = _seam_json("review_diff", {}, None)
        tdiv = next(u for u in rd["units"] if u["unit"] == "ai-coding/token")
        check("tk23 review_diff via seam: token divergent across both branches",
              tdiv["divergent"] is True
              and set(tdiv["divergent_branches"]) == {"zdict/human/alice", "zdict/agent/claude"},
              str(tdiv["divergent_branches"]))

        # (7) retract tombstone through the seam: branch drops the unit.
        rt = _seam_json("propose_retract", {"unit": "ai-coding/eager", "reason": "folded away"}, base_bind)
        check("tk23 retract via seam -> ok and branch no longer has the unit",
              rt.get("ok") is True and rt.get("intent") == "retract"
              and g(["cat-file", "-e", "zdict/human/alice:dictionary/ai-coding/eager/sense.json"],
                    cwd=repo, check_ok=False).returncode != 0, str(rt))

        # (8) origin advances upstream (zdict/base now lags) -> sync_base advances it,
        #     then an explicit rebase replays the caller's branch onto the new base.
        new_up = add_upstream_commit(root)
        sb2 = _seam_json("sync_base", {}, base_bind)
        check("tk23 sync_base via seam advanced base to upstream",
              sb2.get("ok") is True and sb2.get("advanced") is True and sb2.get("to") == new_up,
              str(sb2))
        rb = _seam_json("rebase_branch", {}, base_bind)
        check("tk23 rebase_branch via seam: replayed onto new base, gate re-run ok",
              rb.get("ok") is True and rb.get("rebased") is True
              and rb.get("gate", {}).get("ok") is True
              and _rb_s(["rev-parse", base.BASE_REF_NAME], repo) == new_up, str(rb))


        # (9) open_pr pushes the caller's branch + renders the |unit|base|diff| body.
        pr_res = _seam_json("open_pr", {}, base_bind)
        check("tk23 open_pr via seam: branch pushed + table body + gh degrades",
              pr_res.get("ok") is True and pr_res.get("pushed") is True
              and "| atomic unit | base | diff | flags |" in (pr_res.get("body") or "")
              and pr_res.get("pr_created") is False,
              {k: v for k, v in pr_res.items() if k != "body"})
        remote_tip = _rb_s(["ls-remote", "origin", "refs/heads/zdict/human/alice"], repo)
        check("tk23 open_pr left the branch on origin (it really left the device)",
              remote_tip and remote_tip.split()[0] == _rb_s(["rev-parse", "zdict/human/alice"], repo),
              remote_tip)
    finally:
        _rb_restore(sa, sr)

# ===========================================================================
# tk24 — reviewed_by-on-proposal rejection (reuses the single checker's rule)
# ===========================================================================
# F0 / spec L165-167: the runtime must reject a proposal that carries or SETS
# alignment.reviewed_by, reusing the checker's existing "fabricated reviewed_by =
# error" rule as the single spec of correctness — no forked validator. This block
# pins the exact carry/set boundary and the deliberate seam split:
#   * add carrying a sign-off, revise tampering it, revise CLEARING it, and a
#     deprecate rewrite that tampers it — ALL rejected at append, HEAD unmoved;
#   * revising a signed sense's facet, or rewriting its manifest while PRESERVING
#     the sign-off (inherit) — LEGAL at append;
#   * the tree-level forbid_reviewed_by is a SEPARATE strict tool: it rejects even
#     the inherited sign-off on a proposal tree, whereas default (CI/base) mode
#     keeps the committed signed sense legal. So append's reviewed_by gate is the
#     input-level precheck, not the tree-level forbid — this asserts why.
def _tk24_signed(sid, reviewed_by):
    return {"schema_version": "1", "id": sid, "domain": "ai-coding",
            "equivalents": {"en": "Gloss", "zh": "术语"}, "langs": ["en", "zh"],
            "alignment": {"reviewed_by": reviewed_by, "reviewed_on": None}}


with tempfile.TemporaryDirectory(prefix="zdict-tk24-") as tmp:
    root = Path(tmp)
    repo = _rb_repo(root)
    _mk_sense(repo, "ai-coding", "gloss", "Gloss", "术语", reviewed_by="human:hum")  # signed in base
    g(["add", "-A"], cwd=repo)
    g(["commit", "-q", "-m", "add signed gloss"], cwd=repo)
    g(["push", "-q", "origin", "main"], cwd=repo)
    g(["branch", "-f", base.BASE_REF_NAME, "main"], cwd=repo)   # `git branch` wants the short name
    sa, sr = os.environ.get("ZDICT_ACTOR"), os.environ.get("ZDICT_REPO")
    try:
        os.environ["ZDICT_REPO"] = str(repo)
        os.environ["ZDICT_ACTOR"] = "human:alice"
        wt_alice = Path(actor.resolve_binding("human:alice", repo_root=repo).worktree)

        # (1) default (CI/base) mode keeps a committed signed sense legal (aligned) —
        #     the rule is proposal-scoped, not blanket.
        errs_d, _i = tools.check_gate(repo)
        check("tk24 CI/base default mode: committed signed sense is legal",
              errs_d == [], str(errs_d))

        # (2) tree-level forbid mode (the SEPARATE strict tool) rejects even an
        #     inherited sign-off on a tree — distinct from what append allows.
        errs_f, _i2 = tools.check_gate(repo, forbid_reviewed_by=True)
        check("tk24 tree-level forbid mode rejects the signed sense (strict proposal-tree tool)",
              bool(errs_f) and all("reviewed_by" in e for e in errs_f), str(errs_f[:1]))

        # (3) append carries the reviewed_by rule via the input-level PRECHECK:
        def _append(tool, args):
            return json.loads(tools.dispatch(tool, args)["content"][0]["text"])

        for label, res in (
            ("add carrying reviewed_by", _append("propose_add", {
                "sense": {"schema_version": "1", "id": "ai-coding/fresh", "domain": "ai-coding",
                          "equivalents": {"en": "Fresh"}, "langs": ["en"],
                          "alignment": {"reviewed_by": "human:self", "reviewed_on": None}},
                "facets": {"en": _rb_fm("fresh", "Fresh", "x")}})),
            ("revise tampering reviewed_by", _append("propose_revise", {
                "unit": "ai-coding/gloss",
                "changes": {"sense": _tk24_signed("ai-coding/gloss", "human:mallory")}})),
            ("revise CLEARING reviewed_by", _append("propose_revise", {
                "unit": "ai-coding/gloss",
                "changes": {"sense": _tk24_signed("ai-coding/gloss", None)}})),
        ):
            check(f"tk24 append rejects {label}",
                  res.get("ok") is False and res.get("code") == "gate_rejected"
                  and "reviewed_by" in res.get("error", ""), str(res))
        # nothing landed on alice's branch from the rejected ops: the branch either does
        # not exist yet, or still sits exactly at base (no diverging proposal commit).
        head_now = (_rb_s(["rev-parse", "zdict/human/alice"], repo)
                    if worktree.branch_exists("zdict/human/alice", repo_root=repo) else None)
        check("tk24 rejected appends created no proposal commit (no diverging branch)",
              head_now is None or head_now == _rb_s(["rev-parse", base.BASE_REF_NAME], repo),
              str(head_now))


        # (3b) inherit (preserve) is LEGAL at append, on two intents:
        dep_inherit = _append("propose_deprecate", {
            "unit": "ai-coding/gloss", "avoid": "prefer terminology", "reason": "ambiguous"})
        rev_inherit = _append("propose_revise", {
            "unit": "ai-coding/gloss",
            "changes": {"sense": _tk24_signed("ai-coding/gloss", "human:hum")}})
        check("tk24 append accepts inherit on a signed sense (deprecate + revise)",
              dep_inherit.get("ok") is True and rev_inherit.get("ok") is True,
              str([dep_inherit.get("code"), rev_inherit.get("code")]))
        check("tk24 inherit preserved the human sign-off on the branch",
              "human:hum" in _rb_s(["show", "zdict/human/alice:dictionary/ai-coding/gloss/sense.json"], repo),
              "reviewed_by not preserved")

        # (4) the deliberate seam split, on the real branch: append runs DEFAULT mode
        #     (inherit legal), while the standalone tree-level forbid tool rejects that
        #     same inherited sign-off — proving append reuses the precheck, not the tree
        #     forbid, and that the two are one checker's rule seen from different seams.
        wt_alice = Path(actor.resolve_binding("human:alice", repo_root=repo).worktree)
        errs_default, _ = tools.check_gate(wt_alice)
        errs_forbid, _ = tools.check_gate(wt_alice, forbid_reviewed_by=True)
        check("tk24 seam split: inherited sign-off passes default gate but the tree-forbid tool rejects it",
              errs_default == [] and bool(errs_forbid)
              and all("reviewed_by" in e for e in errs_forbid),
              f"default={errs_default[:1]} forbid={errs_forbid[:1]}")
    finally:
        _rb_restore(sa, sr)

# --- 9. guard: tk2 left no side effects in the real repo ---



check("real repo has no .git/zdict side effect",
      not (REPO_ROOT / ".git" / "zdict").exists(),
      "tk2 primitives ran only against temp fixtures")

print()
if _failures:
    print(f"FAIL — {len(_failures)} selftest assertion(s) failed: {_failures}", file=sys.stderr)
    sys.exit(1)
print("OK — zdict-worktree tk2/tk7/tk8/tk9/tk10/tk11/tk13/tk6/tk12/tk14-tk18/tk19 primitives + tk23 single-seam end-to-end + tk24 reviewed_by-on-proposal rejection (reuse checker seam) + sync_base + propose ledger (add/revise/deprecate/retract) + append gate + retract tombstone gate + rebase_branch + read surface + open_pr selftest passed.")
sys.exit(0)
