"""Per-actor git worktree lifecycle (tk2).

design-overview Q18c / spec L125: each actor branch gets its own worktree
sharing the ``.git`` object store. tk2 ships exactly three primitives and no
policy on top of them:

- ``ensure_worktree(binding, base_ref)`` — idempotent attach. Already attached
  → no-op; else ``git worktree add`` (creating the branch from ``base_ref``).
- ``remove_worktree(binding)`` — explicit teardown.
- ``prune_worktrees()`` — explicit ``git worktree prune``.

Boundaries held:
- **What ``base`` *is* stays tk7's** (LocalDictBase). tk2 receives ``base_ref``
  as a parameter; it never resolves a consensus tag or fetches on its own.
- **Nothing is implicit.** No auto-create, auto-remove, auto-prune, auto-rebase
  (design-overview 否决项 / Q26) — the caller (tk8 ``sync_base``, tk10
  ``propose_*``, tk18 ``open_pr``) decides when to invoke these.
- **No state stored.** Every answer is queried from git each call
  (project anti-drift rule: derived state is never persisted).
"""
from __future__ import annotations

from pathlib import Path

try:  # package import
    from .tools import run_git
except ImportError:  # direct script run (selftest puts the package on sys.path)
    from tools import run_git  # type: ignore


def branch_exists(branch, repo_root=None):
    """Whether ``refs/heads/<branch>`` resolves."""
    proc = run_git(["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                   cwd=repo_root)
    return proc.returncode == 0


def worktree_list(repo_root=None):
    """Registered worktrees as ``[(path, branch_or_None), ...]`` from porcelain."""
    proc = run_git(["worktree", "list", "--porcelain"], cwd=repo_root)
    if proc.returncode != 0:
        return []
    entries = []
    path = branch = None

    def flush():
        nonlocal path, branch
        if path is not None:
            entries.append((Path(path), branch))
        path = branch = None

    for line in proc.stdout.splitlines():
        if not line.strip():
            flush()
        elif line.startswith("worktree "):
            flush()
            path = line[len("worktree "):].strip()
        elif line.startswith("branch "):
            branch = line[len("branch "):].strip()
    flush()
    return entries


def worktree_exists(binding, repo_root=None):
    """Whether the actor's worktree path is already registered by git."""
    want = _norm(binding.worktree)
    for p, _b in worktree_list(repo_root):
        if _norm(str(p)) == want:
            return True
    return False


def ensure_worktree(binding, base_ref, repo_root=None):
    """Idempotently attach the actor's worktree; return a small result dict.

    - already attached                    → no-op
    - branch exists, worktree not         → ``git worktree add <path> <branch>``
    - neither                             → ``git worktree add -b <branch> <path> <base_ref>``

    Raises ``RuntimeError`` on any non-zero git exit (never a silent partial).
    """
    if worktree_exists(binding, repo_root):
        return {"created": False, "reason": "already-attached",
                "worktree": binding.worktree, "branch": binding.branch}
    if branch_exists(binding.branch, repo_root):
        proc = run_git(["worktree", "add", binding.worktree, binding.branch],
                       cwd=repo_root)
    else:
        proc = run_git(
            ["worktree", "add", "-b", binding.branch, binding.worktree, base_ref],
            cwd=repo_root,
        )
    if proc.returncode != 0:
        raise RuntimeError(
            f"git worktree add failed for {binding.branch} at {binding.worktree}: "
            f"{(proc.stderr or proc.stdout).strip()}"
        )
    return {"created": True, "reason": "attached",
            "worktree": binding.worktree, "branch": binding.branch}


def remove_worktree(binding, force=False, repo_root=None):
    """Explicitly detach a worktree (never implicit; ``force`` for dirty trees)."""
    args = ["worktree", "remove"] + (["--force"] if force else []) + [binding.worktree]
    proc = run_git(args, cwd=repo_root)
    if proc.returncode != 0:
        raise RuntimeError(
            f"git worktree remove failed for {binding.worktree}: "
            f"{(proc.stderr or proc.stdout).strip()}"
        )
    return {"removed": True, "worktree": binding.worktree}


def prune_worktrees(repo_root=None):
    """Explicit ``git worktree prune`` (cleanups stale registrations)."""
    proc = run_git(["worktree", "prune", "--verbose"], cwd=repo_root)
    if proc.returncode != 0:
        raise RuntimeError(
            f"git worktree prune failed: {(proc.stderr or proc.stdout).strip()}"
        )
    return {"pruned": True, "output": proc.stdout}


def _norm(p):
    """Best-effort absolute path for comparison (follows symlinks like /tmp)."""
    try:
        return str(Path(p).resolve())
    except OSError:  # pragma: no cover
        return str(Path(p).absolute())
