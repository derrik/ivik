"""In-process isolation guard for candidate execution.

A candidate must not be able to read the private answer key, the private world
snapshot or the evaluation/validation code: doing so would make its measured
accuracy meaningless.  While candidate code runs (``ingest`` and ``answer``)
this guard blocks any attempt to open, list or read a path under

* the ``private/`` directory of the current run, and
* the ``ivik/evaluation`` and ``ivik/validation`` package directories,

by installing a PEP 578 audit hook that raises :class:`IsolationError` (whose
message begins ``isolation violation:``).  Blocked attempts are counted so the
runner can report ``isolation_violations`` per candidate.

This is deliberately *not* an OS level sandbox: it is in-process path guarding
(see the non-goals of the specification).  Known limits, documented in
``docs/validity-audit.md``: candidate code running in a thread shares the flag,
a candidate that computes a path only after the guarded region ends can read
it later, in-memory values already handed to the candidate cannot be taken
back, and code executed by a helper process that received an already open file
descriptor is not covered.

No state is shared between candidates: each candidate is executed with its own
guard object, so blocked attempts are attributed to the candidate that made
them.
"""

import contextlib
import os
import sys

#: Package directories that must stay unreachable to candidates.
GUARDED_PACKAGES = ("evaluation", "validation")

#: Audit events that can open, list or read a path.
CHECKED_EVENTS = frozenset([
    "open",
    "os.open",
    "os.listdir",
    "os.scandir",
    "glob.glob",
    "os.remove",
    "os.removedirs",
    "os.rmdir",
    "os.mkdir",
    "os.makedirs",
    "os.rename",
    "os.replace",
    "os.truncate",
    "os.utime",
    "os.chmod",
    "os.chown",
    "os.link",
    "os.symlink",
    "os.startfile",
    "os.chdir",
    "os.exec",
    "os.execv",
    "os.spawn",
    "os.system",
    "os.popen",
    "subprocess.Popen",
])

#: Events whose arguments are command lines: also check the individual words.
_COMMAND_EVENTS = frozenset(["os.system", "os.popen", "subprocess.Popen"])

_state = {"installed": False, "active": False, "guard": None, "inside": False}


class IsolationError(PermissionError):
    """Raised when candidate code touches guarded private state."""


def package_dir():
    """Absolute path of the ``ivik`` package directory."""
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def guarded_roots(run_dir=None, packages=None):
    """Paths that candidates must not read: run ``private/`` and evaluator code."""
    roots = []
    if run_dir:
        roots.append(os.path.join(os.path.abspath(run_dir), "private"))
    base = package_dir()
    for name in (GUARDED_PACKAGES if packages is None else packages):
        roots.append(os.path.join(base, name))
    return roots


class IsolationGuard:
    """The set of roots to block plus a counter of blocked attempts."""

    def __init__(self, roots):
        self.roots = [os.path.abspath(r) for r in roots if r]
        self.blocked = 0
        self.details = []

    def blocks(self, path):
        """True when ``path`` is one of the guarded roots or below it."""
        text = _as_text(path)
        if text is None:
            return False
        try:
            resolved = os.path.abspath(text)
        except (OSError, ValueError):
            return False
        for root in self.roots:
            if resolved == root or resolved.startswith(root + os.sep):
                return True
        return False


def _as_text(value):
    if isinstance(value, bytes):
        try:
            value = os.fsdecode(value)
        except UnicodeDecodeError:
            return None
    if isinstance(value, os.PathLike):
        try:
            value = os.fspath(value)
        except OSError:
            return None
        return _as_text(value)
    return value if isinstance(value, str) else None


def _candidate_paths(event, args):
    """Every string that could be a path among the audit event arguments."""
    found = []

    def add(value):
        if isinstance(value, (list, tuple, set, frozenset)):
            for item in value:
                add(item)
            return
        text = _as_text(value)
        if text is None:
            return
        found.append(text)
        if event in _COMMAND_EVENTS:
            found.extend(text.split())

    for arg in args:
        if isinstance(arg, dict):
            continue
        add(arg)
    return found


def _audit_hook(event, args):
    state = _state
    if not state["active"] or event not in CHECKED_EVENTS or state["inside"]:
        return
    guard = state["guard"]
    if guard is None:
        return
    state["inside"] = True
    try:
        for path in _candidate_paths(event, args):
            if guard.blocks(path):
                guard.blocked += 1
                guard.details.append(path)
                raise IsolationError("isolation violation: %s %s" % (event, path))
    finally:
        state["inside"] = False


def install():
    """Install the audit hook once; returns True when it was newly installed."""
    if _state["installed"]:
        return False
    sys.addaudithook(_audit_hook)
    _state["installed"] = True
    return True


def current_guard():
    """The guard that is enforcing right now, or None."""
    return _state["guard"] if _state["active"] else None


@contextlib.contextmanager
def enforcing(guard):
    """Block guarded paths (through ``guard``) for the duration of the block."""
    install()
    previous = (_state["active"], _state["guard"])
    _state["active"] = guard is not None
    _state["guard"] = guard
    try:
        yield guard
    finally:
        _state["active"], _state["guard"] = previous
