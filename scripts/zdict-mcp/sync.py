"""sync_base machinery (tk2 fetch primitive + tk8 base advance).

Two layers live here:

- ``sync_fetch`` (tk2): the generic "fetch under the advisory flock" primitive.
- ``do_sync_base`` (tk8): ``sync_base``'s behavior — fetch, then *monotonically*
  advance ``zdict/base`` (init if absent, no-op if equal, refuse if the base is
  not an ancestor of upstream — LocalDictBase never force-rewinds; ADR 0003
  "read-only, advancing only via sync_base"). Every successful advance then
  recomputes ``divergent``/``stale`` and folds them into the report (tk9, spec
  acceptance #23 — "sync_base recomputes after pulling").

Correctness note: the **whole fetch + ref-move + recompute is one critical
section**. The base branch is shared state, so ``update-ref`` must be inside the
same lock as the fetch (two concurrent ``sync_base`` callers must not interleave).
Because an advisory ``flock`` is per-open-file-description, re-entering
``sync_lock`` from a nested ``sync_fetch`` would self-deadlock — so
``do_sync_base`` takes one lock and runs a bare ``git fetch`` inside it, rather
than calling ``sync_fetch``. The tk9 recompute runs inside the same lock so the
base cannot move mid-scan; it is read-only git (see ``flags``).
"""
from __future__ import annotations

from pathlib import Path

try:  # package import
    from .tools import run_git, runtime_repo_root
    from .lock import sync_lock
    from . import base
    from . import flags
except ImportError:  # direct script run
    from tools import run_git, runtime_repo_root  # type: ignore
    from lock import sync_lock  # type: ignore
    import base  # type: ignore
    import flags  # type: ignore


def sync_fetch(repo_root=None, remote="origin", refspec=None, backend=None):
    """Fetch ``remote`` (optionally a ``refspec``) under the advisory sync lock.

    Returns the ``git fetch`` ``CompletedProcess``. ``backend`` is threaded to
    ``sync_lock`` so tests can force the lockfile fallback on a POSIX box.
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    with sync_lock(root, backend=backend):
        args = ["fetch", remote]
        if refspec is not None:
            args += [refspec] if isinstance(refspec, str) else list(refspec)
        return run_git(args, cwd=root)


# --- tk8: sync_base advance -------------------------------------------------


class SyncBaseError(Exception):
    """sync_base could not complete. ``code`` is surfaced in the tool result."""

    code = "sync_base_error"


class FetchError(SyncBaseError):
    code = "fetch_failed"


class UnresolvedUpstream(SyncBaseError):
    code = "unresolved_upstream"


class BaseDiverged(SyncBaseError):
    code = "base_diverged"


def do_sync_base(repo_root=None, remote="origin", upstream=None):
    """Advance ``zdict/base`` to upstream consensus under one flock; return a report.

    Semantics (ADR 0003 Q17 — monotonic, explicit, never implicit/force):
      - base absent            -> init at upstream (``created=True``)
      - base == upstream       -> no-op (``already_up_to_date=True``)
      - base is ancestor       -> fast-forward (``advanced=True``)
      - base NOT an ancestor   -> ``BaseDiverged`` (refuses to force/rewind)

    ``upstream=None`` resolves the mirrored branch via ``base.upstream_default_ref``
    (origin/HEAD). Raises ``SyncBaseError`` subclasses on failure.

    The returned report carries tk9's recomputed ``divergent`` / ``stale`` lists
    (pure git, ``flags.recompute`` against the now-current base) on every success
    path — created / advanced / already-up-to-date — so callers always see one
    stable shape. Error paths raise (never carry flags).
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    with sync_lock(root):  # one lock around fetch, the ref move, and the recompute
        fetched = run_git(["fetch", "--prune", remote], cwd=root)
        if fetched.returncode != 0:
            raise FetchError(
                f"git fetch {remote} failed: {(fetched.stderr or fetched.stdout).strip()}"
            )

        up = upstream or base.upstream_default_ref(root)
        if not up:
            raise UnresolvedUpstream(
                "cannot resolve origin default branch (refs/remotes/origin/HEAD unset); "
                "pass an explicit upstream or run `git remote set-head origin -a`"
            )
        cand_ref = f"refs/remotes/{remote}/{up}"
        cand = run_git(["rev-parse", "--verify", "--quiet", cand_ref], cwd=root)
        if cand.returncode != 0 or not cand.stdout.strip():
            raise UnresolvedUpstream(f"upstream ref {cand_ref!r} not found after fetch")
        new_sha = cand.stdout.strip()

        cur = run_git(["rev-parse", "--verify", "--quiet", base.BASE_BRANCH_FULL], cwd=root)
        old_sha = cur.stdout.strip() if (cur.returncode == 0 and cur.stdout.strip()) else None

        report = {"upstream": up, "to": new_sha}
        if old_sha is None:
            _move_base(root, new_sha)
            report.update({"created": True, "advanced": True,
                           "from": None, "already_up_to_date": False})
        elif old_sha == new_sha:
            report.update({"created": False, "advanced": False,
                           "from": old_sha, "already_up_to_date": True})
        else:
            ancestor = run_git(["merge-base", "--is-ancestor", old_sha, new_sha], cwd=root)
            if ancestor.returncode != 0:
                raise BaseDiverged(
                    f"base {old_sha[:8]} is not an ancestor of {new_sha[:8]}; LocalDictBase "
                    "advances only by fast-forward — refusing to force"
                )
            _move_base(root, new_sha)
            report.update({"created": False, "advanced": True,
                           "from": old_sha, "already_up_to_date": False})

        # tk9: recompute against the base as it now stands (new_sha == zdict/base).
        return {**report, **flags.recompute(root, new_sha)}


def _move_base(root, new_sha):
    proc = run_git(["update-ref", base.BASE_BRANCH_FULL, new_sha], cwd=root)
    if proc.returncode != 0:
        raise SyncBaseError(
            f"update-ref {base.BASE_BRANCH_FULL} failed: {(proc.stderr or proc.stdout).strip()}"
        )
