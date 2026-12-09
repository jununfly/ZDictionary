#!/usr/bin/env python3
"""selftest-zdict-worktree.py — gate-of-the-gate for tk2/tk7 git primitives.

Covers the *internal* primitives (worktree lifecycle, sync lock, fetch-under-
lock, LocalDictBase define/resolve) at the git-visible-outcome level, per the
tk1/tk2 decision: no MCP-seam exposure yet (sync_base/lookup/propose handlers
stay not_implemented until tk8/tk10/tk14 wire them).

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
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent / "zdict-mcp"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR))

import actor  # noqa: E402
import base  # noqa: E402
import lock  # noqa: E402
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
    pr = worktree.prune_worktrees(repo_root=repo)
    check("prune ok", pr["pruned"] is True)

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

# --- 9. guard: tk2 left no side effects in the real repo ---
check("real repo has no .git/zdict side effect",
      not (REPO_ROOT / ".git" / "zdict").exists(),
      "tk2 primitives ran only against temp fixtures")

print()
if _failures:
    print(f"FAIL — {len(_failures)} selftest assertion(s) failed: {_failures}", file=sys.stderr)
    sys.exit(1)
print("OK — zdict-worktree tk2/tk7/tk8 primitives + sync_base selftest passed.")
sys.exit(0)
