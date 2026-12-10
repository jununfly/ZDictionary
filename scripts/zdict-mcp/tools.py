"""Tool registry for the ZDict runtime MCP shell.

tk0 = shell + registration. Two things live here:

1. The tool surface declared in `docs/plans/zdict-runtime/design-overview.md` §6
   (12 tools), each with an MCP ``inputSchema`` and a placeholder handler that
   returns a structured ``not_implemented`` result — never a silent success.
   The concrete handler logic lands in later tickets (tasks 2-9).

2. The *reuse seams* the spec names ("a Python-stdlib shell that shells out to
   ``git`` and imports/reuses the existing structural checker"):
   ``load_checker`` / ``check_gate`` (in-process importlib over the hyphenated
   ``check-dictionary.py``) and ``run_git``. tk0 wires these so later handlers
   plug in without touching the protocol loop; no tk0 handler calls them yet.

Draft signatures: §6 marks them "签名待评审" — the schemas are structural
placeholders, not a frozen contract.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

# --- reuse seams (stdlib only; ADR 0003 L46-47, spec L128-130) ---------------

# This package lives at <repo>/scripts/zdict-mcp/, so repo root is two up.
# actor.py imports this single definition (no second REPO_ROOT to drift).
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CHECKER_PATH = REPO_ROOT / "scripts" / "check-dictionary.py"

CHECKER_MODULE_NAME = "zdict_check_dictionary"  # import-statement-unsafe name (hyphen)


def runtime_repo_root():
    """The git repo this session operates on (single point; ADR 0003 "one clone").

    ``ZDICT_REPO`` overrides the clone that ships this package — so the repo-
    scoped write tools (``sync_base`` now, ``propose_*``/``open_pr`` later) can
    be driven against a throwaway fixture in tests while a real session leaves
    it unset and acts on its own clone. ``run_git``'s default cwd is this.
    """
    env = os.environ.get("ZDICT_REPO")
    return Path(env) if env else REPO_ROOT


def load_checker():
    """Import the single structural checker by file path.

    ``check-dictionary.py`` has a hyphenated filename and cannot be addressed by
    an ``import`` statement, so load it via importlib. Returns the module (which
    exposes ``check(root) -> (errors, infos)``). This is the *only* validator —
    the runtime never forks a second one.
    """
    spec = importlib.util.spec_from_file_location(CHECKER_MODULE_NAME, CHECKER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load checker at {CHECKER_PATH}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def check_gate(root, forbid_reviewed_by=False, extra_registered=None):
    """Run the structural gate over a tree and return ``(errors, infos)``.

    **The single gate entry (tk3 / Q13).** This is the one hook the *append*
    (propose_*) and *review* (rebase_branch) paths call; CI invokes the very same
    validator directly as ``scripts/check-dictionary.py``. All three consumers
    therefore share one truth — the runtime never forks a second checker (design
    -overview L109 "不另造校验"); ``selftest-zdict-mcp.py`` mechanically holds
    that invariant (CI verdict == this call, and no second validator exists).

    ``forbid_reviewed_by`` (tk4) is the tree-level proposal mode: a proposal that
    carries or sets ``alignment.reviewed_by`` is illegal (strict, spec L131-133).
    It is a *standalone tree / CI* tool. The **append (tk13) and rebase (tk19)**
    re-runs do NOT pass it — a branch tree is ``base + proposals`` and legitimately
    inherits signed senses, so those paths run default mode + ``extra_registered``
    and instead reject a sign-off change via ``propose._gate_precheck`` (inherit OK,
    add/change/clear rejected).

    ``extra_registered`` (tk6) is the set of sense ids still registered **in base**
    though absent from ``root`` — the units this branch has *retracted* (a tombstone
    whose real removal lands only at merge). A ``see_also`` into that set is not a
    dangling error at append/review; the append path supplies it from
    ``flags.tombstoned_ids``. CI/base omit it (None) so a merged-away unit leaves a
    genuine dangling reference the maintainer must reconcile.

    Delegates entirely to the checker's ``check``. The gate validates *structure
    only* — it never derives or writes ``alignment.reviewed_by`` (ADR 0002).
    """
    return load_checker().check(
        Path(root), forbid_reviewed_by=forbid_reviewed_by, extra_registered=extra_registered
    )


def run_git(args, cwd=None):
    """Shell out to ``git`` (stateless helper; the only place git is invoked).

    Defaults to ``runtime_repo_root()`` (so ``ZDICT_REPO`` redirects it in
    tests). ``sync_base`` (tk8) is the first caller; ``propose_*``/``open_pr``
    (tasks 3-6) follow.
    """
    root = Path(cwd) if cwd is not None else runtime_repo_root()
    return subprocess.run(
        ["git", *args],
        cwd=str(root),
        capture_output=True,
        text=True,
    )


# --- not_implemented contract (honest: registered != implemented) ------------

NOT_IMPLEMENTED_CODE = "not_implemented"


def _not_implemented(name):
    """An MCP tool *result* (isError=true), not a JSON-RPC error.

    The tool is registered (discoverable via tools/list), but its handler is a
    placeholder until a later ticket implements it. Returning a result rather
    than a transport error keeps the distinction: unknown tool name is a
    JSON-RPC error, known-but-unimplemented tool is this result.
    """
    return {
        "content": [
            {
                "type": "text",
                "text": (
                    f"{NOT_IMPLEMENTED_CODE}: MCP tool '{name}' is registered but its "
                    "handler lands in a later ticket (see "
                    "docs/plans/dp-driven/zdict-runtime/tickets.md)."
                ),
            }
        ],
        "isError": True,
    }


def _stub(name):
    return lambda arguments: _not_implemented(name)


def _json_result(payload, is_error=False):
    """An MCP tool *result* carrying a JSON payload in a single text block."""
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
        "isError": is_error,
    }


def _lazy_sync():
    """Import ``sync`` on demand.

    Deferred: ``sync`` imports ``tools`` (run_git / base helpers), so a
    top-level ``tools -> sync`` import would be circular. Resolved at call
    time, after ``tools`` is fully loaded. Dual-mode like the other modules.
    """
    try:
        from . import sync  # package mode (python3 -m zdict-mcp.server)
    except ImportError:
        import sync  # type: ignore  # direct-script mode (package dir on sys.path)
    return sync


def _lazy_propose():
    """Import ``propose`` on demand (same circularity reason as ``_lazy_sync``)."""
    try:
        from . import propose  # package mode
    except ImportError:
        import propose  # type: ignore  # direct-script mode
    return propose


def _lazy_read():
    """Import ``read`` on demand (same circularity reason as ``_lazy_sync``)."""
    try:
        from . import read  # package mode
    except ImportError:
        import read  # type: ignore  # direct-script mode
    return read


def _lazy_pr():
    """Import ``pr`` on demand (same circularity reason as ``_lazy_sync``)."""
    try:
        from . import pr  # type: ignore  # package mode
    except ImportError:
        import pr  # type: ignore  # direct-script mode
    return pr


def _lazy_rebase():
    """Import ``rebase`` on demand (same circularity reason as ``_lazy_sync``)."""
    try:
        from . import rebase  # type: ignore  # package mode
    except ImportError:
        import rebase  # type: ignore  # direct-script mode
    return rebase


def _handle_sync_base(arguments):
    """sync_base tool (tk8): fetch + fast-forward LocalDictBase under one flock.

    Actor binding is enforced upstream (server write gate), so a valid actor is
    already established when this runs. Returns a JSON report on success; on a
    domain failure (fetch / unresolved upstream / non-fast-forward) returns a
    structured ``isError`` report — never raises into the transport.
    """
    sync = _lazy_sync()
    try:
        report = sync.do_sync_base()
    except sync.SyncBaseError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result({"ok": True, **report}, is_error=False)


def _handle_propose_add(arguments):
    """propose_add tool (tk10): append an ``add`` proposal commit on the actor branch.

    Re-resolves the actor binding from ``ZDICT_ACTOR`` (no session state) and
    writes a new sense dir with the three trailers. The structural gate is *not*
    run here (tk13). Domain errors return a structured ``isError`` report.
    """
    propose = _lazy_propose()
    try:
        res = propose.do_propose(
            "add", sense=arguments.get("sense"), facets=arguments.get("facets")
        )
    except propose.ProposeError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_propose_revise(arguments):
    """propose_revise tool (tk10): append a ``revise`` commit (full-file replacement)."""
    propose = _lazy_propose()
    try:
        res = propose.do_propose(
            "revise", unit=arguments.get("unit"), changes=arguments.get("changes")
        )
    except propose.ProposeError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_propose_deprecate(arguments):
    """propose_deprecate tool (tk11): dual-track soft deprecation commit.

    Writes sense.json's ``deprecated`` machine signal + **Avoid:** guidance into
    every facet (tk5 structure), through the same hard append gate (tk13): the
    inherited ``reviewed_by`` is left exactly as-is, so deprecating a SIGNED sense
    is legal while any sign-off change is rejected before anything lands.
    """
    propose = _lazy_propose()
    try:
        res = propose.do_propose(
            "deprecate",
            unit=arguments.get("unit"),
            avoid=arguments.get("avoid"),
            usage=arguments.get("usage"),
            reason=arguments.get("reason"),
            replacement=arguments.get("replacement"),
        )
    except propose.ProposeError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_propose_retract(arguments):
    """propose_retract tool (tk12): tombstone delete commit on the actor branch.

    Deletes the unit's files on the branch (``facet?`` narrows to one language); the
    real removal lands only at maintainer merge (ADR 0003). It flows through the same
    hard append gate — tk6's ``extra_registered`` tolerates a surviving ``see_also``
    into the retracted unit, so the tombstone is appendable while base still has it.
    """
    propose = _lazy_propose()
    try:
        res = propose.do_propose(
            "retract",
            unit=arguments.get("unit"),
            facet=arguments.get("facet"),
            reason=arguments.get("reason"),
        )
    except propose.ProposeError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_lookup(arguments):
    """lookup tool (tk14): base content + pending proposals + flags for a word.

    A *read* tool — no actor binding required (Q1 read-first-class). It reads the
    ``LocalDictBase`` snapshot (never the working tree) and, per matching unit, the
    pending proposals on actor branches plus divergent/stale flags. A pending
    proposal is never reported as ``aligned``. Missing base -> structured
    ``isError`` (``no_base``); it does not fall back to the checkout.
    """
    read = _lazy_read()
    try:
        res = read.do_lookup(
            arguments.get("word"),
            domain=arguments.get("domain"),
            facet=arguments.get("facet"),
        )
    except read.LookupError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_list_domain(arguments):
    """list_domain tool (tk15, US #4): all senses in a domain with base state.

    A read tool — no actor binding required. Reads the ``LocalDictBase`` snapshot.
    Missing base -> structured ``no_base``.
    """
    read = _lazy_read()
    try:
        res = read.do_list_domain(arguments.get("domain"))
    except read.LookupError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_scan(arguments):
    """scan tool (tk15, US #5): a word across all domains (homograph disambiguation)."""
    read = _lazy_read()
    try:
        res = read.do_scan(arguments.get("word"))
    except read.LookupError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_search_by_state(arguments):
    """search_by_state tool (tk16, US #6): units in a local-disagreement state.

    state ∈ {pending, divergent, stale}, all branch-derived and recomputed from git
    (nothing stored). A read tool — no actor binding required; missing base -> no_base.
    """
    read = _lazy_read()
    try:
        res = read.do_search_by_state(arguments.get("state"))
    except read.LookupError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_review_diff(arguments):
    """review_diff tool (tk17, US #17-18): per-unit union of local proposals + flags.

    Read tool (Agent-callable, Q15) — no actor binding required; ``actor`` is an
    optional *filter* on the proposals, not a binding. Missing base -> no_base.
    """
    read = _lazy_read()
    try:
        res = read.do_review_diff(actor=arguments.get("actor"))
    except read.LookupError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_open_pr(arguments):
    """open_pr tool (tk18): push the caller's branch + render the |unit|base|diff| body.

    A *write* tool — the server write gate requires an actor binding before this
    runs. Pushes only the caller's own branch (an ``actor`` argument naming someone
    else is refused). ``gh pr create`` is best-effort: unavailable/failing gh
    degrades to ``pr_created: false`` with the rendered body, never a silent error.
    """
    pr = _lazy_pr()
    try:
        res = pr.do_open_pr(actor_param=arguments.get("actor"))
    except pr.ProError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


def _handle_rebase_branch(arguments):
    """rebase_branch tool (tk19): replay the caller's branch onto base + re-gate.

    A *write* tool — the server write gate requires an actor binding. It acts only
    on the caller's own branch (resolved from ``ZDICT_ACTOR``), never base or another
    actor, and is explicit only (never implicit). On a conflict or a gate rejection
    the branch is restored to its pre-rebase tip. Missing base -> no_base; an actor
    with no branch yet -> no_branch.
    """
    rebase = _lazy_rebase()
    try:
        res = rebase.do_rebase_branch()
    except rebase.RebaseError as exc:
        return _json_result({"ok": False, "code": exc.code, "error": str(exc)}, is_error=True)
    return _json_result(res, is_error=False)


# Tools whose handler is real (vs the not_implemented stub). Grows per ticket.
# After tk19 every declared tool is implemented — the scaffold's stub path stays
# only as the contract (a registered, unimplemented tool -> not_implemented result).
IMPLEMENTED_HANDLERS = {
    "lookup": _handle_lookup,
    "list_domain": _handle_list_domain,
    "scan": _handle_scan,
    "search_by_state": _handle_search_by_state,
    "review_diff": _handle_review_diff,
    "sync_base": _handle_sync_base,
    "propose_add": _handle_propose_add,
    "propose_revise": _handle_propose_revise,
    "propose_deprecate": _handle_propose_deprecate,
    "propose_retract": _handle_propose_retract,
    "rebase_branch": _handle_rebase_branch,
    "open_pr": _handle_open_pr,
}


# --- tool surface (§6). name / description / inputSchema. -------------------

_OBJECT = "object"


def _schema(properties, required=()):
    doc = {"type": _OBJECT, "properties": dict(properties)}
    if required:
        doc["required"] = list(required)
    doc["additionalProperties"] = False
    return doc


# Read tools (Q8 / Q15).
LOOKUP_SCHEMA = _schema(
    {"word": {"type": "string"}, "domain": {"type": "string"}, "facet": {"type": "string"}},
    required=["word"],
)
LIST_DOMAIN_SCHEMA = _schema({"domain": {"type": "string"}}, required=["domain"])
SCAN_SCHEMA = _schema({"word": {"type": "string"}}, required=["word"])
SEARCH_BY_STATE_SCHEMA = _schema(
    {"state": {"type": "string", "enum": ["pending", "divergent", "stale"]}},
    required=["state"],
)
REVIEW_DIFF_SCHEMA = _schema({"actor": {"type": "string"}})

# Write tools — proposal intents (Q9 / Q14 / Q19).
PROPOSE_ADD_SCHEMA = _schema(
    {"sense": {"type": _OBJECT}, "facets": {"type": _OBJECT}},
    required=["sense", "facets"],
)
PROPOSE_REVISE_SCHEMA = _schema(
    {"unit": {"type": "string"}, "changes": {"type": _OBJECT}},
    required=["unit", "changes"],
)
PROPOSE_DEPRECATE_SCHEMA = _schema(
    {
        "unit": {"type": "string"},
        "avoid": {"type": "string"},
        "usage": {"type": "string"},
        "reason": {"type": "string"},
        "replacement": {"type": "string"},
    },
    required=["unit"],
)
PROPOSE_RETRACT_SCHEMA = _schema(
    {"unit": {"type": "string"}, "facet": {"type": "string"}, "reason": {"type": "string"}},
    required=["unit"],
)

# Refs / branch tools (Q17 / Q21).
SYNC_BASE_SCHEMA = _schema({})
REBASE_BRANCH_SCHEMA = _schema({})

# External write (Q11 — open a PR, never merge).
OPEN_PR_SCHEMA = _schema({"actor": {"type": "string"}})

TOOL_SPECS = [
    # (name, category, description, inputSchema)  — category mirrors §6 读/写,
    # the single source for the server's write-path actor gate (design-overview §6).
    ("lookup", "read", "Read a sense (word × domain): base content + pending proposals (actor/intent/⚠flags).", LOOKUP_SCHEMA),
    ("list_domain", "read", "List all senses in a domain with derived state.", LIST_DOMAIN_SCHEMA),
    ("scan", "read", "Scan a word across all domains (homograph disambiguation).", SCAN_SCHEMA),
    ("search_by_state", "read", "Filter units by state ∈ {pending, divergent, stale}.", SEARCH_BY_STATE_SCHEMA),
    ("review_diff", "read", "Union of local actor branches vs base, per unit, with ⚠divergent/stale.", REVIEW_DIFF_SCHEMA),
    ("propose_add", "write", "Propose a new sense; hard structural gate at append.", PROPOSE_ADD_SCHEMA),
    ("propose_revise", "write", "Propose editing a facet's content; gated commit on the actor branch.", PROPOSE_REVISE_SCHEMA),
    ("propose_deprecate", "write", "Propose marking a term obsolete via avoid/usage (no delete).", PROPOSE_DEPRECATE_SCHEMA),
    ("propose_retract", "write", "Propose a tombstone (branch deletes files; real removal at merge).", PROPOSE_RETRACT_SCHEMA),
    ("sync_base", "write", "Advance LocalDictBase via explicit fetch (flock), recompute divergent/stale.", SYNC_BASE_SCHEMA),
    ("rebase_branch", "write", "Rebase only the caller's branch onto the new base + re-run gate. Never implicit.", REBASE_BRANCH_SCHEMA),
    ("open_pr", "write", "Push the actor branch + render |unit|base|diff| PR table. Opens, never merges.", OPEN_PR_SCHEMA),
]

# name -> (description, inputSchema, handler)
TOOLS = {
    name: (desc, schema, IMPLEMENTED_HANDLERS.get(name) or _stub(name))
    for name, _cat, desc, schema in TOOL_SPECS
}

# Stable identifier list (tests assert against this, not a hand-count).
TOOL_NAMES = [name for name, _c, _d, _s in TOOL_SPECS]


def read_tool_names():
    """Read-only tools (never gated on an actor binding; Q1 read-first-class)."""
    return [name for name, cat, _d, _s in TOOL_SPECS if cat == "read"]


def write_tool_names():
    """Write-path tools (require a valid ZDICT_ACTOR binding; server gates these)."""
    return [name for name, cat, _d, _s in TOOL_SPECS if cat == "write"]


def list_tools():
    """Return the ``tools/list`` payload array."""
    return [
        {"name": name, "description": desc, "inputSchema": schema}
        for name, _cat, desc, schema in TOOL_SPECS
    ]


def is_registered(name):
    return name in TOOLS


def dispatch(name, arguments):
    """Route a tools/call to its handler.

    Raises ``KeyError`` for an unknown tool (the server maps that to a JSON-RPC
    invalid-params error); a known tool returns its handler's result (for tk0,
    always the not_implemented result).
    """
    if name not in TOOLS:
        raise KeyError(name)
    return TOOLS[name][2](arguments or {})
