"""Proposal ledger = commit + trailers (tk10): propose_add / propose_revise.

ADR 0003 / spec L111-122: a proposal **is** one commit on the actor's own branch,
append-only (never overwriting another actor's). Provenance travels as git
**trailers** (no side files):

    Zdict-Actor:       human:<id> | agent:<id>
    Zdict-Intent:      add | revise | deprecate | retract
    Zdict-Parent-Base: <base rev>

tk10 builds the commit mechanism for the two content intents — ``add`` creates a
sense directory, ``revise`` rewrites facet files (full-file replacement, the
Human-ratified granularity). It writes **only inside the actor's worktree** (tk2)
and commits **only onto the actor branch**; ``zdict/base`` and ``main`` are never
touched. Since **tk13** the hard structural gate runs at append, before the commit
lands (US #11/#12, Q13's first gate point): an input-level precheck rejects any
``sense.json`` *this proposal writes* that carries ``reviewed_by``, then the
full-tree checker (``check_gate``, default mode) validates the would-be branch
state — on failure the worktree is restored and the branch HEAD never moves.
Inherited signed senses in the branch tree stay legal (ratified combination
semantics: the proposal is judged on what *it* writes).

``parse_trailers`` lives here too so the read tools (tk14 ``lookup``, tk17
``review_diff``) reuse the exact provenance reader the writer produces — one
codec, no drift.
"""
from __future__ import annotations

import json
from pathlib import Path

try:  # package import
    from .tools import run_git, runtime_repo_root, check_gate
    from . import actor
    from . import base
    from . import worktree as wt
except ImportError:  # direct script run
    from tools import run_git, runtime_repo_root, check_gate  # type: ignore
    import actor  # type: ignore
    import base  # type: ignore
    import worktree as wt  # type: ignore

# The four proposal intents (ADR 0003 L39-40). tk10 implements add + revise;
# deprecate is tk11, retract is tk12.
INTENTS = ("add", "revise", "deprecate", "retract")

# The trailer keys, in canonical order. Reader and writer share this list.
TRAILER_KEYS = ("Zdict-Actor", "Zdict-Intent", "Zdict-Parent-Base")


class ProposeError(Exception):
    """A proposal could not be written. ``code`` surfaces in the tool result."""

    code = "propose_error"


class ActorNotBound(ProposeError):
    code = "actor_not_bound"


class NoBase(ProposeError):
    code = "no_base"


class BadInput(ProposeError):
    code = "bad_proposal_input"


class GitFailed(ProposeError):
    code = "git_failed"


class GateRejected(ProposeError):
    """The structural gate rejected the proposal at append (tk13).

    Nothing is committed: the branch HEAD does not move and the worktree is
    restored to its pre-proposal state. ``errors`` carried in the message are the
    gate's own (single-entry checker) verdict.
    """

    code = "gate_rejected"


# --- append gate (tk13 — hard, before the commit lands) ----------------------


def _gate_precheck(files):
    """Input-level gate, before anything touches the worktree.

    A ``sense.json`` **this proposal writes** must not carry a ``reviewed_by``
    (strict on what the proposal itself writes). Inherited signed senses already
    in the branch tree are NOT the proposal's doing and stay legal — that is the
    tk13 ratified combination semantics: full-tree structural check (default mode)
    + reviewed_by rejection scoped to what this proposal writes. Spec L131-133
    "carrying or setting" is exactly this: the proposal carries = the proposal
    writes it.
    """
    errs = []
    for rel, content in files.items():
        if not rel.endswith("/sense.json"):
            continue
        try:
            doc = json.loads(content)
        except json.JSONDecodeError:
            continue  # malformed JSON is the full-tree gate's verdict, not here
        rb = (doc.get("alignment") or {}).get("reviewed_by")
        if rb:
            errs.append(
                f"{rel}: proposal carries alignment.reviewed_by — reviewed_by is "
                "human-only; a proposal must never carry or set it (ADR 0002)"
            )
    if errs:
        raise GateRejected(
            "structural gate rejected the proposal at append: " + "; ".join(errs)
        )


def _discard(worktree_dir, stage_path):
    """Restore the worktree to its pre-proposal state; the branch HEAD never moves."""
    run_git(["reset", "-q", "--hard", "HEAD"], cwd=worktree_dir)
    run_git(["clean", "-qfd", "--", stage_path], cwd=worktree_dir)


# --- trailers ----------------------------------------------------------------


def format_trailers(actor_str, intent, parent_base):
    """The trailer footer block (spec L117-121), one ``Key: value`` per line."""
    return "\n".join(
        [
            f"Zdict-Actor: {actor_str}",
            f"Zdict-Intent: {intent}",
            f"Zdict-Parent-Base: {parent_base}",
        ]
    )


def parse_trailers(commit_body):
    """Read the three provenance trailers out of a commit message body.

    Scans every line for the known keys (order-independent, tolerant of a
    wrapped subject). A key that is absent is simply not in the result. This is
    the single codec the read tools reuse to reconstruct actor/intent/parent.
    """
    out = {}
    for line in (commit_body or "").splitlines():
        line = line.strip()
        for key in TRAILER_KEYS:
            if line.startswith(key + ":"):
                out[key] = line[len(key) + 1:].strip()
    return out


# --- id -> path --------------------------------------------------------------


def _unit_dir(sid):
    """Map a sense id ``<domain>/<slug>`` to its content-tree dir.

    The dictionary layout is exactly ``dictionary/<domain>/<slug>/`` (ADR 0001,
    the checker's walk). A deeper or shallower id does not match the layout and
    is rejected here; content-shape correctness stays the gate's (tk13) job.
    """
    parts = (sid or "").split("/")
    if len(parts) != 2 or not all(parts):
        raise BadInput(f"sense id {sid!r} must be '<domain>/<slug>'")
    return "dictionary/" + "/".join(parts)


def _dump_json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2) + "\n"


def _compose_add(sense, facets):
    if not isinstance(sense, dict) or not sense.get("id"):
        raise BadInput("propose_add needs a sense object with an 'id'")
    sid = sense["id"]
    d = _unit_dir(sid)
    if not isinstance(facets, dict) or not facets:
        raise BadInput("propose_add needs at least one facet (lang -> markdown text)")
    files = {f"{d}/sense.json": _dump_json(sense)}
    for lang, md in facets.items():
        if not isinstance(md, str) or not md:
            raise BadInput(f"facet {lang!r} must be a non-empty markdown string")
        files[f"{d}/{lang}.md"] = md
    return sid, d, files


def _compose_revise(unit, changes):
    if not unit:
        raise BadInput("propose_revise needs a 'unit' ('<domain>/<slug>')")
    d = _unit_dir(unit)
    if not isinstance(changes, dict) or not changes:
        raise BadInput("propose_revise needs a non-empty 'changes' object")
    files = {}
    for key, val in changes.items():
        if key == "sense":
            if not isinstance(val, dict):
                raise BadInput("changes['sense'] must be a sense.json object")
            files[f"{d}/sense.json"] = _dump_json(val)
        else:
            if not isinstance(val, str) or not val:
                raise BadInput(f"changes[{key!r}] must be a non-empty markdown string")
            files[f"{d}/{key}.md"] = val
    return unit, d, files


# --- commit ------------------------------------------------------------------


def _commit(worktree_dir, subject, trailers, stage_path):
    """Stage one unit path and commit with a trailer footer, in the worktree.

    Full-file replacement (ratified): ``git add -- <dir>`` stages whatever the
    caller wrote. Trailers go in the message footer so provenance survives into
    the PR without side files.
    """
    stage = run_git(["add", "-A", "--", stage_path], cwd=worktree_dir)
    if stage.returncode != 0:
        raise GitFailed(f"git add {stage_path!r} failed: {(stage.stderr or stage.stdout).strip()}")
    msg = f"{subject}\n\n{trailers}"
    proc = run_git(["commit", "-q", "-m", msg], cwd=worktree_dir)
    if proc.returncode != 0:
        raise GitFailed(f"git commit failed: {(proc.stderr or proc.stdout).strip()}")
    sha = run_git(["rev-parse", "HEAD"], cwd=worktree_dir).stdout.strip()
    return sha


# --- entry points ------------------------------------------------------------


def do_propose(intent, *, sense=None, facets=None, unit=None, changes=None, repo_root=None):
    """Append one proposal commit to the actor branch; return a report.

    Resolves the actor binding from ``ZDICT_ACTOR`` (static injection, no session
    state) and ``parent_base`` from the current ``LocalDictBase``. Creates the
    actor's worktree/branch off the base (tk2) if absent, writes the unit files
    there, and commits ``add`` / ``revise`` with the three trailers. Raises a
    ``ProposeError`` subclass on any precondition failure — never a partial
    commit, and never touching ``zdict/base`` or ``main``.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if intent not in INTENTS:
        raise BadInput(f"unknown intent {intent!r} (allowed: {INTENTS})")
    if intent not in ("add", "revise"):
        raise BadInput(
            f"intent {intent!r} is not implemented in tk10 "
            "(deprecate=tk11, retract=tk12)"
        )
    try:
        binding = actor.resolve_binding(repo_root=root)
    except actor.ActorError as exc:
        raise ActorNotBound(str(exc))
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    # Actor branch/worktree from the current base (idempotent; appends if present).
    wt.ensure_worktree(binding, base.BASE_REF_NAME, repo_root=root)
    wtp = Path(binding.worktree)

    if intent == "add":
        sid, stage_path, files = _compose_add(sense, facets)
    else:
        sid, stage_path, files = _compose_revise(unit, changes)

    # --- hard gate at append (tk13, US #11/#12): reject BEFORE anything lands ---
    _gate_precheck(files)  # what this proposal writes carries no reviewed_by

    written = []
    for rel, content in files.items():
        fp = wtp / rel
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        written.append(rel)

    # full-tree structural check on the would-be branch state (default mode: the
    # inherited base content is legal; only the proposal's changes can fail it)
    gate_errors, _gate_infos = check_gate(wtp)
    if gate_errors:
        _discard(wtp, stage_path)  # restore worktree; branch HEAD never moves
        raise GateRejected(
            "structural gate rejected the proposal at append: "
            + " | ".join(gate_errors)
        )

    trailers = format_trailers(binding.actor, intent, bref.sha)
    sha = _commit(wtp, f"zdict({intent}): {sid}", trailers, stage_path)

    return {
        "ok": True,
        "commit": sha,
        "branch": binding.branch,
        "intent": intent,
        "unit": sid,
        "parent_base": bref.sha,
        "files": sorted(written),
        "gate": {"ok": True, "errors": []},
    }
