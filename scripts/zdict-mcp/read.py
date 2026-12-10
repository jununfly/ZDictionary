"""Read surface (tk14): ``lookup`` = base content + pending proposals + flags.

spec L28-29 / L136-141, US #2/#3/#6:

  A lookup returns the **base** content for a sense (word × domain) **plus** any
  *pending* proposals on that unit, each tagged with actor, intent, and the
  divergent/stale flags. A pending proposal is **never** presented as ``aligned``.

Every read goes to **git**, never the working tree: ``LocalDictBase`` is a local
branch, so the checked-out files may sit on another ref — the base snapshot is
only correct via ``git show <base_sha>:<path>``. This module is *stateless reads*
(spec L172-174 "derived state is never persisted"): it writes nothing and moves
no ref.

Reuses the seams other tickets own, so there is exactly one codec each for
provenance (``propose.parse_trailers``), branch enumeration and divergence
(``flags``), and the base ref (``base.resolve_base``) — no second truth.

Scope note: this locates a sense by matching ``word`` against the base tree's
``equivalents`` (the Human-ratified key). A brand-new word that exists only as a
pending ``add`` (not yet in the base) is surfaced by ``list_domain`` / ``scan`` /
``search_by_state`` (tk15/tk16), not by ``lookup`` — lookup answers "what does
consensus say about this term, and who is proposing a change to it".
"""
from __future__ import annotations

import json
from pathlib import Path

try:  # package import
    from .tools import run_git, runtime_repo_root
    from . import base
    from . import flags
    from . import propose
except ImportError:  # direct script run
    from tools import run_git, runtime_repo_root  # type: ignore
    import base  # type: ignore
    import flags  # type: ignore
    import propose  # type: ignore


class LookupError(Exception):
    """A lookup could not run. ``code`` surfaces in the tool result."""

    code = "lookup_error"


class NoBase(LookupError):
    code = "no_base"


def _dir(unit):
    """Content-tree path of a sense unit: ``ai-coding/token`` -> ``dictionary/ai-coding/token``.

    A sense **id** is ``<domain>/<slug>`` (ADR 0001, the ``id`` field), but git
    paths and ``flags``' unit keys carry the ``dictionary/`` prefix. This bridges
    the two so callers pass/report the clean id while git sees the real path.
    """
    return unit if unit.startswith("dictionary/") else "dictionary/" + unit


# --- git read helpers (all pure: git show / ls-tree, nothing stored) ---------


def _show(root, rev, path):
    """Text of ``path`` at ``rev``, or ``None`` if it does not exist there."""
    proc = run_git(["show", f"{rev}:{path}"], cwd=root)
    return proc.stdout if proc.returncode == 0 else None


def _ls_tree(root, rev, prefix):
    """Blob paths under ``prefix`` at ``rev`` (recursive)."""
    proc = run_git(["ls-tree", "-r", "--name-only", rev, "--", prefix], cwd=root)
    if proc.returncode != 0:
        return []
    return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]


def _sense_paths(root, base_sha, domain=None):
    """All ``dictionary/<domain>/<slug>/sense.json`` paths in the base snapshot."""
    prefix = f"dictionary/{domain}/" if domain else "dictionary/"
    return [p for p in _ls_tree(root, base_sha, prefix) if p.endswith("/sense.json")]


# --- unit resolution (word -> sense id, by equivalents) ----------------------


def _matches(sense_doc, word, facet):
    """True when ``word`` is an accepted term of this sense.

    Matching is case-insensitive against ``equivalents`` (the canonical zh/en
    terms); ``facet`` narrows to that one language. A malformed / missing
    equivalents simply does not match (this is a read path — never raise here).
    """
    eq = (sense_doc or {}).get("equivalents") or {}
    needle = (word or "").casefold()
    if not needle:
        return False
    if facet:
        return str(eq.get(facet, "")).casefold() == needle
    return any(str(v).casefold() == needle for v in eq.values())


def resolve_unit(root, base_sha, word, domain=None, facet=None):
    """Sense ids ``<domain>/<slug>`` in the base whose accepted term == ``word``."""
    hits = []
    for sp in _sense_paths(root, base_sha, domain):
        doc = _json_or_none(_show(root, base_sha, sp))
        if doc is None:
            continue
        sid = doc.get("id") or sp[: -len("/sense.json")].split("/", 1)[-1]
        if _matches(doc, word, facet):
            hits.append(sid)
    return sorted(hits)


def _json_or_none(text):
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


# --- base content ------------------------------------------------------------


def read_base_unit(root, base_sha, unit):
    """``{"sense": {...}|None, "facets": {lang: text}, "state": "aligned|pending|single-lang"}``.

    ``state`` is derived from the base only (mirrors the checker's rule): a
    human-filled ``alignment.reviewed_by`` with >=2 facets -> ``aligned``; a single
    facet -> ``single-lang``; otherwise ``pending``. The gate/lookup never *sets*
    ``reviewed_by`` (ADR 0002) — it only *reads* it.
    """
    d = _dir(unit)
    sense = _json_or_none(_show(root, base_sha, f"{d}/sense.json"))
    langs = sorted(
        Path(p).stem
        for p in _ls_tree(root, base_sha, d)
        if p.endswith(".md")
    )
    facets = {lang: _show(root, base_sha, f"{d}/{lang}.md") for lang in langs}
    reviewed = bool((sense or {}).get("alignment", {}).get("reviewed_by"))
    if sense is None:
        state = "absent"
    elif len(langs) <= 1:
        state = "single-lang"
    elif reviewed:
        state = "aligned"
    else:
        state = "pending"
    return {"sense": sense, "facets": facets, "state": state}


# --- pending proposals (the LocalDictDiff read side) -------------------------


def pending_for_unit(root, base_sha, unit):
    """One entry per actor branch that proposes on ``unit``.

    Each entry carries the branch's **latest** proposal commit for this unit
    (``commit`` / ``actor`` / ``intent`` / ``parent_base``) plus ``count`` of how
    many proposal commits touch it — append-only history stays in git, the lookup
    headline is the newest. A branch with no commit on this unit is not listed.
    """
    out = []
    unit_path = _dir(unit)
    for branch in flags.list_actor_branches(root):
        proc = run_git(
            ["log", "--format=%H", f"{base_sha}..{branch}", "--", unit_path], cwd=root
        )
        commits = [c.strip() for c in proc.stdout.splitlines() if c.strip()]
        if not commits:
            continue
        newest = commits[0]
        body = run_git(
            ["show", "--no-patch", "--format=%B", newest], cwd=root
        ).stdout
        tr = propose.parse_trailers(body)
        out.append(
            {
                "branch": branch,
                "commit": newest,
                "actor": tr.get("Zdict-Actor"),
                "intent": tr.get("Zdict-Intent"),
                "parent_base": tr.get("Zdict-Parent-Base"),
                "count": len(commits),
            }
        )
    return out


# --- flags for a single unit -------------------------------------------------


def _unit_flags(root, base_sha, unit):
    unit_path = _dir(unit)  # flags keys units by their dictionary/ path
    divergent = next(
        (d for d in flags.compute_divergent(root, base_sha) if d["unit"] == unit_path),
        None,
    )
    stale_branches = sorted(
        {
            s["branch"]
            for s in flags.compute_stale(root, base_sha)
            if unit_path in s["units"]
        }
    )
    return {
        "divergent": divergent is not None,
        "divergent_branches": divergent["branches"] if divergent else [],
        "stale": bool(stale_branches),
        "stale_branches": stale_branches,
    }


# --- entry point -------------------------------------------------------------


def do_lookup(word, domain=None, facet=None, repo_root=None):
    """Return ``{ok, word, domain, facet, matches:[{unit, base, pending, flags}]}``.

    Reads ``LocalDictBase`` (raises ``NoBase`` if it was never synced), locates
    the senses whose accepted term is ``word`` (case-insensitive; ``domain`` and
    ``facet`` narrow), and for each attaches base content, pending proposals, and
    divergence/staleness. Never mutates git state.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if not word:
        raise LookupError("lookup needs a 'word'")
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    units = resolve_unit(root, bref.sha, word, domain, facet)
    matches = []
    for unit in units:
        matches.append(
            {
                "unit": unit,
                "base": read_base_unit(root, bref.sha, unit),
                "pending": pending_for_unit(root, bref.sha, unit),
                "flags": _unit_flags(root, bref.sha, unit),
            }
        )
    return {
        "ok": True,
        "word": word,
        "domain": domain,
        "facet": facet,
        "base_sha": bref.sha,
        "matches": matches,
    }


# --- shared enumeration (reused by scan / list_domain / search_by_state) ------


def iter_base_senses(root, base_sha, domain=None):
    """Yield ``(sense_id, sense_doc)`` for every sense in the base snapshot.

    ``sense_id`` is ``<domain>/<slug>`` (the ``id`` field, with a path fallback).
    This is the one base-sense walker; ``resolve_unit`` matches a word against it,
    ``list_domain`` lists a whole domain, ``search_by_state`` (tk16) filters by
    derived state — all share this so none forks a second enumeration.
    """
    for sp in _sense_paths(root, base_sha, domain):
        doc = _json_or_none(_show(root, base_sha, sp))
        if doc is None:
            continue
        sid = doc.get("id") or sp[: -len("/sense.json")].split("/", 1)[-1]
        yield sid, doc


def _derive_state(sense_doc):
    """Alignment state from a sense manifest — the same rule as the checker:
    ``reviewed_by`` (human sign-off) + >=2 facets -> ``aligned``; <=1 facet ->
    ``single-lang``; otherwise ``pending``. Reads only, never sets ``reviewed_by``.

    Uses ``sense.langs`` (the checker guarantees it equals the facet files on disk),
    so listing a whole domain costs one read per sense rather than a per-dir tree
    walk. A missing/invalid manifest is ``absent``.
    """
    if not sense_doc:
        return "absent"
    langs = sense_doc.get("langs") or []
    reviewed = bool((sense_doc.get("alignment") or {}).get("reviewed_by"))
    if len(langs) <= 1:
        return "single-lang"
    return "aligned" if reviewed else "pending"


def _base_domains(root, base_sha):
    """The controlled domain slugs present in the base snapshot's ``domains.json``."""
    doc = _json_or_none(_show(root, base_sha, "domains.json"))
    return {d.get("slug") for d in ((doc or {}).get("domains") or []) if d.get("slug")}


# --- list_domain (US #4) ------------------------------------------------------


def do_list_domain(domain, repo_root=None):
    """All senses in ``domain`` with their base state (no pending/flags — that is
    tk16/tk17). A domain with no senses returns an empty list; whether the slug is
    a *known* domain is reported as ``domain_known`` (checked against domains.json)
    so a typo is distinguishable from a genuinely empty domain.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if not domain:
        raise LookupError("list_domain needs a 'domain'")
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    senses = []
    for sid, doc in iter_base_senses(root, bref.sha, domain):
        senses.append(
            {"unit": sid, "equivalents": doc.get("equivalents") or {}, "state": _derive_state(doc)}
        )
    senses.sort(key=lambda s: s["unit"])
    return {
        "ok": True,
        "domain": domain,
        "base_sha": bref.sha,
        "domain_known": domain in _base_domains(root, bref.sha),
        "count": len(senses),
        "senses": senses,
    }


# --- scan (US #5, cross-domain word → homograph disambiguation) --------------


def do_scan(word, repo_root=None):
    """Every sense whose accepted term is ``word``, across **all** domains
    (case-insensitive, matching the same ``equivalents`` key as ``lookup``).
    No hit returns an empty ``matches`` list — scan never errors on "not found".
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if not word:
        raise LookupError("scan needs a 'word'")
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    matches = []
    for sid, doc in iter_base_senses(root, bref.sha):
        if _matches(doc, word, None):
            matches.append(
                {
                    "unit": sid,
                    "domain": sid.split("/", 1)[0],
                    "equivalents": doc.get("equivalents") or {},
                    "state": _derive_state(doc),
                }
            )
    matches.sort(key=lambda s: s["unit"])
    return {
        "ok": True,
        "word": word,
        "base_sha": bref.sha,
        "count": len(matches),
        "domains": sorted({m["domain"] for m in matches}),
        "matches": matches,
    }


# --- search_by_state (tk16, US #6: find local disagreements) -----------------

STATES = ("pending", "divergent", "stale")


def _clean_unit(unit):
    """``flags`` keys units by their ``dictionary/`` path; surface the clean sense id."""
    return unit[len("dictionary/"):] if unit.startswith("dictionary/") else unit


def do_search_by_state(state, repo_root=None):
    """Units in a local-disagreement ``state``, each as ``{unit, branches}``.

    All three states are **branch-derived, recomputed fresh from git** (never
    stored, spec L172-174) and share one output shape:

      - ``pending``   : units an actor branch changed over the base (its own proposals) — ``flags.pending_units``
      - ``divergent`` : units touched differently on >=2 branches — ``flags.compute_divergent``
      - ``stale``     : units whose branch lags a moved-upstream unit — ``flags.compute_stale`` (inverted unit->branches)

    A unit can be in more than one state (e.g. both pending and stale); each call
    filters to the one requested ``state``. Empty match -> empty ``results`` (never
    an error). Missing base -> ``no_base``.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    if state not in STATES:
        raise LookupError(f"state must be one of {STATES}, got {state!r}")
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    if state == "pending":
        raw = flags.pending_units(root, bref.sha)
        results = [{"unit": _clean_unit(r["unit"]), "branches": r["branches"]} for r in raw]
    elif state == "divergent":
        results = [
            {"unit": _clean_unit(d["unit"]), "branches": d["branches"]}
            for d in flags.compute_divergent(root, bref.sha)
        ]
    else:  # stale: invert [{branch, units}] -> [{unit, branches}]
        agg = {}
        for s in flags.compute_stale(root, bref.sha):
            for unit in s["units"]:
                agg.setdefault(unit, set()).add(s["branch"])
        results = [
            {"unit": _clean_unit(u), "branches": sorted(bs)} for u, bs in sorted(agg.items())
        ]
    return {
        "ok": True,
        "state": state,
        "base_sha": bref.sha,
        "count": len(results),
        "results": results,
    }


# --- review_diff (tk17, US #17/#18: the folded-disagreement view) ------------


def _merge_base(root, branch, base_sha):
    proc = run_git(["merge-base", branch, base_sha], cwd=root)
    return proc.stdout.strip() or None


def _changed_files(root, mb, branch, unit_path):
    """Files ``branch`` changed on ``unit_path`` since its merge-base with the base
    (the unit's own proposal delta vs consensus — the structural "base-vs-proposal
    change"; full text diff is rendered by ``open_pr`` in tk18, not here)."""
    proc = run_git(
        ["diff", "--name-only", f"{mb}..{branch}", "--", unit_path], cwd=root
    )
    return sorted(ln.strip() for ln in proc.stdout.splitlines() if ln.strip())


def do_review_diff(actor=None, repo_root=None):
    """Per-unit union of every local actor branch's proposals over the base, with
    divergent/stale markers (spec US #17-18, design L163) — the view that surfaces
    the disagreement the shared base hides.

    Only units with a local proposal appear (``pending_units``). Each proposal
    carries ``{branch, actor, intent, commit, parent_base, count, changed_files}``.
    ``actor`` narrows the *proposals* list to that author, but the unit's
    ``divergent_branches`` / ``stale_branches`` stay **global** — you still see who
    else conflicts with you. Reads git only; nothing stored; missing base -> no_base.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    div = {d["unit"]: d["branches"] for d in flags.compute_divergent(root, bref.sha)}
    stale_u = {}
    for s in flags.compute_stale(root, bref.sha):
        for unit in s["units"]:
            stale_u.setdefault(unit, set()).add(s["branch"])

    mb_cache = {}

    def mb_of(branch):
        if branch not in mb_cache:
            mb_cache[branch] = _merge_base(root, branch, bref.sha)
        return mb_cache[branch]

    units = []
    for entry in flags.pending_units(root, bref.sha):
        unit_path = entry["unit"]  # dictionary/<domain>/<slug>
        sid = _clean_unit(unit_path)
        proposals = pending_for_unit(root, bref.sha, sid)
        if actor:
            proposals = [p for p in proposals if p.get("actor") == actor or p.get("branch") == actor]
        if not proposals:
            continue
        for p in proposals:
            mb = mb_of(p["branch"])
            p["changed_files"] = _changed_files(root, mb, p["branch"], unit_path) if mb else []
        units.append(
            {
                "unit": sid,
                "divergent": unit_path in div,
                "divergent_branches": div.get(unit_path, []),
                "stale": unit_path in stale_u,
                "stale_branches": sorted(stale_u.get(unit_path, [])),
                "proposals": proposals,
            }
        )
    return {
        "ok": True,
        "actor": actor,
        "base_sha": bref.sha,
        "count": len(units),
        "units": units,
    }
