"""Unix-socket HTTP/JSON client for the IVIK V0 MCP adapter.

Performs one bounded HTTP/1.1 exchange over ``IVIK_V0_SOCKET`` using the bearer
token from ``IVIK_V0_TOKEN_FILE``. The token file is read and permission-checked
on every call. One monotonic deadline bounds the entire exchange (connect, send,
and receive), and received bodies are bounded by ``max_response``. No error
message ever contains a host path or token.
"""

from dataclasses import dataclass
import json
import os
import re
import select
import socket
import stat
import time
from typing import Any, Dict, List, Optional, Tuple, Union
from urllib.parse import quote

DEFAULT_SOCKET = "./.ivik_v0.sock"
DEFAULT_TOKEN_FILE = "./.ivik_v0_token"
MIN_TOKEN_CHARS = 32
MAX_HEADER_BYTES = 65536

_STATUS_LINE_RE = re.compile(rb"^HTTP/1\.[01] ([0-9]{3})(?: [^\r\n]*)?$")
_CONTENT_LENGTH_RE = re.compile(r"^[0-9]{1,18}$")


@dataclass(frozen=True)
class NativeResponse:
    status: int
    body: Dict[str, Any]


@dataclass(frozen=True)
class AdapterFailure:
    """Typed adapter-side failure before or during a native exchange.

    ``kind`` is one of:
    - ``"credentials"``: token file unreadable or insecure (nothing sent)
    - ``"not_connected"``: could not connect to the Unix socket (nothing sent)
    - ``"timeout"``: deadline exceeded during send or receive
    - ``"no_complete_response"``: connection closed or broken before full body
    - ``"too_large"``: response body exceeds ``max_response``
    - ``"bad_response"``: malformed HTTP or unexpected JSON body
    """

    kind: str
    message: str


ExchangeResult = Union[NativeResponse, AdapterFailure]


def socket_path_from_env() -> str:
    return os.environ.get("IVIK_V0_SOCKET") or DEFAULT_SOCKET


def token_path_from_env() -> str:
    return os.environ.get("IVIK_V0_TOKEN_FILE") or DEFAULT_TOKEN_FILE


def read_checked_token(path: str) -> Union[str, AdapterFailure]:
    """Read and validate the bearer token file without exposing its path.

    Opens with O_NONBLOCK so unsupported file types such as FIFOs with no
    writer fail immediately after fstat without blocking the sequential
    adapter.
    """
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except (OSError, ValueError):
        return AdapterFailure("credentials", "cannot read token file")
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            return AdapterFailure("credentials", "cannot read token file")
        if stat.S_IMODE(info.st_mode) & 0o077:
            return AdapterFailure("credentials", "insecure token file")
        chunks: List[bytes] = []
        total = 0
        while total < 65537:
            chunk = os.read(fd, 65537 - total)
            if not chunk:
                break
            chunks.append(chunk)
            total += len(chunk)
        raw = b"".join(chunks)
    except OSError:
        return AdapterFailure("credentials", "cannot read token file")
    finally:
        try:
            os.close(fd)
        except OSError:
            pass
    if len(raw) > 65536:
        return AdapterFailure("credentials", "cannot read token file")
    token_bytes = raw.strip()
    if len(token_bytes) < MIN_TOKEN_CHARS:
        return AdapterFailure("credentials", "insecure token file")
    if b"\n" in token_bytes or b"\r" in token_bytes:
        return AdapterFailure("credentials", "cannot read token file")
    return token_bytes.decode("latin-1")


def _reject_constant(_name: str) -> None:
    raise ValueError("invalid JSON constant")


def _recv_until_deadline(
    sock: socket.socket,
    size: int,
    deadline: float,
) -> Union[bytes, AdapterFailure]:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        return AdapterFailure("timeout", "no response within the time limit")
    sock.settimeout(remaining)
    try:
        return sock.recv(size)
    except (TimeoutError, socket.timeout):
        return AdapterFailure("timeout", "no response within the time limit")
    except OSError:
        return AdapterFailure("no_complete_response", "no complete response from service")


def _read_headers(
    sock: socket.socket,
    deadline: float,
) -> Union[Tuple[int, Dict[str, List[str]], bytearray], AdapterFailure]:
    buf = bytearray()
    while True:
        end = buf.find(b"\r\n\r\n")
        if end != -1:
            break
        if len(buf) >= MAX_HEADER_BYTES:
            return AdapterFailure("bad_response", "invalid response from service")
        chunk = _recv_until_deadline(sock, min(65536, MAX_HEADER_BYTES - len(buf)), deadline)
        if isinstance(chunk, AdapterFailure):
            return chunk
        if not chunk:
            return AdapterFailure("no_complete_response", "no complete response from service")
        buf.extend(chunk)

    header_block = bytes(buf[:end])
    remainder = bytearray(buf[end + 4:])
    lines = header_block.split(b"\r\n")
    if not lines:
        return AdapterFailure("bad_response", "invalid response from service")
    match = _STATUS_LINE_RE.match(lines[0])
    if not match:
        return AdapterFailure("bad_response", "invalid response from service")
    status = int(match.group(1))

    headers: Dict[str, List[str]] = {}
    for raw_line in lines[1:]:
        if b":" not in raw_line:
            return AdapterFailure("bad_response", "invalid response from service")
        name_b, val_b = raw_line.split(b":", 1)
        name = name_b.decode("latin-1").strip().lower()
        val = val_b.decode("latin-1").strip()
        headers.setdefault(name, []).append(val)
    return status, headers, remainder


def _read_fixed_body(
    sock: socket.socket,
    initial: bytearray,
    length: int,
    deadline: float,
) -> Union[bytes, AdapterFailure]:
    if len(initial) >= length:
        return bytes(initial[:length])
    body = initial
    while len(body) < length:
        chunk = _recv_until_deadline(sock, min(65536, length - len(body)), deadline)
        if isinstance(chunk, AdapterFailure):
            return chunk
        if not chunk:
            return AdapterFailure("no_complete_response", "no complete response from service")
        body.extend(chunk)
    return bytes(body)


def _read_chunked_body(
    sock: socket.socket,
    buf: bytearray,
    max_response: int,
    deadline: float,
) -> Union[bytes, AdapterFailure]:
    out = bytearray()

    def ensure_line() -> Union[bytes, AdapterFailure]:
        while True:
            pos = buf.find(b"\r\n")
            if pos != -1:
                line = bytes(buf[:pos])
                del buf[:pos + 2]
                return line
            if len(buf) >= MAX_HEADER_BYTES:
                return AdapterFailure("bad_response", "invalid response from service")
            chunk = _recv_until_deadline(sock, 65536, deadline)
            if isinstance(chunk, AdapterFailure):
                return chunk
            if not chunk:
                return AdapterFailure("no_complete_response", "no complete response from service")
            buf.extend(chunk)

    while True:
        size_line = ensure_line()
        if isinstance(size_line, AdapterFailure):
            return size_line
        size_token = size_line.split(b";", 1)[0].strip()
        if not size_token or not re.fullmatch(rb"[0-9A-Fa-f]{1,16}", size_token):
            return AdapterFailure("bad_response", "invalid response from service")
        chunk_size = int(size_token, 16)
        if chunk_size == 0:
            # Consume trailing headers until empty line.
            while True:
                trailer = ensure_line()
                if isinstance(trailer, AdapterFailure):
                    return trailer
                if trailer == b"":
                    return bytes(out)
        if len(out) + chunk_size > max_response:
            return AdapterFailure("too_large", "response exceeds IVIK_MCP_MAX_RESPONSE")
        need = chunk_size + 2  # chunk data + trailing CRLF
        while len(buf) < need:
            chunk = _recv_until_deadline(sock, min(65536, need - len(buf)), deadline)
            if isinstance(chunk, AdapterFailure):
                return chunk
            if not chunk:
                return AdapterFailure("no_complete_response", "no complete response from service")
            buf.extend(chunk)
        if buf[chunk_size:chunk_size + 2] != b"\r\n":
            return AdapterFailure("bad_response", "invalid response from service")
        out.extend(buf[:chunk_size])
        del buf[:need]


def _read_eof_body(
    sock: socket.socket,
    initial: bytearray,
    max_response: int,
    deadline: float,
) -> Union[bytes, AdapterFailure]:
    if len(initial) > max_response:
        return AdapterFailure("too_large", "response exceeds IVIK_MCP_MAX_RESPONSE")
    body = initial
    while True:
        chunk = _recv_until_deadline(sock, 65536, deadline)
        if isinstance(chunk, AdapterFailure):
            return chunk
        if not chunk:
            return bytes(body)
        body.extend(chunk)
        if len(body) > max_response:
            return AdapterFailure("too_large", "response exceeds IVIK_MCP_MAX_RESPONSE")


def exchange(
    method: str,
    path: str,
    *,
    body: Optional[bytes] = None,
    timeout: float,
    max_response: int,
    socket_path: Optional[str] = None,
    token_path: Optional[str] = None,
) -> ExchangeResult:
    """Perform one authenticated HTTP/JSON exchange over the Unix socket."""
    tok_path = token_path if token_path is not None else token_path_from_env()
    token_or_err = read_checked_token(tok_path)
    if isinstance(token_or_err, AdapterFailure):
        return token_or_err
    token = token_or_err

    sock_path = socket_path if socket_path is not None else socket_path_from_env()
    deadline = time.monotonic() + timeout

    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return AdapterFailure("not_connected", "service unavailable")
        sock.settimeout(remaining)
        try:
            sock.connect(sock_path)
        except OSError:
            return AdapterFailure("not_connected", "service unavailable")

        target = quote(
            path,
            safe="!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~",
            errors="surrogateescape",
        )
        header_lines = [
            f"{method} {target} HTTP/1.1",
            "Host: localhost",
            f"Authorization: Bearer {token}",
            "Connection: close",
        ]
        if body is not None:
            header_lines.append("Content-Type: application/json")
            header_lines.append(f"Content-Length: {len(body)}")
        raw_request = ("\r\n".join(header_lines) + "\r\n\r\n").encode("latin-1")
        if body is not None:
            raw_request += body

        view = memoryview(raw_request)
        sent = 0
        while sent < len(view):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return AdapterFailure("timeout", "no response within the time limit")
            try:
                rlist, wlist, _ = select.select([sock], [sock], [], remaining)
            except OSError:
                break
            if rlist:
                # The service may have answered early (e.g. 413) or closed; try reading.
                break
            if not wlist:
                return AdapterFailure("timeout", "no response within the time limit")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return AdapterFailure("timeout", "no response within the time limit")
            sock.settimeout(remaining)
            try:
                n = sock.send(view[sent : sent + 65536])
            except (TimeoutError, socket.timeout):
                return AdapterFailure("timeout", "no response within the time limit")
            except OSError:
                # The service may have answered early (e.g. 413); try reading.
                break
            if n == 0:
                break
            sent += n

        head = _read_headers(sock, deadline)
        if isinstance(head, AdapterFailure):
            return head
        status, headers, remainder = head

        te_values = headers.get("transfer-encoding", [])
        cl_values = headers.get("content-length", [])
        is_chunked = any("chunked" in v.lower() for v in te_values)

        if is_chunked:
            raw_body = _read_chunked_body(sock, remainder, max_response, deadline)
        elif te_values:
            return AdapterFailure("bad_response", "invalid response from service")
        elif cl_values:
            if len(cl_values) != 1 or not _CONTENT_LENGTH_RE.match(cl_values[0]):
                return AdapterFailure("bad_response", "invalid response from service")
            length = int(cl_values[0])
            if length > max_response:
                return AdapterFailure("too_large", "response exceeds IVIK_MCP_MAX_RESPONSE")
            raw_body = _read_fixed_body(sock, remainder, length, deadline)
        else:
            raw_body = _read_eof_body(sock, remainder, max_response, deadline)

        if isinstance(raw_body, AdapterFailure):
            return raw_body

        try:
            parsed = json.loads(raw_body.decode("utf-8"), parse_constant=_reject_constant)
        except (UnicodeDecodeError, ValueError, RecursionError):
            return AdapterFailure("bad_response", "invalid response from service")
        if not isinstance(parsed, dict):
            return AdapterFailure("bad_response", "invalid response from service")
        return NativeResponse(status=status, body=parsed)
    finally:
        try:
            sock.close()
        except OSError:
            pass
