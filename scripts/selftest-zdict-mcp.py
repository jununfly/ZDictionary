#!/usr/bin/env python3
"""selftest-zdict-mcp.py — gate-of-the-gate for the tk0 MCP server shell.

Mirrors the style of ``selftest-check-dictionary.py``: drive the seam, assert
externally observable behavior, exit non-zero on any violation.

tk0 seam = the MCP tool-dispatch surface. The spec pins testing to that single
seam (docs/plans/zdict-runtime/spec.md §Testing); nothing here mocks git or the
checker's rules — it proves the shell (transport + registration + the
not_implemented contract) and that the reuse seams are wired and correct.

Run: python3 scripts/selftest-zdict-mcp.py
"""
from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent / "zdict-mcp"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PKG_DIR))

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

# 4. every registered tool returns the not_implemented contract (never success).
for name in tools.TOOL_NAMES:
    res = server.handle_message({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
                                 "params": {"name": name, "arguments": {}}})
    body = res["result"]
    txt = body["content"][0]["text"]
    check(f"{name} -> not_implemented", body.get("isError") is True
          and tools.NOT_IMPLEMENTED_CODE in txt, str(res))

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

print()
if _failures:
    print(f"FAIL — {len(_failures)} selftest assertion(s) failed: {_failures}", file=sys.stderr)
    sys.exit(1)
print("OK — zdict-mcp tk0 shell selftest passed.")
sys.exit(0)
