"""Optional MCP (Model Context Protocol) stdio server for IVIK V0.

Implements newline-delimited JSON-RPC 2.0 over stdin/stdout targeting MCP
revisions 2025-11-25 and 2025-06-18. All knowledge operations go through the
native /v1 HTTP/JSON API on IVIK_V0_SOCKET via ``ivik.v0.mcp_client``.
"""

from dataclasses import dataclass
import io
import json
import math
import os
import re
import signal
import sys
from typing import Any, BinaryIO, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from ivik import __version__
from ivik.v0.errors import V0Error
from ivik.v0.mcp_client import AdapterFailure, NativeResponse, exchange

SUPPORTED_PROTOCOL_VERSIONS = ("2025-11-25", "2025-06-18")
DEFAULT_PROTOCOL_VERSION = "2025-11-25"
SERVER_NAME = "ivik-v0"

DEFAULT_TIMEOUT = 30.0
MIN_TIMEOUT = 0.0
MAX_TIMEOUT = 600.0

DEFAULT_MAX_RESPONSE = 8388608
MIN_MAX_RESPONSE = 1024
MAX_MAX_RESPONSE = 67108864

MAX_LINE_BYTES = 8388608

KNOWN_METHODS = frozenset({"initialize", "ping", "tools/list", "tools/call"})
UNKNOWN_MUTATION_SERVICE_CODES = frozenset({"unknown", "incomplete", "corrupt", "unavailable"})

SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_INT_ENV_RE = re.compile(r"^[0-9]{1,18}$")

INSTRUCTIONS = (
    "IVIK V0 local knowledge adapter over the native V0 API. "
    "Use ivik_evidence_search for unassessed evidence spans (a miss does not establish absence). "
    "Use ivik_assess only with caller-supplied records and justified coverage; "
    "if complete coverage cannot be justified, use ivik_evidence_search instead. "
    "Pass expected_revision on ivik_source_put and retry ambiguous writes with identical arguments."
)


class _Shutdown(BaseException):
    """Raised by SIGTERM/SIGINT handlers to exit promptly and cleanly."""


@dataclass(frozen=True)
class McpConfig:
    allow_delete: bool
    timeout: float
    max_response: int


def load_config(env: Optional[Mapping[str, str]] = None) -> McpConfig:
    """Parse and validate MCP environment variables. Raises V0Error on invalid values."""
    source = os.environ if env is None else env

    raw_delete = source.get("IVIK_MCP_ALLOW_DELETE")
    if raw_delete is None or raw_delete == "" or raw_delete == "0":
        allow_delete = False
    elif raw_delete == "1":
        allow_delete = True
    else:
        raise V0Error(f"invalid IVIK_MCP_ALLOW_DELETE: {raw_delete}")

    raw_timeout = source.get("IVIK_MCP_TIMEOUT")
    if raw_timeout is None:
        timeout = DEFAULT_TIMEOUT
    else:
        if raw_timeout != raw_timeout.strip() or "_" in raw_timeout:
            raise V0Error(f"invalid IVIK_MCP_TIMEOUT: {raw_timeout}")
        try:
            timeout = float(raw_timeout)
        except ValueError:
            raise V0Error(f"invalid IVIK_MCP_TIMEOUT: {raw_timeout}")
        if not math.isfinite(timeout) or not (MIN_TIMEOUT < timeout <= MAX_TIMEOUT):
            raise V0Error(f"invalid IVIK_MCP_TIMEOUT: {raw_timeout}")

    raw_max_resp = source.get("IVIK_MCP_MAX_RESPONSE")
    if raw_max_resp is None:
        max_response = DEFAULT_MAX_RESPONSE
    else:
        if not _INT_ENV_RE.match(raw_max_resp):
            raise V0Error(f"invalid IVIK_MCP_MAX_RESPONSE: {raw_max_resp}")
        max_response = int(raw_max_resp)
        if not (MIN_MAX_RESPONSE <= max_response <= MAX_MAX_RESPONSE):
            raise V0Error(f"invalid IVIK_MCP_MAX_RESPONSE: {raw_max_resp}")

    return McpConfig(
        allow_delete=allow_delete,
        timeout=timeout,
        max_response=max_response,
    )


# --- Result and error envelopes ------------------------------------------


def tool_success(body: Dict[str, Any]) -> Dict[str, Any]:
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": body,
        "isError": False,
    }


def tool_error(
    code: str,
    message: str,
    *,
    origin: str,
    http_status: Optional[int],
    is_mutation: bool = False,
    mutation_outcome: Optional[str] = None,
) -> Dict[str, Any]:
    err: Dict[str, Any] = {
        "code": code,
        "message": message,
        "origin": origin,
        "http_status": http_status,
    }
    if is_mutation:
        if mutation_outcome is None:
            if origin == "adapter":
                mutation_outcome = "unknown" if code == "outcome_unknown" else "not_applied"
            else:
                mutation_outcome = (
                    "unknown" if code in UNKNOWN_MUTATION_SERVICE_CODES else "not_applied"
                )
        err["mutation_outcome"] = mutation_outcome
    body = {"error": err}
    text = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
    return {
        "content": [{"type": "text", "text": text}],
        "structuredContent": body,
        "isError": True,
    }


def map_adapter_failure(failure: AdapterFailure, *, is_mutation: bool = False) -> Dict[str, Any]:
    if failure.kind == "credentials":
        return tool_error(
            "credentials",
            failure.message,
            origin="adapter",
            http_status=None,
            is_mutation=is_mutation,
            mutation_outcome="not_applied",
        )
    if failure.kind == "not_connected":
        return tool_error(
            "unavailable",
            "service unavailable",
            origin="adapter",
            http_status=None,
            is_mutation=is_mutation,
            mutation_outcome="not_applied",
        )
    if is_mutation:
        return tool_error(
            "outcome_unknown",
            "outcome unknown: the change may have been applied; retry with identical arguments",
            origin="adapter",
            http_status=None,
            is_mutation=True,
            mutation_outcome="unknown",
        )
    code_map = {
        "timeout": ("timeout", "no response within the time limit"),
        "no_complete_response": ("unavailable", "no complete response from service"),
        "too_large": ("response_too_large", "response exceeds IVIK_MCP_MAX_RESPONSE"),
        "bad_response": ("bad_response", "invalid response from service"),
    }
    code, msg = code_map.get(failure.kind, ("bad_response", "invalid response from service"))
    return tool_error(code, msg, origin="adapter", http_status=None, is_mutation=False)


def map_native_response(
    resp: NativeResponse,
    *,
    is_mutation: bool = False,
    allow_unready_503: bool = False,
) -> Dict[str, Any]:
    if 200 <= resp.status < 300:
        return tool_success(resp.body)
    if allow_unready_503 and resp.status == 503 and resp.body.get("status") == "unready":
        return tool_success(resp.body)
    err = resp.body.get("error")
    if isinstance(err, dict) and isinstance(err.get("code"), str) and isinstance(err.get("message"), str):
        return tool_error(
            err["code"],
            err["message"],
            origin="service",
            http_status=resp.status,
            is_mutation=is_mutation,
        )
    return map_adapter_failure(
        AdapterFailure("bad_response", "invalid response from service"),
        is_mutation=is_mutation,
    )


# --- Argument validation helpers -----------------------------------------


def _is_str(value: Any) -> bool:
    return isinstance(value, str)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_nonneg_int(value: Any) -> bool:
    return _is_int(value) and value >= 0


def _is_object(value: Any) -> bool:
    return isinstance(value, dict)


@dataclass(frozen=True)
class ArgSpec:
    name: str
    check: Callable[[Any], bool]
    expected: str
    required: bool = False
    is_source_id: bool = False


def validate_arguments(
    arguments: Dict[str, Any],
    specs: Sequence[ArgSpec],
    *,
    is_mutation: bool = False,
) -> Optional[Dict[str, Any]]:
    """Validate tool arguments in spec order. Returns a tool_error dict or None."""
    allowed = {spec.name for spec in specs}
    for key in arguments:
        if key not in allowed:
            return tool_error(
                "invalid_request",
                "unknown argument",
                origin="adapter",
                http_status=None,
                is_mutation=is_mutation,
                mutation_outcome="not_applied",
            )
    for spec in specs:
        if spec.name not in arguments:
            if spec.required:
                return tool_error(
                    "invalid_request",
                    f"missing argument: {spec.name}",
                    origin="adapter",
                    http_status=None,
                    is_mutation=is_mutation,
                    mutation_outcome="not_applied",
                )
            continue
        value = arguments[spec.name]
        if not spec.check(value):
            return tool_error(
                "invalid_request",
                f"argument {spec.name} must be {spec.expected}",
                origin="adapter",
                http_status=None,
                is_mutation=is_mutation,
                mutation_outcome="not_applied",
            )
        if spec.is_source_id and not SOURCE_ID_RE.match(value):
            return tool_error(
                "invalid_request",
                f"invalid source id: {value}",
                origin="adapter",
                http_status=None,
                is_mutation=is_mutation,
                mutation_outcome="not_applied",
            )
    try:
        json.dumps(arguments, ensure_ascii=False).encode("utf-8")
    except (UnicodeEncodeError, ValueError, TypeError):
        return tool_error(
            "invalid_request",
            "arguments must be valid Unicode text",
            origin="adapter",
            http_status=None,
            is_mutation=is_mutation,
            mutation_outcome="not_applied",
        )
    return None


# --- Tool table ----------------------------------------------------------


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: Dict[str, Any]
    annotations: Dict[str, bool]
    is_mutation: bool
    handler: Callable[[Dict[str, Any], McpConfig], Dict[str, Any]]

    def descriptor(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
            "annotations": self.annotations,
        }


def _call_health(arguments: Dict[str, Any], config: McpConfig) -> Dict[str, Any]:
    err = validate_arguments(arguments, (), is_mutation=False)
    if err is not None:
        return err
    result = exchange(
        "GET",
        "/v1/health/ready",
        timeout=config.timeout,
        max_response=config.max_response,
    )
    if isinstance(result, AdapterFailure):
        return map_adapter_failure(result, is_mutation=False)
    return map_native_response(result, is_mutation=False, allow_unready_503=True)


def build_tools(config: McpConfig) -> Dict[str, ToolSpec]:
    tools: List[ToolSpec] = [
        ToolSpec(
            name="ivik_health",
            description="Check readiness and store integrity of the local IVIK V0 service.",
            input_schema={
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
            annotations={
                "readOnlyHint": True,
                "openWorldHint": False,
            },
            is_mutation=False,
            handler=_call_health,
        ),
    ]
    return {tool.name: tool for tool in tools}


# --- JSON-RPC 2.0 server -------------------------------------------------


def _reject_constant(_name: str) -> None:
    raise ValueError("invalid JSON constant")


def _is_valid_id(value: Any) -> bool:
    return isinstance(value, str) or (isinstance(value, int) and not isinstance(value, bool))


def _error_response(req_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": code, "message": message},
    }


def _result_response(req_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": result,
    }


class McpServer:
    def __init__(self, config: McpConfig):
        self.config = config
        self.tools = build_tools(config)
        self.initialized = False

    def handle_line(self, raw_line: bytes, *, oversized: bool = False) -> Optional[Dict[str, Any]]:
        if oversized:
            return _error_response(None, -32600, "Request line too large")
        if not raw_line.strip():
            return None
        try:
            text = raw_line.decode("utf-8")
        except UnicodeDecodeError:
            return _error_response(None, -32700, "Invalid UTF-8")
        try:
            msg = json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            return _error_response(None, -32700, "Parse error")
        return self.handle_message(msg)

    def handle_message(self, msg: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(msg, dict):
            return _error_response(None, -32600, "Invalid Request")

        # Response messages sent by the client never get a reply.
        if "method" not in msg and ("result" in msg or "error" in msg):
            return None

        # Notifications (no id) never get a reply.
        if "id" not in msg:
            return None

        req_id = msg["id"]
        if not _is_valid_id(req_id):
            return _error_response(None, -32600, "Invalid Request")

        if msg.get("jsonrpc") != "2.0":
            return _error_response(req_id, -32600, "Invalid Request")

        method = msg.get("method")
        if not isinstance(method, str):
            return _error_response(req_id, -32600, "Invalid Request")

        if method not in KNOWN_METHODS:
            return _error_response(req_id, -32601, "Method not found")

        if method == "initialize" and self.initialized:
            return _error_response(req_id, -32600, "Server already initialized")

        if method not in ("ping", "initialize") and not self.initialized:
            return _error_response(req_id, -32600, "Server not initialized")

        if "params" not in msg:
            params: Dict[str, Any] = {}
        else:
            raw_params = msg["params"]
            if not isinstance(raw_params, dict):
                return _error_response(req_id, -32602, "Invalid params")
            params = raw_params

        if method == "initialize":
            return self._handle_initialize(req_id, params)
        if method == "ping":
            return _result_response(req_id, {})
        if method == "tools/list":
            return self._handle_tools_list(req_id, params)
        return self._handle_tools_call(req_id, params)

    def _handle_initialize(self, req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        requested = params.get("protocolVersion")
        if not isinstance(requested, str):
            return _error_response(req_id, -32602, "Invalid params")
        version = (
            requested
            if requested in SUPPORTED_PROTOCOL_VERSIONS
            else DEFAULT_PROTOCOL_VERSION
        )
        self.initialized = True
        return _result_response(
            req_id,
            {
                "protocolVersion": version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
                "instructions": INSTRUCTIONS,
            },
        )

    def _handle_tools_list(self, req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        if params.get("cursor") is not None:
            return _error_response(req_id, -32602, "Invalid params")
        return _result_response(
            req_id,
            {"tools": [tool.descriptor() for tool in self.tools.values()]},
        )

    def _handle_tools_call(self, req_id: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        name = params.get("name")
        if not isinstance(name, str):
            return _error_response(req_id, -32602, "Invalid tool name")
        tool = self.tools.get(name)
        if tool is None:
            return _error_response(req_id, -32602, "Unknown tool")
        if "arguments" not in params:
            arguments: Dict[str, Any] = {}
        else:
            raw_args = params["arguments"]
            if not isinstance(raw_args, dict):
                return _error_response(req_id, -32602, "Tool arguments must be an object")
            arguments = raw_args
        try:
            result = tool.handler(arguments, self.config)
        except Exception:
            if tool.is_mutation:
                result = tool_error(
                    "outcome_unknown",
                    "outcome unknown: the change may have been applied; retry with identical arguments",
                    origin="adapter",
                    http_status=None,
                    is_mutation=True,
                    mutation_outcome="unknown",
                )
            else:
                result = tool_error(
                    "bad_response",
                    "invalid response from service",
                    origin="adapter",
                    http_status=None,
                    is_mutation=False,
                )
        return _result_response(req_id, result)


# --- Bounded framing and stdio loop --------------------------------------


def _read_bounded_line(
    stream: BinaryIO,
    max_bytes: int = MAX_LINE_BYTES,
) -> Tuple[Optional[bytes], bool]:
    """Read one LF-terminated line up to ``max_bytes``.

    Returns ``(None, False)`` on EOF, ``(b"", True)`` if the line exceeded
    ``max_bytes`` (after discarding the rest of the line), or
    ``(line_bytes, False)`` otherwise.
    """
    chunk = stream.readline(max_bytes + 2)
    if not chunk:
        return None, False
    if chunk.endswith(b"\n"):
        line = chunk[:-1]
        if line.endswith(b"\r"):
            line = line[:-1]
        if len(line) > max_bytes:
            return b"", True
        return line, False
    if len(chunk) > max_bytes:
        while True:
            discard = stream.readline(65536)
            if not discard or discard.endswith(b"\n"):
                break
        return b"", True
    if chunk.endswith(b"\r"):
        chunk = chunk[:-1]
    return chunk, False


def _write_message(stream: BinaryIO, message: Dict[str, Any]) -> None:
    payload = (
        json.dumps(message, ensure_ascii=True, separators=(",", ":")).encode("ascii")
        + b"\n"
    )
    stream.write(payload)
    stream.flush()


def _silence_stdout_fd() -> None:
    """Redirect stdout fd to /dev/null so interpreter exit never logs BrokenPipeError."""
    try:
        fd = sys.stdout.fileno()
    except (AttributeError, OSError, io.UnsupportedOperation, ValueError):
        return
    try:
        devnull = os.open(os.devnull, os.O_WRONLY)
    except OSError:
        return
    try:
        os.dup2(devnull, fd)
    except OSError:
        pass
    finally:
        os.close(devnull)


def run_mcp(
    stdin: Optional[BinaryIO] = None,
    stdout: Optional[BinaryIO] = None,
    env: Optional[Mapping[str, str]] = None,
) -> int:
    """Validate configuration and run the MCP stdio loop until EOF, signal, or closed stdout."""
    config = load_config(env)
    server = McpServer(config)

    in_stream = sys.stdin.buffer if stdin is None else stdin
    out_stream = sys.stdout.buffer if stdout is None else stdout

    def _on_signal(_signum: int, _frame: Any) -> None:
        raise _Shutdown

    prev_term = signal.signal(signal.SIGTERM, _on_signal)
    prev_int = signal.signal(signal.SIGINT, _on_signal)
    try:
        while True:
            raw_line, oversized = _read_bounded_line(in_stream)
            if raw_line is None:
                break
            response = server.handle_line(raw_line, oversized=oversized)
            if response is not None:
                _write_message(out_stream, response)
    except _Shutdown:
        return 0
    except BrokenPipeError:
        if stdout is None:
            _silence_stdout_fd()
        return 0
    finally:
        signal.signal(signal.SIGTERM, prev_term)
        signal.signal(signal.SIGINT, prev_int)
    return 0
