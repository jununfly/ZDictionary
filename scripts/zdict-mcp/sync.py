"""sync_base's fetch critical-section primitive (tk2).

design-overview Q18c / spec L125: "the only shared critical section is
``sync_base``'s fetch, guarded by an advisory flock". This is that guard's
*mechanism*: ``sync_fetch`` runs ``git fetch`` while holding ``lock.sync_lock``.

It is deliberately **not** the ``sync_base`` tool — advancing the
``LocalDictBase`` tag and recomputing ``divergent``/``stale`` (spec L141) is
tk8, which will call ``sync_fetch`` for the serialized fetch and then do the
ref move. tk2 only guarantees: fetches from the shared object store are
mutually excluded, and no base advance happens here.
"""
from __future__ import annotations

from pathlib import Path

try:  # package import
    from .tools import run_git, REPO_ROOT
    from .lock import sync_lock
except ImportError:  # direct script run
    from tools import run_git, REPO_ROOT  # type: ignore
    from lock import sync_lock  # type: ignore


def sync_fetch(repo_root=None, remote="origin", refspec=None, backend=None):
    """Fetch ``remote`` (optionally a ``refspec``) under the advisory sync lock.

    Returns the ``git fetch`` ``CompletedProcess``. ``backend`` is threaded to
    ``sync_lock`` so tests can force the lockfile fallback on a POSIX box.
    """
    root = Path(repo_root) if repo_root is not None else REPO_ROOT
    with sync_lock(root, backend=backend):
        args = ["fetch", remote]
        if refspec is not None:
            args += [refspec] if isinstance(refspec, str) else list(refspec)
        return run_git(args, cwd=root)
