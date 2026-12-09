#!/usr/bin/env python3
"""ZDict runtime — stdio MCP server shell (tk0/tk1).

A **stateless, per-session** process speaking JSON-RPC 2.0 over stdio. It holds
no state: everything lives in git. This module implements the MCP lifecycle
(``initialize`` / ``notifications/initialized`` / ``ping`` / ``tools/list`` /
``tools/call``) and dispatches tool calls to the registry in ``tools.py``.

Python stdlib only — the repo's stance is "no package runtime" (ADR 0003), so
the protocol loop is hand-rolled rather than pulled from an ``mcp`` package.

tk0 = transport + registration (every tool returns ``not_implemented``).
tk1 = actor identity: resolve ``ZDICT_ACTOR`` at spawn (``actor.py``), echo the
resolved binding in ``initialize``, and gate write-path tools on a valid binding
(``actor_not_bound``) — reads are never blocked by a missing actor.

Usage:
    python3 scripts/zdict-mcp/server.py            # serve over stdio
    python3 -m zdict-mcp.server                    # same, from scripts/
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:  # package import (python3 -m zdict-mcp.server)
    from . import tools, actor
except ImportError:  # direct script run (python3 scripts/zdict-mcp/server.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import tools  # type: ignore
    import actor  # type: ignore

# MCP protocol constants (identifiers centralised per repo style).
PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "zdict-mcp"
SERVER_VERSION = "0.0.0-tk1"

# JSON-RPC error codes.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

# Methods that are notifications (no id, no response).
NOTIFICATION_INITIALIZED = "notifications/initialized"

# Write-path gate (tk1): a write tool needs a bound ZDICT_ACTOR. Reads never do.
ACTOR_NOT_BOUND_CODE = "actor_not_bound"
WRITE_TOOL_NAMES = set(tools.write_tool_names())


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": err}


def resolve_startup_binding():
    """Resolve ``ZDICT_ACTOR`` once at spawn (static injection).

    Never raises: a missing/invalid actor must not block a read-first-class
    session (ADR 0003 Q1). Returns a dict for the ``initialize`` echo — either
    ``{"ok": True, ...binding}`` or ``{"ok": False, "error": ...}``.
    """
    try:
        return {"ok": True, **actor.resolve_binding().to_dict()}
    except actor.ActorError as exc:
        return {"ok": False, "error": str(exc)}


def _initialize(msg_id, params, binding=None):
    # Echo the client's requested protocol version when present, else our own.
    version = (params or {}).get("protocolVersion", PROTOCOL_VERSION)
    result = {
        "protocolVersion": version,
        "capabilities": {"tools": {"listChanged": False}},
        "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
    }
    if binding is not None:
        # tk1: surface the resolved actor binding so the host/Agent sees whose
        # branch this session would write (echo only — no git/worktree is built).
        result["zdict"] = {"binding": binding}
    return _result(msg_id, result)


def _actor_not_bound(name):
    """A write tool called without a bound actor: a tool *result* (isError=true)."""
    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"{ACTOR_NOT_BOUND_CODE}: write tool '{name}' needs a valid "
                    "ZDICT_ACTOR ('human:<id>' / 'agent:<id>') bound at spawn. "
                    "Read tools are unaffected."
                ),
            }
        ],
        "isError": True,
    }


def _tools_call(msg_id, params, binding=None):
    name = (params or {}).get("name")
    if not isinstance(name, str):
        return _error(msg_id, INVALID_PARAMS, "tools/call requires a string 'name'")
    if not tools.is_registered(name):
        # Unknown tool = a transport/protocol error, NOT a not_implemented result.
        return _error(msg_id, INVALID_PARAMS, f"unknown tool: {name!r}")
    # tk1 write gate: a *resolved* binding that failed blocks write tools only.
    if name in WRITE_TOOL_NAMES and binding is not None and not binding.get("ok"):
        return _result(msg_id, _actor_not_bound(name))
    arguments = (params or {}).get("arguments", {})
    return _result(msg_id, tools.dispatch(name, arguments))


def handle_message(msg, binding=None):
    """Pure: one parsed JSON-RPC message -> response dict, or ``None``.

    ``None`` means no reply is due (a notification). Keeping this free of I/O
    makes the protocol behaviour directly testable without a subprocess.
    ``binding`` is the resolved actor binding (see ``resolve_startup_binding``);
    ``None`` means "no binding under test" — the write gate stays inert so the
    pure-protocol tests still see ``not_implemented`` for every tool.
    """
    if not isinstance(msg, dict):
        return _error(None, INVALID_REQUEST, "expected a single JSON-RPC object")

    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params")

    if not isinstance(method, str):
        return _error(msg_id, INVALID_REQUEST, "missing 'method'")

    if method == "initialize":
        return _initialize(msg_id, params, binding)
    if method == NOTIFICATION_INITIALIZED:
        return None  # notification: no response
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": tools.list_tools()})
    if method == "tools/call":
        return _tools_call(msg_id, params, binding)

    # A notification (no id) to an unknown method gets no reply; a request gets
    # a Method-not-found error.
    if msg_id is None:
        return None
    return _error(msg_id, METHOD_NOT_FOUND, f"method not found: {method}")


def serve(stdin=None, stdout=None):
    """Read line-delimited JSON-RPC from ``stdin``, write replies to ``stdout``.

    One message per line; replies are flushed immediately so the host client is
    never starved. A blank line or unparseable line yields a JSON-RPC error
    (parse errors carry ``id: null`` per spec). The actor binding is resolved
    once here — at process start — and carried into every reply.
    """
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    binding = resolve_startup_binding()
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            reply = _error(None, PARSE_ERROR, f"parse error: {exc}")
        else:
            reply = handle_message(msg, binding)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def main(argv=None):
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
