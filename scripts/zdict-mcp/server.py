#!/usr/bin/env python3
"""ZDict runtime — stdio MCP server shell (tk0).

A **stateless, per-session** process speaking JSON-RPC 2.0 over stdio. It holds
no state: everything lives in git. This module implements the MCP lifecycle
(``initialize`` / ``notifications/initialized`` / ``ping`` / ``tools/list`` /
``tools/call``) and dispatches tool calls to the registry in ``tools.py``.

Python stdlib only — the repo's stance is "no package runtime" (ADR 0003), so
the protocol loop is hand-rolled rather than pulled from an ``mcp`` package.

tk0 = transport + registration only; every tool returns ``not_implemented``.

Usage:
    python3 scripts/zdict-mcp/server.py            # serve over stdio
    python3 -m zdict-mcp.server                    # same, from scripts/
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

try:  # package import (python3 -m zdict-mcp.server)
    from . import tools
except ImportError:  # direct script run (python3 scripts/zdict-mcp/server.py)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import tools  # type: ignore

# MCP protocol constants (identifiers centralised per repo style).
PROTOCOL_VERSION = "2025-06-18"
SERVER_NAME = "zdict-mcp"
SERVER_VERSION = "0.0.0-tk0"

# JSON-RPC error codes.
PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

# Methods that are notifications (no id, no response).
NOTIFICATION_INITIALIZED = "notifications/initialized"


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message, data=None):
    err = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": msg_id, "error": err}


def _initialize(msg_id, params):
    # Echo the client's requested protocol version when present, else our own.
    version = (params or {}).get("protocolVersion", PROTOCOL_VERSION)
    return _result(
        msg_id,
        {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
        },
    )


def _tools_call(msg_id, params):
    name = (params or {}).get("name")
    if not isinstance(name, str):
        return _error(msg_id, INVALID_PARAMS, "tools/call requires a string 'name'")
    if not tools.is_registered(name):
        # Unknown tool = a transport/protocol error, NOT a not_implemented result.
        return _error(msg_id, INVALID_PARAMS, f"unknown tool: {name!r}")
    arguments = (params or {}).get("arguments", {})
    return _result(msg_id, tools.dispatch(name, arguments))


def handle_message(msg):
    """Pure: one parsed JSON-RPC message -> response dict, or ``None``.

    ``None`` means no reply is due (a notification). Keeping this free of I/O
    makes the protocol behaviour directly testable without a subprocess.
    """
    if not isinstance(msg, dict):
        return _error(None, INVALID_REQUEST, "expected a single JSON-RPC object")

    msg_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params")

    if not isinstance(method, str):
        return _error(msg_id, INVALID_REQUEST, "missing 'method'")

    if method == "initialize":
        return _initialize(msg_id, params)
    if method == NOTIFICATION_INITIALIZED:
        return None  # notification: no response
    if method == "ping":
        return _result(msg_id, {})
    if method == "tools/list":
        return _result(msg_id, {"tools": tools.list_tools()})
    if method == "tools/call":
        return _tools_call(msg_id, params)

    # A notification (no id) to an unknown method gets no reply; a request gets
    # a Method-not-found error.
    if msg_id is None:
        return None
    return _error(msg_id, METHOD_NOT_FOUND, f"method not found: {method}")


def serve(stdin=None, stdout=None):
    """Read line-delimited JSON-RPC from ``stdin``, write replies to ``stdout``.

    One message per line; replies are flushed immediately so the host client is
    never starved. A blank line or unparseable line yields a JSON-RPC error
    (parse errors carry ``id: null`` per spec).
    """
    stdin = stdin if stdin is not None else sys.stdin
    stdout = stdout if stdout is not None else sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError as exc:
            reply = _error(None, PARSE_ERROR, f"parse error: {exc}")
        else:
            reply = handle_message(msg)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()


def main(argv=None):
    serve()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
