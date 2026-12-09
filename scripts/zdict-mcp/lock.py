"""Advisory sync lock (tk2).

design-overview Q18c / spec L125: the *only* shared critical section in the
runtime is ``sync_base``'s fetch, guarded by an advisory flock. This module is
that guard — a mechanism, not a policy; ``sync.py`` calls it, ``sync_base``'s
tool handler (tk8) calls ``sync_fetch`` which calls this.

Mechanism (Human-ratified): ``fcntl.flock`` on POSIX (macOS/Linux), with a
Windows ``O_CREAT|O_EXCL`` lockfile fallback carrying a pid+nonce token so a
crashed holder is detected as stale and evicted on next acquire. POSIX needs
no token: ``flock`` releases automatically when the process exits, so this
path cannot leave a residue.

Advisory, not mandatory: callers that skip the lock still work — this is
cooperative serialization for the runtime's own fetch path, not a filesystem
barrier. Placing the lock inside ``.git`` keeps it out of the tracked content
tree and out of ``git status`` entirely.
"""
from __future__ import annotations

import errno
import os
import time
from contextlib import contextmanager
from pathlib import Path

try:  # POSIX
    import fcntl  # type: ignore
    _HAS_FCNTL = True
except ImportError:  # pragma: no cover — Windows
    _HAS_FCNTL = False


LOCK_SUBPATH = ("zdict", "sync.lock")  # <repo>/.git/zdict/sync.lock
_LOCKFILE_POLL_SECONDS = 0.05
_LOCKFILE_TIMEOUT_SECONDS = 10.0


def lock_path(repo_root):
    return Path(repo_root) / ".git" / Path(*LOCK_SUBPATH)


@contextmanager
def sync_lock(repo_root, *, backend=None, timeout=_LOCKFILE_TIMEOUT_SECONDS):
    """Acquire the advisory sync lock, yield, release on any exit path.

    backend: ``"fcntl"`` | ``"lockfile"`` | None (auto). None prefers ``fcntl``
    on POSIX, falls back to ``lockfile`` on Windows. Tests can force
    ``"lockfile"`` to exercise the cross-platform fallback even on POSIX.
    """
    path = lock_path(repo_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    chosen = backend or ("fcntl" if _HAS_FCNTL else "lockfile")
    if chosen == "fcntl":
        with _fcntl_lock(path) as fd:
            yield fd
    elif chosen == "lockfile":
        token = _lockfile_acquire(path, timeout=timeout)
        try:
            yield path
        finally:
            _lockfile_release(path, token)
    else:
        raise ValueError(f"unknown backend: {chosen!r}")


# --- POSIX path (fcntl) -----------------------------------------------------


@contextmanager
def _fcntl_lock(path):
    # O_RDWR|O_CREAT (not 'a+'): read+write on the same fd, no truncation,
    # cross-process visible.
    fd = os.open(str(path), os.O_RDWR | os.O_CREAT, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


# --- Windows fallback (O_CREAT|O_EXCL lockfile) -----------------------------


def _lockfile_acquire(path, *, timeout):
    """Spin on an atomic exclusive create; on collision, evict stale holders."""
    token = f"{os.getpid()}:{time.time()}:{os.urandom(4).hex()}".encode()
    deadline = time.time() + timeout
    while True:
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
        except OSError as exc:
            if exc.errno != errno.EEXIST:
                raise
            if _lockfile_is_stale(path):
                try:
                    os.unlink(str(path))
                except FileNotFoundError:
                    pass
                continue
            if time.time() >= deadline:
                raise TimeoutError(f"sync lock held at {path}")
            time.sleep(_LOCKFILE_POLL_SECONDS)
            continue
        with os.fdopen(fd, "wb") as f:
            f.write(token)
        return token


def _lockfile_is_stale(path):
    """True when the pid in the token no longer refers to a live process."""
    try:
        raw = Path(path).read_bytes().decode()
        pid = int(raw.split(":", 1)[0])
    except Exception:
        return True  # unreadable/corrupt → treat as stale so we can recover
    try:
        os.kill(pid, 0)
        return False
    except OSError as exc:
        return exc.errno == errno.ESRCH  # no such process → stale


def _lockfile_release(path, token):
    """Delete only if the file still holds *our* token (never clobber a takeover)."""
    try:
        if Path(path).read_bytes() == token:
            os.unlink(str(path))
    except FileNotFoundError:
        pass
