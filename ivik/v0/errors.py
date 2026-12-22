"""Error types for IVIK V0."""

from typing import Optional


class V0Error(Exception):
    """User-facing error raised by IVIK V0 commands and store operations.

    ``code`` is a stable machine-readable category: invalid_request, not_found,
    deleted, conflict, corrupt, incomplete, unknown, busy or unavailable.
    ``public_message`` is the text safe to return to service clients; it differs
    from ``str(error)`` only where the CLI message names a host path.
    """

    def __init__(
        self,
        message: str,
        *,
        code: str = "invalid_request",
        public_message: Optional[str] = None,
    ):
        super().__init__(message)
        self.code = code
        self.public_message = message if public_message is None else public_message
