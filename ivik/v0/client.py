"""Client for the IVIK V0 local JSON API, used by the 'api' command."""

import http.client
import socket
from typing import Optional, Tuple
from urllib.parse import quote

from ivik.v0.errors import V0Error

# Longer than any store lock wait in normal use; reached only by a stuck server.
RESPONSE_TIMEOUT = 600.0


class OutcomeUnknown(Exception):
    """A request was sent but no complete response arrived."""


class _UnixConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str):
        super().__init__("localhost")
        self._socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            # Connect without a timeout: a non-blocking connect to a Unix
            # socket fails at once when the backlog is full.
            sock.connect(self._socket_path)
        except BaseException:
            sock.close()
            raise
        sock.settimeout(RESPONSE_TIMEOUT)
        self.sock = sock


def read_token(path: str) -> str:
    try:
        with open(path, "rb") as handle:
            token = handle.read().strip().decode("latin-1")
    except OSError:
        raise V0Error(f"cannot read token file: {path}")
    if "\n" in token or "\r" in token:
        raise V0Error(f"cannot read token file: {path}")
    return token


def send_request(
    socket_path: str,
    token: str,
    method: str,
    path: str,
    body: Optional[bytes] = None,
) -> Tuple[int, str]:
    """Send one request and return (HTTP status, response body)."""
    headers = {"Authorization": f"Bearer {token}", "Connection": "close"}
    if body is not None:
        headers["Content-Type"] = "application/json"
    # Escape only what cannot appear in a request line; '%' stays as given.
    target = quote(path, safe="!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~", errors="surrogateescape")
    conn = _UnixConnection(socket_path)
    try:
        try:
            conn.connect()
        except OSError:
            raise V0Error(f"service unavailable: {socket_path}", code="unavailable")
        try:
            try:
                conn.request(method, target, body=body, headers=headers)
            except OSError:
                pass  # The server may have answered before reading everything.
            response = conn.getresponse()
            if response.length is None and not response.chunked:
                raise OutcomeUnknown  # Cannot tell a complete body from a cut one.
            data = response.read()
        except (OSError, http.client.HTTPException):
            raise OutcomeUnknown
        return response.status, data.decode("utf-8", "replace")
    finally:
        conn.close()
