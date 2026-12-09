"""ZDict runtime — stdio MCP server shell (ADR 0003).

tk0 delivers the transport + tool-registration skeleton only. Every tool
handler is a `not_implemented` placeholder; real logic arrives in later
tickets. This shell is a stateless, stdlib-only process per session: it shells
out to `git` and reuses the single structural checker
(`scripts/check-dictionary.py`) rather than forking a validator, so git stays
the sole source of truth and `alignment.reviewed_by` stays human-only.
"""
