"""rebase_branch (tk19) — explicitly replay the *caller's* branch onto the base.

Per ADR 0003 (rebase_branch — rebase only the caller's branch, re-run gate):

- **Only the caller's own branch.** The actor binding comes from ``ZDICT_ACTOR``
  (static injection); there is no argument naming someone else, so a rebase can
  never touch another actor's branch, ``zdict/base`` or ``main``.
- **Then re-run the structural gate** (ADR 0003). The rebased tree is base + this
  branch's proposals; it must still pass the single checker.
- **Never implicit** (ADR 0003 否决项). This is only the explicit tool —
  nothing calls it behind an actor's back, and it never advances base (that is
  ``sync_base``'s job).

Atomicity mirrors the append gate (tk13): a branch never *lands* a rebased state
that fails the gate. If ``git rebase`` stops on a conflict, or the gate rejects the
rebased tree, the branch is restored to its exact pre-rebase tip and the caller
gets a structured error — the branch stays stale-but-valid until the actor fixes
the proposal against the new base.

The rebased commits keep their original ``Zdict-Parent-Base`` trailers (they record
the base a proposal was *first* made against); staleness/divergence are recomputed
from git merge-base on read/``sync_base`` (tk9), not from the trailer, so the
provenance is untouched and honest.

Locking: none. A branch is single-owner (ADR 0003 per-actor), and rebase reads the
base as one captured sha without moving it, so it cannot race another actor's work.
"""
from __future__ import annotations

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


class RebaseError(Exception):
    """rebase_branch could not complete. ``code`` surfaces in the tool result."""

    code = "rebase_error"


class ActorNotBound(RebaseError):
    code = "actor_not_bound"


class NoBase(RebaseError):
    code = "no_base"


class NoBranch(RebaseError):
    code = "no_branch"


class RebaseConflict(RebaseError):
    code = "rebase_conflict"


class GitFailed(RebaseError):
    code = "git_failed"


class GateRejected(RebaseError):
    code = "gate_rejected"


def _head(wtp):
    """Current commit of the worktree's checked-out branch."""
    proc = run_git(["rev-parse", "HEAD"], cwd=wtp)
    if proc.returncode != 0:
        raise GitFailed(f"cannot read worktree HEAD: {(proc.stderr or proc.stdout).strip()}")
    return proc.stdout.strip()


def _restore(wtp, tip):
    """Force the branch back to ``tip`` and drop any untracked residue from a rebase."""
    run_git(["rebase", "--abort"], cwd=wtp)  # no-op error if none in progress
    run_git(["reset", "--hard", tip], cwd=wtp)
    run_git(["clean", "-qfd"], cwd=wtp)


def do_rebase_branch(repo_root=None):
    """Rebase the caller's own branch onto the current ``LocalDictBase`` + re-gate.

    Returns a report on success:
        ``{ok, branch, base, from, to, rebased, already_up_to_date, commits, gate}``
    Raises a ``RebaseError`` subclass otherwise — never leaving the branch in a
    mid-rebase or gate-failing state (restored to its pre-rebase tip).
    """
    root = Path(repo_root) if repo_root is not None else runtime_repo_root()
    try:
        binding = actor.resolve_binding(repo_root=root)
    except actor.ActorError as exc:
        raise ActorNotBound(str(exc))
    try:
        bref = base.resolve_base(root)
    except base.BaseAbsentError as exc:
        raise NoBase(f"LocalDictBase not set — run sync_base first ({exc})")

    # Only a branch that already carries proposals can be rebased; a fresh actor
    # has nothing to move (and we must not invent a branch here — that is propose's job).
    if not wt.branch_exists(binding.branch, repo_root=root):
        raise NoBranch(
            f"actor branch {binding.branch!r} does not exist — nothing to rebase "
            "(make a proposal first)"
        )

    wt.ensure_worktree(binding, base.BASE_REF_NAME, repo_root=root)
    wtp = Path(binding.worktree)
    pre_tip = _head(wtp)

    report = {"branch": binding.branch, "base": bref.sha, "from": pre_tip}

    # Already replayed onto base (branch contains base) -> no rebase, just re-gate.
    mb = run_git(["merge-base", pre_tip, bref.sha], cwd=root)
    merge_base = mb.stdout.strip() if mb.returncode == 0 else ""
    already_up_to_date = merge_base == bref.sha

    if not already_up_to_date:
        rb = run_git(["rebase", bref.sha], cwd=wtp)
        if rb.returncode != 0:
            _restore(wtp, pre_tip)
            raise RebaseConflict(
                f"rebase of {binding.branch} onto {bref.sha[:8]} hit conflicts (the branch "
                "was restored to its previous tip): "
                + (rb.stderr or rb.stdout).strip()
            )

    new_tip = _head(wtp)
    rebased = new_tip != pre_tip

    # Re-run the single structural gate on the rebased tree (acceptance #25). Same
    # combined semantics as the append gate: whole-tree default mode + tk6 tombstone
    # awareness. A failure rolls the branch back — the gate is the spec of correctness.
    gate_errors, _gate_infos = check_gate(
        wtp, extra_registered=flags.tombstoned_ids(root, bref.sha, wtp)
    )
    if gate_errors:
        _restore(wtp, pre_tip)
        raise GateRejected(
            "rebase succeeded but the structural gate rejected the rebased branch "
            f"(restored to {pre_tip[:8]}); resolve the proposal against the new base: "
            + " | ".join(gate_errors)
        )

    count = run_git(["rev-list", "--count", f"{bref.sha}..{new_tip}"], cwd=root).stdout.strip()
    return {
        "ok": True,
        **report,
        "to": new_tip,
        "rebased": rebased,
        "already_up_to_date": already_up_to_date,
        "commits": int(count) if count.isdigit() else 0,
        "gate": {"ok": True, "errors": []},
    }
