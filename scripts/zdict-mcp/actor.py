"""Actor identity + binding resolution (tk1).

Static injection (ADR 0003 / spec L123-124, design-overview Q18b / Q19(1)):
``ZDICT_ACTOR`` is set once at spawn — one per-session process, one actor.
This module *derives* that actor's binding (git branch + worktree location);
it never stores or creates anything. A worktree path computed here is only a
plan — actually running ``git worktree add`` and the ``sync_base`` flock
critical section land in tk2.

Why a branch-name transform at all: ``ZDICT_ACTOR`` carries a ``:`` (``human:``
/ ``agent:``) and ``:`` is illegal in a git ref, so the raw string cannot be
the branch. The id charset below is deliberately the intersection of git-ref-
safe and filesystem-safe, which is what makes ``branch_name`` and
``worktree_path`` trivially correct.

Anti-drift: no state is persisted here. The binding is recomputed from the
environment every start — there is deliberately no central session registry
(spec L124).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

try:  # package import (python3 -m zdict-mcp.server)
    from .tools import REPO_ROOT
except ImportError:  # direct script run (sys.path already points at the package)
    from tools import REPO_ROOT  # type: ignore

# --- actor identity grammar -------------------------------------------------

KINDS = ("human", "agent")

# id: only chars that are simultaneously legal in a git ref and a filename.
# Extra rules below reject the remaining git-ref foot-guns (leading ./-, '..',
# trailing .lock) — ':' is already excluded, so the string is branch- and
# path-safe with no further sanitizing.
_ID_RE = re.compile(r"^[A-Za-z0-9._-]+$")

BRANCH_PREFIX = "zdict"          # branch = zdict/<kind>/<id>   (Q18b, namespaced)
WORKTREE_SUBPATH = ("zdict", "worktrees")  # <repo>/.git/zdict/worktrees/<kind>-<id>


class ActorError(Exception):
    """ZDICT_ACTOR is absent or malformed. Never defaults silently to an actor."""


def parse_actor(raw):
    """Parse a raw ``ZDICT_ACTOR`` string into ``(kind, id)``.

    Raises ``ActorError`` for None/empty, a stray/missing ``:``, an unknown
    kind, or an id outside the branch-/path-safe charset.
    """
    if raw is None:
        raise ActorError("ZDICT_ACTOR is not set")
    raw = raw.strip()
    if not raw:
        raise ActorError("ZDICT_ACTOR is empty")
    if raw.count(":") != 1:
        raise ActorError(
            f"ZDICT_ACTOR must be '<kind>:<id>' with exactly one ':', got {raw!r}"
        )
    kind, _, ident = raw.partition(":")
    if kind not in KINDS:
        raise ActorError(f"ZDICT_ACTOR kind must be one of {KINDS}, got {kind!r}")
    _validate_id(ident)
    return kind, ident


def _validate_id(ident):
    if not ident:
        raise ActorError("ZDICT_ACTOR id is empty")
    if not _ID_RE.match(ident):
        raise ActorError(
            f"ZDICT_ACTOR id {ident!r} has illegal characters "
            "(allowed: [A-Za-z0-9._-])"
        )
    if ident[0] in ".-":
        raise ActorError(f"ZDICT_ACTOR id {ident!r} must not start with '.' or '-'")
    if ".." in ident:
        raise ActorError(f"ZDICT_ACTOR id {ident!r} must not contain '..'")
    if ident.endswith(".lock"):
        raise ActorError(f"ZDICT_ACTOR id {ident!r} must not end with '.lock'")


def branch_name(kind, ident):
    """Git-safe proposal branch for an actor: ``zdict/<kind>/<id>`` (Q18b)."""
    return f"{BRANCH_PREFIX}/{kind}/{ident}"


def worktree_path(kind, ident, repo_root=None):
    """The worktree *location* an actor would use — inside ``.git`` so it never
    shows up in the content tree / ``git status``. tk1 computes it; tk2 builds it.
    """
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    return root / ".git" / Path(*WORKTREE_SUBPATH) / f"{kind}-{ident}"


class Binding:
    """The resolved, stored-nowhere identity of this session's actor."""

    __slots__ = ("actor", "kind", "id", "branch", "worktree")

    def __init__(self, actor, kind, ident, branch, worktree):
        self.actor = actor          # the raw "kind:id" string (trailing space stripped)
        self.kind = kind
        self.id = ident
        self.branch = branch        # "zdict/<kind>/<id>"
        self.worktree = str(worktree)  # path string; created in tk2

    def to_dict(self):
        return {
            "actor": self.actor,
            "kind": self.kind,
            "id": self.id,
            "branch": self.branch,
            "worktree": self.worktree,
        }

    def __repr__(self):
        return f"Binding({self.actor!r}, branch={self.branch!r})"


def resolve_binding(raw_actor=None, repo_root=None):
    """Resolve ``ZDICT_ACTOR`` (env when ``raw_actor`` is None) into a Binding.

    Raises ``ActorError`` when the identity is absent or malformed. This is the
    single entry point the server uses at spawn; it does not exit the process —
    the caller decides how to degrade (reads stay allowed without an actor).
    """
    if raw_actor is None:
        raw_actor = os.environ.get("ZDICT_ACTOR")
    kind, ident = parse_actor(raw_actor)
    return Binding(
        actor=raw_actor.strip(),
        kind=kind,
        ident=ident,
        branch=branch_name(kind, ident),
        worktree=worktree_path(kind, ident, repo_root),
    )
