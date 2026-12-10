"""divergent / stale recomputation (tk9) — pure git math, nothing stored.

ADR 0003 / spec L139-141, design-overview L90-91:

  - **stale**     : an actor branch whose ``merge-base`` with the new base LAGS
                    the base **and** whose changed unit also moved upstream
                    (per-unit; only flagged, never auto-rebased).
  - **divergent** : a unit touched *differently* on >=2 actor branches from a
                    common base — the branches' ``<unit>`` trees differ.

Both are computed **purely from git** at read / ``sync_base`` time. Nothing here
is persisted (spec L172-174 — "derived state is never persisted"; git is the only
source of truth), so ``sync_base`` (tk8) recomputes them fresh on every advance,
and the read tools (tk16 ``search_by_state``, tk17 ``review_diff``) call the
**same** functions rather than forking a second implementation.

Every answer is a fresh ``git`` query — merge-base, path diff, tree rev-parse.
No cache, no write-back, no auto-resolution: divergence is surfaced, the human /
explicit ``rebase_branch`` (tk19) resolves it (Q21 — only-mark).
"""
from __future__ import annotations

from pathlib import Path

try:  # package import
    from .tools import run_git, load_checker
    from . import base
except ImportError:  # direct script run
    from tools import run_git, load_checker  # type: ignore
    import base  # type: ignore

# A "unit" is an atomic sense directory ``dictionary/<domain>/<slug>/`` (ADR 0001:
# sense = word x domain). The checker identifies senses the same way (a dir under
# ``dictionary/<domain>/`` holding a ``sense.json``); flags only needs the path
# prefix, so any changed file collapses to its first three path components.
_UNIT_PREFIX = "dictionary/"
_UNIT_DEPTH = 3  # dictionary / <domain> / <slug>


# --- unit identification -----------------------------------------------------


def unit_of(path):
    """Collapse a repo-relative path to its unit id, or ``None`` if it is not
    inside a ``dictionary/<domain>/<slug>/`` subtree.

    ``dictionary/ai-coding/token/en.md`` -> ``dictionary/ai-coding/token``.
    ``domains.json`` / ``schema/x.json`` -> ``None`` (not a unit, ignored).
    """
    parts = path.split("/")
    if len(parts) >= _UNIT_DEPTH and parts[0] == "dictionary":
        return "/".join(parts[:_UNIT_DEPTH])
    return None


def changed_units(root, rev_a, rev_b):
    """Set of unit ids whose content differs between ``rev_a`` and ``rev_b``.

    Paths outside the ``dictionary/`` tree are dropped. A failed diff yields an
    empty set rather than an exception (this runs inside read paths / the sync
    lock; a bad rev degrades to "no change" instead of aborting a sync).
    """
    proc = run_git(["diff", "--name-only", f"{rev_a}..{rev_b}"], cwd=root)
    if proc.returncode != 0:
        return set()
    units = set()
    for line in proc.stdout.splitlines():
        unit = unit_of(line.strip())
        if unit:
            units.add(unit)
    return units


# --- branch enumeration ------------------------------------------------------


def list_actor_branches(root=None):
    """Local proposal branches ``zdict/<kind>/<id>`` — excluding ``zdict/base``.

    The per-device model (ADR 0003): proposal branches live locally in the one
    clone, so ``for-each-ref refs/heads/zdict/`` is the actor set. Read-only.
    """
    root = Path(root) if root is not None else None
    proc = run_git(
        ["for-each-ref", "--format=%(refname)", "refs/heads/zdict/"], cwd=root
    )
    if proc.returncode != 0:
        return []
    out = []
    for line in proc.stdout.splitlines():
        ref = line.strip()
        if not ref or not ref.startswith("refs/heads/"):
            continue
        short = ref[len("refs/heads/"):]
        if base.is_base_ref(short):  # never treat the base itself as an actor
            continue
        out.append(short)
    return out


def _merge_base(root, a, b):
    proc = run_git(["merge-base", a, b], cwd=root)
    sha = proc.stdout.strip()
    return sha if (proc.returncode == 0 and sha) else None


def _unit_tree_hash(root, ref, unit):
    """The tree/blob oid of ``unit`` as of ``ref``; ``None`` when absent there.

    Comparing this across branches is the "touched *differently*" test — equal
    oids mean identical content (not divergent), differing/absent means conflict.
    """
    proc = run_git(["rev-parse", "--verify", "--quiet", f"{ref}:{unit}"], cwd=root)
    sha = proc.stdout.strip()
    return sha or None


# --- the two computations ----------------------------------------------------


def compute_stale(root, base_sha):
    """``[{"branch", "units": [...]}, ...]`` — behind-base branches whose changed
    unit moved upstream.

    A branch is stale only when BOTH hold (spec L140-141): its merge-base with
    the new base lags the base, AND a unit it changed was also changed between
    that merge-base and the new base. Clean units that upstream did not touch
    are never marked stale.
    """
    if not base_sha:
        return []
    stale = []
    for branch in sorted(list_actor_branches(root)):
        mb = _merge_base(root, branch, base_sha)
        if not mb or mb == base_sha:
            continue  # up to date (or no common ancestor) -> not stale
        upstream_moved = changed_units(root, mb, base_sha)
        if not upstream_moved:
            continue
        hit = changed_units(root, mb, branch) & upstream_moved
        if hit:
            stale.append({"branch": branch, "units": sorted(hit)})
    return stale


def compute_divergent(root, base_sha):
    """``[{"unit", "branches": [...]}, ...]`` — units touched differently on >=2
    actor branches from their (common) base.

    Each branch's changes are measured against *its* merge-base with the new
    base (its fork point). A unit is divergent only when touched by >=2 branches
    AND their tree blobs for that unit are not all equal (spec L139).
    """
    if not base_sha:
        return []
    touched = {}  # unit -> {branch: tree_oid_or_None}
    for branch in sorted(list_actor_branches(root)):
        mb = _merge_base(root, branch, base_sha)
        if not mb:
            continue
        for unit in changed_units(root, mb, branch):
            touched.setdefault(unit, {})[branch] = _unit_tree_hash(root, branch, unit)
    divergent = []
    for unit, per_branch in sorted(touched.items()):
        if len(per_branch) >= 2 and len(set(per_branch.values())) > 1:
            divergent.append({"unit": unit, "branches": sorted(per_branch)})
    return divergent


def pending_units(root, base_sha):
    """``[{"unit", "branches": [...]}, ...]`` — units with >=1 actor proposal over the base.

    A branch "has a pending proposal" on a unit when it changed that unit relative
    to **its own merge-base with the base** (its fork point) — *not* merely when it
    differs from the base (which would also catch a branch that is simply behind).
    This is the LocalDictDiff read side the ``search_by_state`` tool (tk16) needs;
    it reuses the same ``_merge_base`` / ``changed_units`` primitives as
    ``compute_divergent`` (which is this touched-map filtered to >=2 differing
    branches), so there is one definition of "what a branch changed".
    """
    if not base_sha:
        return []
    touched = {}  # unit -> set(branch)
    for branch in sorted(list_actor_branches(root)):
        mb = _merge_base(root, branch, base_sha)
        if not mb:
            continue
        for unit in changed_units(root, mb, branch):
            touched.setdefault(unit, set()).add(branch)
    return [{"unit": u, "branches": sorted(bs)} for u, bs in sorted(touched.items())]


def recompute(root, base_sha):
    """Both flags as one dict, ready to merge into ``sync_base``'s report.

    Pure read; never touches the base ref or any branch. Returns fresh lists
    every call (no caching — git is the source of truth).
    """
    return {
        "divergent": compute_divergent(root, base_sha),
        "stale": compute_stale(root, base_sha),
    }


# --- retract tombstone (tk6 — gate side) -------------------------------------

_BASE_SENSE_SUFFIX = "/sense.json"


def _sense_id_from_path(path):
    """``dictionary/<domain>/<slug>/sense.json`` -> ``<domain>/<slug>``, else None.

    The checker identifies senses by that id (its ``sense_ids_present`` walk), so
    the tombstone set is produced in the *same* form the gate compares against —
    one id vocabulary, no ``dictionary/`` prefix to trip over.
    """
    parts = path.split("/")
    if len(parts) >= 4 and parts[0] == "dictionary" and path.endswith(_BASE_SENSE_SUFFIX):
        return f"{parts[1]}/{parts[2]}"
    return None


def tombstoned_ids(root, base_sha, tree_dir):
    """Sense ids (``<domain>/<slug>``) registered in base but absent from ``tree_dir``.

    These are the units a branch has **retracted** — a tombstone whose real removal
    lands only at merge (ADR 0003). The append/review gate feeds this set as
    ``extra_registered`` so a surviving facet's ``see_also`` into a base unit this
    branch already dropped is not a hard error before the merge. A target that lives
    neither on the tree nor in base stays a genuine dangling ``see_also``.

    Pure read: ``git ls-tree`` of the base snapshot (no checkout) plus a directory
    walk of ``tree_dir`` reusing the checker's own ``sense_ids_present`` — so the
    branch side is counted exactly as the gate counts it (no second sense-id rule).
    """
    if not base_sha:
        return set()
    proc = run_git(
        ["ls-tree", "-r", "--name-only", base_sha, "--", "dictionary/"], cwd=root
    )
    if proc.returncode != 0:
        return set()
    base_ids = {sid for sid in (_sense_id_from_path(ln.strip()) for ln in proc.stdout.splitlines()) if sid}
    present = load_checker().sense_ids_present(Path(tree_dir) / "dictionary")
    return base_ids - present
