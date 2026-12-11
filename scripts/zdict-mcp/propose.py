"""Proposal ledger = commit + trailers (tk10): propose_add / propose_revise.

Per ADR 0003 (proposal ledger = commit + trailers): a proposal **is** one commit on the actor's own branch,
append-only (never overwriting another actor's). Provenance travels as git
**trailers** (no side files):

    Zdict-Actor:       human:<id> | agent:<id>
    Zdict-Intent:      add | revise | deprecate | retract
    Zdict-Parent-Base: <base rev>

tk10 builds the commit mechanism for the content intents — ``add`` creates a
sense directory, ``revise`` rewrites facet files (full-file replacement, the
Human-ratified granularity); ``deprecate`` (tk11) and ``retract`` (tk12) reuse the
same one-commit-per-proposal mechanism. It writes **only inside the actor's worktree** (tk2)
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
import re
from datetime import date
from pathlib import Path

try:  # package import
    from .tools import run_git, runtime_repo_root, check_gate
    from . import actor
    from . import base
    from . import flags
    from . import worktree as wt
except ImportError:  # direct script run
    from tools import run_git, runtime_repo_root, check_gate  # type: ignore
    import actor  # type: ignore
    import base  # type: ignore
    import flags  # type: ignore
    import worktree as wt  # type: ignore

# The four proposal intents (ADR 0003). add/revise landed in tk10, deprecate
# in tk11 (dual-track, tk5 structure), retract in tk12 (tombstone delete, tk6 gate).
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


def _gate_precheck(files, worktree_dir=None):
    """Input-level gate, before anything touches the worktree.

    ``alignment.reviewed_by`` is a **read-only field for proposals** (tk13, refined
    by tk11): a proposal must neither carry it (an ``add`` with a sign-off) nor set,
    change, or clear it. Writing a ``sense.json`` whose ``reviewed_by`` **equals the
    branch's current value** is inheriting, not carrying/setting — ADR 0003
    bans "carrying or setting", and deprecating a signed sense (ADR 0003 "keeps the
    files") legitimately rewrites the manifest while preserving the human sign-off.
    Comparison is against the worktree's on-branch version (the proposal's real
    parent), so a fresh/absent manifest counts as ``None``.
    """
    errs = []
    for rel, content in files.items():
        if not rel.endswith("/sense.json"):
            continue
        if content is None:  # retract tombstone deletes the manifest — nothing to precheck
            continue
        try:
            doc = json.loads(content)
        except json.JSONDecodeError:
            continue  # malformed JSON is the full-tree gate's verdict, not here
        new_rb = (doc.get("alignment") or {}).get("reviewed_by")
        old_rb = None
        if worktree_dir is not None:
            old_p = Path(worktree_dir) / rel
            if old_p.is_file():
                try:
                    old_rb = (json.loads(old_p.read_text(encoding="utf-8")).get("alignment") or {}).get("reviewed_by")
                except json.JSONDecodeError:
                    pass  # the branch copy is broken anyway; full-tree gate judges it
        if new_rb != old_rb:
            errs.append(
                f"{rel}: proposal changes alignment.reviewed_by "
                f"({old_rb!r} -> {new_rb!r}) — the sign-off is human-only; "
                "a proposal must leave it exactly as it is (ADR 0002)"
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
    """The trailer footer block (ADR 0003), one ``Key: value`` per line."""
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


# --- deprecate = dual-track edit (tk5 structure, tk11 mechanism) --------------

_SECTION_RES = {}


def _set_section(text, name, body):
    """Replace the ``**Name:**`` body-section of a facet, or append one at the end.

    Same tolerant shape the checker's marker regexes recognize; a rewrite replaces
    the whole section, so repeated deprecations UPDATE the guidance instead of
    stacking duplicates.
    """
    pat = _SECTION_RES.get(name)
    if pat is None:
        pat = re.compile(
            rf"^[ \t]*\*?\*?{name}:?\*?\*?.*?(?:\n[ \t]*\n|\Z)",
            re.IGNORECASE | re.MULTILINE | re.DOTALL,
        )
        _SECTION_RES[name] = pat
    block = f"**{name}:** {body.strip()}\n"
    if pat.search(text):
        return pat.sub(lambda _m: block + "\n", text, count=1).rstrip("\n") + "\n"
    return text.rstrip("\n") + "\n\n" + block


def _compose_deprecate(wtp, unit, avoid, usage, reason, replacement):
    """Compose the dual-track deprecate edit over the branch's CURRENT files.

    sense.json gains ``deprecated`` (machine signal; ``since`` = proposal date);
    every facet gains/updates its ``**Avoid:**`` section (human guidance — required,
    because the checker forbids a deprecated sense without it in any facet);
    ``usage`` is optional guidance text. Front matter and everything else stay
    byte-identical — and the inherited ``reviewed_by`` is deliberately untouched.
    """
    if not unit:
        raise BadInput("propose_deprecate needs a 'unit' ('<domain>/<slug>')")
    if not isinstance(avoid, str) or not avoid.strip():
        raise BadInput("propose_deprecate needs an 'avoid' guidance text")
    if not isinstance(reason, str) or not reason.strip():
        raise BadInput("propose_deprecate needs a 'reason' (the schema requires it non-empty)")
    d = _unit_dir(unit)
    sense_p = Path(wtp) / d / "sense.json"
    if not sense_p.is_file():
        raise BadInput(
            f"unit {unit!r} does not exist on the branch — deprecate targets existing senses"
        )
    try:
        doc = json.loads(sense_p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise BadInput(f"{d}/sense.json is not valid JSON ({e})")
    doc["deprecated"] = {
        "since": date.today().isoformat(),
        "replacement": (
            replacement.strip()
            if isinstance(replacement, str) and replacement.strip()
            else None
        ),
        "reason": reason.strip(),
    }
    files = {f"{d}/sense.json": _dump_json(doc)}
    mds = sorted(Path(wtp, d).glob("*.md"))
    if not mds:
        raise BadInput(f"unit {unit!r} has no facet files to attach Avoid guidance to")
    for md in mds:
        text = md.read_text(encoding="utf-8")
        new = _set_section(text, "Avoid", avoid)
        if isinstance(usage, str) and usage.strip():
            new = _set_section(new, "Usage", usage)
        if new != text:
            files[f"{d}/{md.name}"] = new
    return unit, d, files


# --- retract = tombstone delete (tk6 gate, tk12 mechanism) --------------------


def _compose_retract(wtp, unit, facet, reason):
    """Compose a retract (tombstone) proposal over the branch's CURRENT files.

    A retract is a *branch-local delete* — the real removal lands only when the
    maintainer merges (ADR 0003, tk6). Two shapes:

    * whole unit (no ``facet``): delete ``sense.json`` and every facet ``.md`` —
      the unit dir disappears from the branch tree; any surviving ``see_also`` into
      it is tolerated by the append gate's ``extra_registered`` (tk6).
    * a single ``facet``: delete that one ``<facet>.md`` and rewrite ``sense.json``
      to drop the language from ``langs`` / ``equivalents`` (keeps the tree valid:
      ``langs`` == facet files). Removing the last facet must instead be a whole-
      unit retract (omit ``facet``) — a 0-facet sense is not a legal sense.

    ``reason`` is required (a deletion must say why) but lives in the commit body,
    not in the manifest — a whole-unit tombstone has no file left to carry it.
    Inherited ``reviewed_by`` is never touched. A deletion is encoded as ``None``
    content in the returned map; the caller unlinks those paths.
    """
    if not unit:
        raise BadInput("propose_retract needs a 'unit' ('<domain>/<slug>')")
    if not isinstance(reason, str) or not reason.strip():
        raise BadInput("propose_retract needs a 'reason' (a deletion must justify itself)")
    d = _unit_dir(unit)
    unit_dir = Path(wtp) / d
    sense_p = unit_dir / "sense.json"
    if not unit_dir.is_dir() or not sense_p.is_file():
        raise BadInput(
            f"unit {unit!r} does not exist on the branch — retract targets existing senses"
        )

    if facet is None or facet == "":
        mds = sorted(unit_dir.glob("*.md"))
        if not mds:
            raise BadInput(f"unit {unit!r} has no facet files to retract")
        files = {f"{d}/sense.json": None}
        for md in mds:
            files[f"{d}/{md.name}"] = None
        return unit, d, files

    facet_md = unit_dir / f"{facet}.md"
    if not facet_md.is_file():
        raise BadInput(f"facet {facet!r} is not a file on the branch for unit {unit!r}")
    try:
        doc = json.loads(sense_p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise BadInput(f"{d}/sense.json is not valid JSON ({e})")
    langs = doc.get("langs") or []
    if facet not in langs:
        raise BadInput(
            f"facet {facet!r} is not declared in sense.langs {langs} of unit {unit!r}"
        )
    if len(langs) <= 1:
        raise BadInput(
            f"unit {unit!r} has only facet {facet!r} — retract the whole unit (omit 'facet') "
            "rather than leaving a 0-facet sense"
        )
    doc["langs"] = [lg for lg in langs if lg != facet]
    eq = doc.get("equivalents") or {}
    eq.pop(facet, None)
    doc["equivalents"] = eq
    files = {f"{d}/sense.json": _dump_json(doc), f"{d}/{facet}.md": None}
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


def do_propose(intent, *, sense=None, facets=None, unit=None, changes=None,
               avoid=None, usage=None, reason=None, replacement=None, facet=None,
               repo_root=None):
    """Append one proposal commit to the actor branch; return a report.

    Resolves the actor binding from ``ZDICT_ACTOR`` (static injection, no session
    state) and ``parent_base`` from the current ``LocalDictBase``. Creates the
    actor's worktree/branch off the base (tk2) if absent, applies the unit's files
    there, and commits the intent with the three trailers. ``retract`` (tk12) is a
    branch-local tombstone delete (``facet?`` narrows it to one language); the real
    removal lands only at maintainer merge (ADR 0003, gate seam tk6). Raises a
    ``ProposeError`` subclass on any precondition failure — never a partial commit,
    and never touching ``zdict/base`` or ``main``.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if intent not in INTENTS:
        raise BadInput(f"unknown intent {intent!r} (allowed: {INTENTS})")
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
    elif intent == "revise":
        sid, stage_path, files = _compose_revise(unit, changes)
    elif intent == "deprecate":
        sid, stage_path, files = _compose_deprecate(
            wtp, unit, avoid, usage, reason, replacement
        )
    else:  # retract
        sid, stage_path, files = _compose_retract(wtp, unit, facet, reason)

    # --- hard gate at append (tk13, US #11/#12): reject BEFORE anything lands ---
    _gate_precheck(files, wtp)  # reviewed_by is read-only for proposals (inherit OK)

    written = []
    for rel, content in files.items():
        fp = wtp / rel
        if content is None:  # retract: a branch-local delete (real removal at merge)
            if fp.is_file():
                fp.unlink()
            written.append(f"-{rel}")
            # A whole-unit tombstone must leave no empty directory behind: the checker
            # reads a dir without a sense.json as "missing sense.json", not as "absent".
            try:
                fp.parent.rmdir()  # no-op while sibling facets remain (OSError)
            except OSError:
                pass
            continue
        fp.parent.mkdir(parents=True, exist_ok=True)
        fp.write_text(content, encoding="utf-8")
        written.append(rel)

    # full-tree structural check on the would-be branch state (default mode: the
    # inherited base content is legal; only the proposal's changes can fail it).
    # ``extra_registered`` (tk6): a unit this branch has retracted (a tombstone whose
    # real removal lands at merge) still counts as a valid ``see_also`` target, so a
    # surviving facet referencing it is not a hard error before the maintainer merges.
    gate_errors, _gate_infos = check_gate(
        wtp, extra_registered=flags.tombstoned_ids(root, bref.sha, wtp)
    )
    if gate_errors:
        _discard(wtp, stage_path)  # restore worktree; branch HEAD never moves
        raise GateRejected(
            "structural gate rejected the proposal at append: "
            + " | ".join(gate_errors)
        )

    trailers = format_trailers(binding.actor, intent, bref.sha)
    subject = f"zdict({intent}): {sid}"
    if intent == "retract" and reason and reason.strip():
        subject += f"\n\nReason: {reason.strip()}"  # body above the trailer footer
    sha = _commit(wtp, subject, trailers, stage_path)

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
