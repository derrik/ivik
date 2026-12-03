"""Fail-closed Linux worker restrictions, using only the standard library.

Landlock ABI >= 6 confines file access and cross-domain signals. seccomp blocks
network sockets, process-memory access and alternate filesystem access APIs.
This module is copied into a fresh worker; it never executes in the evaluator.
See https://docs.kernel.org/userspace-api/landlock.html for the kernel ABI.
"""

import ctypes
import errno
import os
import platform
import resource


class Ruleset(ctypes.Structure):
    _fields_ = [('fs', ctypes.c_uint64), ('net', ctypes.c_uint64),
                ('scoped', ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('access', ctypes.c_uint64), ('fd', ctypes.c_int)]


class Filter(ctypes.Structure):
    _fields_ = [('code', ctypes.c_ushort), ('jt', ctypes.c_ubyte),
                ('jf', ctypes.c_ubyte), ('k', ctypes.c_uint32)]


class Program(ctypes.Structure):
    _fields_ = [('length', ctypes.c_ushort), ('filters', ctypes.POINTER(Filter))]


def restrict(read_paths, write_paths, executable_paths, address_space_mb=None,
             cpu_seconds=None):
    """Confine a candidate worker. ``address_space_mb`` is the address-space
    cap and ``cpu_seconds`` the CPU-time cap (all threads together): the
    defaults fit stdlib candidates; model-backed workers pass larger values
    for torch/transformers. Never runs without a limit."""
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise RuntimeError('OS isolation requires Linux x86_64; no unsafe fallback')
    libc = ctypes.CDLL(None, use_errno=True)

    def checked(value):
        if value < 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
        return value

    abi = checked(libc.syscall(444, 0, 0, 1))
    if abi < 6:
        raise RuntimeError('Landlock ABI >= 6 is required; no unsafe fallback')
    # All filesystem rights through ABI 5. No device IO or link creation is
    # granted to work directories. TCP and cross-domain signals are denied.
    fs = (1 << 16) - 1
    attr = Ruleset(fs, 3, 3)
    ruleset = checked(libc.syscall(444, ctypes.byref(attr), ctypes.sizeof(attr), 0))
    read = (1 << 2) | (1 << 3)
    write = read | (1 << 1) | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 14)
    try:
        for paths, rights in ((read_paths, read), (write_paths, write),
                               (executable_paths, (1 << 0) | (1 << 2))):
            for path in paths:
                path = os.path.realpath(path)
                fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
                try:
                    mask = rights if os.path.isdir(path) else rights & ~((1 << 3) | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 8))
                    rule = PathRule(mask, fd)
                    checked(libc.syscall(445, ruleset, 1, ctypes.byref(rule), 0))
                finally:
                    os.close(fd)
        checked(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
        checked(libc.syscall(446, ruleset, 0))
    finally:
        os.close(ruleset)
    # Validate architecture; kill alternate ABI calls; deny escape channels.
    instructions = [Filter(0x20, 0, 0, 4),  # seccomp_data.arch
                    Filter(0x15, 1, 0, 0xC000003E),
                    Filter(0x06, 0, 0, 0x80000000),
                    Filter(0x20, 0, 0, 0),  # seccomp_data.nr
                    Filter(0x35, 0, 1, 0x40000000),
                    Filter(0x06, 0, 0, 0x80000000)]
    denied = (41, 53, 101, 155, 161, 165, 166, 272, 298, 304, 308,
              310, 311, 312, 321, 323, 425, 426, 427, 438)
    for number in denied:
        instructions += [Filter(0x15, 0, 1, number),
                         Filter(0x06, 0, 0, 0x00050000 | errno.EPERM)]
    instructions.append(Filter(0x06, 0, 0, 0x7FFF0000))
    array = (Filter * len(instructions))(*instructions)
    program = Program(len(instructions), array)
    checked(libc.prctl(22, 2, ctypes.byref(program), 0, 0))  # seccomp filter
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_NOFILE, (64, 64))
    resource.setrlimit(resource.RLIMIT_FSIZE, (16 * 1024**2, 16 * 1024**2))
    cap_mb = 512 if address_space_mb is None else int(address_space_mb)
    resource.setrlimit(resource.RLIMIT_AS, (cap_mb * 1024**2, cap_mb * 1024**2))
    cpu = 120 if cpu_seconds is None else int(cpu_seconds)
    resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu))
    return {'backend': 'landlock-seccomp', 'landlock_abi': abi,
            'protocol': 1, 'network': 'denied', 'fail_closed': True}


def restrict_broker(read_paths):
    """Confine the inference broker's filesystem to ``read_paths``, read-only.

    Network access stays allowed (the broker calls providers), so this adds no
    seccomp filter and no Landlock network rules. Candidate workers keep using
    :func:`restrict`. Raises rather than running unrestricted.
    """
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise RuntimeError('OS isolation requires Linux x86_64; no unsafe fallback')
    libc = ctypes.CDLL(None, use_errno=True)

    def checked(value):
        if value < 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
        return value

    abi = checked(libc.syscall(444, 0, 0, 1))
    if abi < 6:
        raise RuntimeError('Landlock ABI >= 6 is required; no unsafe fallback')
    # Every filesystem right is handled; signals and abstract sockets scoped.
    attr = Ruleset((1 << 16) - 1, 0, 3)
    ruleset = checked(libc.syscall(444, ctypes.byref(attr), ctypes.sizeof(attr), 0))
    try:
        for path in read_paths:
            path = os.path.realpath(path)
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
            try:
                rights = (1 << 2) | (1 << 3) if os.path.isdir(path) else 1 << 2
                rule = PathRule(rights, fd)
                checked(libc.syscall(445, ruleset, 1, ctypes.byref(rule), 0))
            finally:
                os.close(fd)
        checked(libc.prctl(38, 1, 0, 0, 0))  # PR_SET_NO_NEW_PRIVS
        checked(libc.syscall(446, ruleset, 0))
    finally:
        os.close(ruleset)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return {'backend': 'landlock', 'landlock_abi': abi, 'fail_closed': True}
