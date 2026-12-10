#!/usr/bin/env python3
"""selftest-zdict-mcp.py — gate-of-the-gate for the ZDict runtime MCP shell.

Mirrors the style of ``selftest-check-dictionary.py``: drive the seam, assert
externally observable behavior, exit non-zero on any violation.

The seam = the MCP tool-dispatch surface (docs/plans/zdict-runtime/spec.md
§Testing); nothing here mocks git or the checker's rules. It proves:
  * tk0 — transport + registration + the not_implemented contract + reuse seams.
  * tk1 — ZDICT_ACTOR parsing, actor→(branch, worktree) binding derivation, and
    the write-path gate (unbound write -> actor_not_bound; reads never blocked).
  * tk3 — check_gate is the single gate entry: the CLI (CI) and check_gate agree
    on the same tree, the loaded validator *is* check-dictionary.py, and the
    shell forks no second validator.
  * tk10 — propose_add/propose_revise are registered + wired to the real handler
    (env-driven, gated); the git-facing propose seam itself runs in
    selftest-zdict-worktree.py against ZDICT_REPO=temp.

Run: python3 scripts/selftest-zdict-mcp.py
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent / "zdict-mcp"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR))

import actor  # noqa: E402
import server  # noqa: E402
import tools  # noqa: E402

_failures = []


def check(name, cond, detail=""):
    if cond:
        print(f"  ok  - {name}")
    else:
        print(f"  FAIL- {name}  {detail}")
        _failures.append(name)


# 1. registry identity comes from the module, not a hand-count.
check("TOOL_NAMES non-empty", bool(tools.TOOL_NAMES))
check("all tools have distinct names", len(set(tools.TOOL_NAMES)) == len(tools.TOOL_NAMES),
      str(tools.TOOL_NAMES))

# 2. initialize handshake.
init = server.handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                              "params": {"protocolVersion": server.PROTOCOL_VERSION}})
check("initialize returns result", init.get("id") == 1 and "result" in init, str(init))
info = init["result"]
check("initialize carries serverInfo.name", info["serverInfo"]["name"] == server.SERVER_NAME)
check("initialize declares tools capability", "tools" in info.get("capabilities", {}))

# 3. tools/list exposes the full declared surface.
tl = server.handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
listed = [t["name"] for t in tl["result"]["tools"]]
check("tools/list == TOOL_NAMES", listed == tools.TOOL_NAMES, f"{listed} != {tools.TOOL_NAMES}")
for t in tl["result"]["tools"]:
    if "inputSchema" not in t or "name" not in t:
        check(f"tool {t} schema present", False)
        break
else:
    check("every listed tool has name+inputSchema", True)

# 4. every not-yet-implemented tool returns the not_implemented contract (never a
#    silent success). Implemented handlers (sync_base tk8, propose_add/revise tk10)
#    are EXCLUDED here so this protocol test never drives a real git operation
#    against the caller's clone — their seam coverage lives in
#    selftest-zdict-worktree.py (ZDICT_REPO=temp + ZDICT_ACTOR).
check("sync_base is implemented (tk8)", "sync_base" in tools.IMPLEMENTED_HANDLERS)
check("propose_add is implemented (tk10)", "propose_add" in tools.IMPLEMENTED_HANDLERS)
check("propose_revise is implemented (tk10)", "propose_revise" in tools.IMPLEMENTED_HANDLERS)
check("lookup is implemented (tk14)", "lookup" in tools.IMPLEMENTED_HANDLERS)
check("list_domain is implemented (tk15)", "list_domain" in tools.IMPLEMENTED_HANDLERS)
check("scan is implemented (tk15)", "scan" in tools.IMPLEMENTED_HANDLERS)
check("search_by_state is implemented (tk16)", "search_by_state" in tools.IMPLEMENTED_HANDLERS)
check("review_diff is implemented (tk17)", "review_diff" in tools.IMPLEMENTED_HANDLERS)
check("open_pr is implemented (tk18)", "open_pr" in tools.IMPLEMENTED_HANDLERS)
check("propose_deprecate is implemented (tk11)", "propose_deprecate" in tools.IMPLEMENTED_HANDLERS)
check("propose_retract is implemented (tk12)", "propose_retract" in tools.IMPLEMENTED_HANDLERS)
check("rebase_branch is implemented (tk19)", "rebase_branch" in tools.IMPLEMENTED_HANDLERS)
# After tk19 every declared tool is wired; the not_implemented scaffold path stays
# only as a *contract* (registered != implemented). With no live stub, drive it directly.
_stubs = [n for n in tools.TOOL_NAMES if n not in tools.IMPLEMENTED_HANDLERS]
check("all declared tools are implemented (tk19)", _stubs == [], str(_stubs))
_stub_res = tools._stub("a_hypothetical_unimplemented_tool")({})
check("not_implemented contract (via _stub): isError, never a silent success",
      _stub_res.get("isError") is True and tools.NOT_IMPLEMENTED_CODE in _stub_res["content"][0]["text"],
      str(_stub_res))

# 5. unknown tool = JSON-RPC invalid-params error, NOT a not_implemented result.
bad = server.handle_message({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
                             "params": {"name": "no_such_tool", "arguments": {}}})
check("unknown tool -> INVALID_PARAMS", bad.get("error", {}).get("code") == server.INVALID_PARAMS,
      str(bad))

# 6. unknown method = method-not-found.
m = server.handle_message({"jsonrpc": "2.0", "id": 5, "method": "resources/list"})
check("unknown method -> METHOD_NOT_FOUND", m.get("error", {}).get("code") == server.METHOD_NOT_FOUND,
      str(m))

# 7. initialized notification = no reply.
check("initialized notification -> None",
      server.handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None)

# 8. reuse seam: the single checker loads and exposes check().
ck = tools.load_checker()
check("load_checker exposes check()", callable(getattr(ck, "check", None)))

# 9. check_gate returns the checker's (errors, infos) shape.
errors, infos = tools.check_gate(REPO_ROOT)
check("check_gate returns (list, list)", isinstance(errors, list) and isinstance(infos, list),
      f"{type(errors)} {type(infos)}")

# 9b. tk3 — check_gate is THE single gate entry; append/review + CI share one truth.
#     (i) the loaded validator literally *is* scripts/check-dictionary.py;
#     (ii) the CLI (what CI runs) and check_gate agree on the same tree;
#     (iii) the runtime shell never forks a second validator.
ck_path = Path(getattr(ck, "__file__", "")).resolve()
check("load_checker resolves to check-dictionary.py",
      ck_path == (REPO_ROOT / "scripts" / "check-dictionary.py").resolve(), str(ck_path))

ci = subprocess.run(
    [sys.executable, str(REPO_ROOT / "scripts" / "check-dictionary.py"), "--json"],
    capture_output=True, text=True, timeout=30, cwd=str(REPO_ROOT),
)
ci_data = json.loads(ci.stdout)
check("CI --json errors == check_gate errors", ci_data["errors"] == list(errors),
      f"{len(ci_data['errors'])} != {len(errors)}")
check("CI --json senses == check_gate infos", ci_data["senses"] == list(infos),
      f"{len(ci_data['senses'])} != {len(infos)}")
check("CI --json ok == (check_gate had no errors)",
      ci_data["ok"] == (len(errors) == 0), str(ci_data.get("ok")))
check("CI exit code == 0 iff no errors", (ci.returncode == 0) == (len(errors) == 0),
      str(ci.returncode))

_shell_src = "\n".join(p.read_text(encoding="utf-8") for p in PKG_DIR.glob("*.py"))
check("no forked validator: shell defines no check(", "def check(" not in _shell_src)
check("no forked validator: shell does not import jsonschema",
      "import jsonschema" not in _shell_src)

# 9c. tk4 — check_gate forwards forbid_reviewed_by (the proposal-mode rule).
with tempfile.TemporaryDirectory(prefix="zdict-tk4-") as troot:
    _t = Path(troot)
    (_t / "schema").mkdir(parents=True)
    shutil.copy(REPO_ROOT / "schema" / "sense.schema.json", _t / "schema")
    shutil.copy(REPO_ROOT / "schema" / "facet.schema.json", _t / "schema")
    (_t / "domains.json").write_text(json.dumps(
        {"schema_version": "1", "domains": [{"slug": "ai-coding"}]}))
    _sd = _t / "dictionary" / "ai-coding" / "signed"
    _sd.mkdir(parents=True)
    (_sd / "sense.json").write_text(json.dumps({
        "schema_version": "1", "id": "ai-coding/signed", "domain": "ai-coding",
        "equivalents": {"en": "Signed", "zh": "已签核"}, "langs": ["en", "zh"],
        "alignment": {"reviewed_by": "human:h", "reviewed_on": "2026-12-10"}}))
    for _lg, _w in (("en", "Signed"), ("zh", "已签核")):
        (_sd / f"{_lg}.md").write_text(
            f"---\nsense: ai-coding/signed\nlang: {_lg}\nword: {_w}\nstatus: ready\n---\n# {_w}\nbody\n")
    _errs_d, _ = tools.check_gate(_t)
    _errs_p, _ = tools.check_gate(_t, forbid_reviewed_by=True)
    check("check_gate default mode: signed sense stays legal (aligned)", _errs_d == [], str(_errs_d))
    check("check_gate forbid_reviewed_by=True rejects the carried sign-off",
          bool(_errs_p) and all("reviewed_by" in e for e in _errs_p), str(_errs_p))

# 10. serve() end-to-end over a fake stdio pipe.
in_lines = "\n".join([
    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
]) + "\n"
out = io.StringIO()
server.serve(stdin=io.StringIO(in_lines), stdout=out)
replies = [json.loads(l) for l in out.getvalue().splitlines() if l.strip()]
check("serve emits 2 replies (notification suppressed)", len(replies) == 2, str(len(replies)))
check("serve reply ids == [1, 2]", [r["id"] for r in replies] == [1, 2], str(replies))

# 11. real subprocess transport (proves it runs as a per-session process).
proc = subprocess.run(
    [sys.executable, str(PKG_DIR / "server.py")],
    input=in_lines, capture_output=True, text=True, timeout=30,
)
sub = [json.loads(l) for l in proc.stdout.splitlines() if l.strip()]
check("subprocess exit 0", proc.returncode == 0, proc.stderr)
check("subprocess initialize + tools/list", len(sub) == 2 and sub[0]["result"]["serverInfo"]["name"] == server.SERVER_NAME,
      proc.stdout)


# ===========================================================================
# tk1 — ZDICT_ACTOR identity + actor→(branch, worktree) binding
# ===========================================================================

def _raises(fn, *a):
    try:
        fn(*a)
        return False
    except actor.ActorError:
        return True


# 12. valid parses.
check("parse human:alice", actor.parse_actor("human:alice") == ("human", "alice"))
check("parse agent:claude", actor.parse_actor("agent:claude") == ("agent", "claude"))

# 13. illegal identity is always rejected, never defaulted.
for bad in [None, "", "alice", "bot:alice", "human:alice:x", "human:", ":alice",
            "human:bad/id", "human:.dot", "human:-dash", "human:a..b", "human:x.lock"]:
    check(f"reject {bad!r}", _raises(actor.parse_actor, bad))

# 14. read/write partition (single source, mirrors §6).
reads, writes = tools.read_tool_names(), tools.write_tool_names()
check("read/write disjoint", set(reads).isdisjoint(writes))
check("read|write == all tools", set(reads) | set(writes) == set(tools.TOOL_NAMES))
check("7 write tools", len(writes) == 7, str(writes))
check("5 read tools", len(reads) == 5, str(reads))

# 15. binding derivation is pure + git/path-safe.
b = actor.resolve_binding("human:alice", repo_root="/tmp/zdict-fake")
check("binding.actor", b.actor == "human:alice", b.actor)
check("binding.branch", b.branch == "zdict/human/alice", b.branch)
check("binding.worktree in .git", b.worktree.startswith("/tmp/zdict-fake/.git/zdict/worktrees/"), b.worktree)
check("binding.worktree slug", b.worktree.endswith("human-alice"), b.worktree)
check("resolve_binding raises on bad", _raises(actor.resolve_binding, "nope", "/tmp"))

# 16. seam: initialize echo + write gate.
bound = {"ok": True, "actor": "agent:claude", "kind": "agent", "id": "claude",
         "branch": "zdict/agent/claude", "worktree": "/x/.git/zdict/worktrees/agent-claude"}
unbound = {"ok": False, "error": "ZDICT_ACTOR is not set"}

ini = server.handle_message({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {}}, unbound)
check("initialize echoes unbound binding", ini["result"].get("zdict", {}).get("binding", {}).get("ok") is False, str(ini))
inib = server.handle_message({"jsonrpc": "2.0", "id": 11, "method": "initialize", "params": {}}, bound)
check("initialize echoes bound branch", inib["result"]["zdict"]["binding"]["branch"] == "zdict/agent/claude", str(inib))

wb = server.handle_message({"jsonrpc": "2.0", "id": 12, "method": "tools/call",
                            "params": {"name": "propose_add", "arguments": {}}}, unbound)
check("unbound + write -> actor_not_bound", wb["result"].get("isError") is True
      and server.ACTOR_NOT_BOUND_CODE in wb["result"]["content"][0]["text"], str(wb))
# (tk19: no write tool is a stub anymore, so the old "bound + stubbed write ->
#  not_implemented" probe is retired; the not_implemented *contract* is checked
#  directly via _stub above, and "bound + real write tool reaches its handler" is
#  covered by id 135 below. Driving a real write tool here would run git.)

# bound + a *real* write tool, but no ZDICT_ACTOR env -> the handler's own actor
# re-resolution fails cleanly (isError). Proves the write gate reaches the real
# handler and the handler is env-driven, not arg-driven. Env is isolated so this
# is deterministic and can never touch the caller's clone (ZDICT_REPO -> a throwaway).
_saved_actor = os.environ.get("ZDICT_ACTOR")
_saved_repo = os.environ.get("ZDICT_REPO")
os.environ.pop("ZDICT_ACTOR", None)
os.environ["ZDICT_REPO"] = tempfile.mkdtemp(prefix="zdict-norepo-")
wr = server.handle_message({"jsonrpc": "2.0", "id": 135, "method": "tools/call",
                            "params": {"name": "propose_add", "arguments": {"sense": {"id": "x/y"}}}},
                           bound)
check("bound + real write tool, no actor env -> actor_not_bound isError",
      wr["result"].get("isError") is True
      and "actor_not_bound" in wr["result"]["content"][0]["text"], str(wr))
shutil.rmtree(os.environ["ZDICT_REPO"], ignore_errors=True)
if _saved_actor is None:
    os.environ.pop("ZDICT_ACTOR", None)
else:
    os.environ["ZDICT_ACTOR"] = _saved_actor
if _saved_repo is None:
    os.environ.pop("ZDICT_REPO", None)
else:
    os.environ["ZDICT_REPO"] = _saved_repo
# unbound + a read tool must NOT be rejected for a missing actor (read is
# first-class, Q1). Every read tool is now real, so ZDICT_REPO is pointed at an
# empty temp dir — there is no zdict/base there, so the handler fails at no_base,
# never at actor_not_bound. That proves the server write gate never touches reads,
# with zero git side effects (the empty dir is not even a repo).
_saved_repo = os.environ.get("ZDICT_REPO")
_empty = tempfile.mkdtemp(prefix="zdict-rd-")
os.environ["ZDICT_REPO"] = _empty
rc = server.handle_message({"jsonrpc": "2.0", "id": 14, "method": "tools/call",
                            "params": {"name": "review_diff", "arguments": {}}}, unbound)
shutil.rmtree(_empty, ignore_errors=True)
if _saved_repo is None:
    os.environ.pop("ZDICT_REPO", None)
else:
    os.environ["ZDICT_REPO"] = _saved_repo
check("unbound + read -> reaches handler (no_base), never actor-blocked",
      tools.NOT_IMPLEMENTED_CODE not in rc["result"]["content"][0]["text"]
      and server.ACTOR_NOT_BOUND_CODE not in rc["result"]["content"][0]["text"]
      and "no_base" in rc["result"]["content"][0]["text"], str(rc))

# 17. resolve_startup_binding reads the env (static injection point).
_saved = os.environ.get("ZDICT_ACTOR")
os.environ.pop("ZDICT_ACTOR", None)
check("startup unbound without env", server.resolve_startup_binding().get("ok") is False)
os.environ["ZDICT_ACTOR"] = "agent:claude"
sb = server.resolve_startup_binding()
check("startup bound with env", sb.get("ok") is True and sb.get("branch") == "zdict/agent/claude", str(sb))
if _saved is None:
    os.environ.pop("ZDICT_ACTOR", None)
else:
    os.environ["ZDICT_ACTOR"] = _saved

# 18. subprocess with ZDICT_ACTOR injected (per-actor startup config). All write
# tools are real now (tk19), so this exercises the REAL rebase handler in a genuine
# per-session process: pointed at an empty throwaway ZDICT_REPO (no zdict/base), it
# must reach the handler and degrade cleanly to no_base — proving the write gate lets
# a bound actor through end-to-end and never touches the caller's clone.
bound_lines = "\n".join([
    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                "params": {"name": "rebase_branch", "arguments": {}}}),
]) + "\n"
p2 = subprocess.run([sys.executable, str(PKG_DIR / "server.py")], input=bound_lines,
                    capture_output=True, text=True, timeout=30,
                    env={**os.environ, "ZDICT_ACTOR": "agent:claude",
                         "ZDICT_REPO": tempfile.mkdtemp(prefix="zdict-sub-")})
s2 = [json.loads(l) for l in p2.stdout.splitlines() if l.strip()]
check("subprocess bound: exit 0", p2.returncode == 0, p2.stderr)
check("subprocess bound: initialize branch", len(s2) >= 1
      and s2[0]["result"].get("zdict", {}).get("binding", {}).get("branch") == "zdict/agent/claude", p2.stdout)
check("subprocess bound: real rebase handler reached -> no_base (isError, clean)",
      len(s2) >= 2 and s2[1]["result"].get("isError") is True
      and "no_base" in s2[1]["result"]["content"][0]["text"], p2.stdout)

print()
if _failures:
    print(f"FAIL — {len(_failures)} selftest assertion(s) failed: {_failures}", file=sys.stderr)
    sys.exit(1)
print("OK — zdict-mcp tk0/tk1 shell selftest passed.")
sys.exit(0)
