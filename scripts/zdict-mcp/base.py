"""LocalDictBase — the read-only consensus snapshot (tk7: define + resolve).

ADR 0003 / spec L22-25, L108-110: ``LocalDictBase`` is a local ref mirroring the
repo's consensus, **read-only**, advancing **only** via an explicit
``sync_base``. tk7 *defines* that object and *resolves* its current commit; it
never creates or moves the ref — the first materialization and every advance
are tk8's ``sync_base``, run under tk2's flock.

Representation (Human-ratified): a local **branch** ``zdict/base`` mirroring
``origin``'s default branch. Chosen over a tag because ``sync_base`` advances it
monotonically (``--ff-only``) and tk9's divergent/stale math is a plain
``merge-base`` against a commit-carrying ref. The ``zdict/`` namespace matches
actor branches (``zdict/<kind>/<id>``) without colliding with them.

Anti-drift: nothing is stored. The sha is read from git every call, so a moved
base is never reflected by a stale cache (project derived-never-persisted rule).
"""
from __future__ import annotations

try:  # package import
    from .tools import run_git
except ImportError:  # direct script run
    from tools import run_git  # type: ignore

# --- the base contract -------------------------------------------------------

BASE_REF_NAME = "zdict/base"                       # local branch name
BASE_BRANCH_FULL = f"refs/heads/{BASE_REF_NAME}"   # fully-qualified ref
ORIGIN_HEAD_SYMBOLIC = "refs/remotes/origin/HEAD"  # tracks upstream default branch
_ORIGIN_REMOTE_PREFIX = "refs/remotes/origin/"


class BaseAbsentError(Exception):
    """``zdict/base`` not materialized yet.

    Not auto-created here: by ADR 0003 the base advances **only** via an
    explicit ``sync_base`` (tk8). Reads should degrade to "no base" on this.
    """


class BaseRef:
    """A resolved base snapshot: its ref name + the commit it points at."""

    __slots__ = ("name", "sha")

    def __init__(self, name, sha):
        self.name = name
        self.sha = sha

    def to_dict(self):
        return {"name": self.name, "sha": self.sha}

    def __repr__(self):
        short = self.sha[:8] if self.sha else "?"
        return f"BaseRef({self.name!r}, {short})"


def resolve_base(repo_root=None):
    """Resolve the current ``LocalDictBase`` to a ``BaseRef(name, sha)``.

    Raises ``BaseAbsentError`` when ``zdict/base`` does not exist (the base is
    created/advanced only by tk8's ``sync_base``). Re-reads git each call.
    """
    proc = run_git(["rev-parse", "--verify", "--quiet", BASE_BRANCH_FULL], cwd=repo_root)
    sha = proc.stdout.strip()
    if proc.returncode != 0 or not sha:
        raise BaseAbsentError(
            f"LocalDictBase '{BASE_REF_NAME}' is not set — run sync_base (tk8) to initialize it"
        )
    return BaseRef(BASE_REF_NAME, sha)


def is_base_ref(name):
    """True when ``name`` denotes the base branch.

    Writer guard for tk10: a proposal must commit onto its **actor** branch,
    never onto base. Matches the short name and the fully-qualified forms, and
    nothing else (a tag also literally called ``base`` is *not* the base).
    """
    if not isinstance(name, str):
        return False
    return name in (BASE_REF_NAME, BASE_BRANCH_FULL, f"heads/{BASE_REF_NAME}")


def upstream_default_ref(repo_root=None):
    """The upstream ref ``LocalDictBase`` mirrors: ``origin``'s default branch.

    Read from the ``refs/remotes/origin/HEAD`` symbolic target (e.g.
    ``refs/remotes/origin/main`` -> ``main``), exactly as ``git clone`` records
    it. Returns ``None`` when unresolved (a repo whose origin/HEAD was never
    set). ``sync_base`` (tk8) maps fetch(upstream) -> base advance; callers may
    override without consulting this.
    """
    proc = run_git(["symbolic-ref", "--quiet", ORIGIN_HEAD_SYMBOLIC], cwd=repo_root)
    if proc.returncode != 0:
        return None
    target = proc.stdout.strip()
    return target[len(_ORIGIN_REMOTE_PREFIX):] if target.startswith(_ORIGIN_REMOTE_PREFIX) else target
