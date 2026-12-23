"""Unit tests for the IVIK V0 MCP source, evidence, and assessment tools (AC7-AC13)."""

import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import unittest
from typing import Any, Dict, Optional, Tuple


REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IVIK_PY = os.path.join(REPO_ROOT, "ivik.py")


def _clean_env(root: str, **extra: str) -> Dict[str, str]:
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(("IVIK_V0_", "IVIK_MCP_"))
    }
    env.update(
        IVIK_V0_STORE=os.path.join(root, "store"),
        IVIK_V0_SOCKET=os.path.join(root, "socket"),
        IVIK_V0_TOKEN_FILE=os.path.join(root, "token"),
    )
    env.update(extra)
    return env


def _write_token(path: str, value: Optional[str] = None, mode: int = 0o600) -> str:
    token = value if value is not None else secrets.token_hex(32)
    with open(path, "wb") as handle:
        handle.write(token.encode("ascii") + b"\n")
    os.chmod(path, mode)
    return token


def _start_service(env: Dict[str, str]) -> subprocess.Popen:
    proc = subprocess.Popen(
        [sys.executable, IVIK_PY, "serve"],
        cwd=REPO_ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert proc.stdout is not None
    line = proc.stdout.readline()
    if not line.startswith("SERVING "):
        err = proc.stderr.read() if proc.stderr else ""
        proc.terminate()
        proc.wait(timeout=5)
        raise AssertionError(f"serve failed to start: stdout={line!r} stderr={err!r}")
    return proc


def _stop_service(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        proc.wait(timeout=10)
    if proc.stdout:
        proc.stdout.close()
    if proc.stderr:
        proc.stderr.close()


class _McpSession:
    """Helper driving a live ``ivik.py mcp`` subprocess over pipes."""

    def __init__(self, env: Dict[str, str]):
        self.proc = subprocess.Popen(
            [sys.executable, IVIK_PY, "mcp"],
            cwd=REPO_ROOT,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        self._next_id = 1

    def request(self, method: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        req_id = self._next_id
        self._next_id += 1
        msg: Dict[str, Any] = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            msg["params"] = params
        assert self.proc.stdin is not None and self.proc.stdout is not None
        self.proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise AssertionError("unexpected EOF from mcp stdout")
        resp = json.loads(line.decode("ascii"))
        assert resp["id"] == req_id
        return resp

    def initialize(self) -> Dict[str, Any]:
        resp = self.request("initialize", {"protocolVersion": "2025-11-25"})
        assert "result" in resp
        return resp["result"]

    def list_tools(self) -> Dict[str, Any]:
        resp = self.request("tools/list")
        assert "result" in resp
        return resp["result"]

    def call_tool(self, name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        params: Dict[str, Any] = {"name": name}
        if arguments is not None:
            params["arguments"] = arguments
        resp = self.request("tools/call", params)
        assert "result" in resp, f"unexpected JSON-RPC error: {resp}"
        return resp["result"]

    def close(self) -> Tuple[int, bytes]:
        if self.proc.stdin:
            try:
                self.proc.stdin.close()
            except OSError:
                pass
        code = self.proc.wait(timeout=10)
        stderr = self.proc.stderr.read() if self.proc.stderr else b""
        for stream in (self.proc.stdout, self.proc.stderr):
            if stream:
                stream.close()
        return code, stderr


def _native_api(
    env: Dict[str, str],
    method: str,
    path: str,
    data: Optional[Dict[str, Any]] = None,
) -> Tuple[int, Dict[str, Any]]:
    cmd = [sys.executable, IVIK_PY, "api", method, path]
    if data is not None:
        cmd.extend(["--data", json.dumps(data, ensure_ascii=False)])
    proc = subprocess.run(
        cmd,
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    body = json.loads(proc.stdout) if proc.stdout.strip() else {}
    return proc.returncode, body


class TestMcpTools(unittest.TestCase):
    def test_ac7_tools_list_schemas_annotations_and_descriptions(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                listed = mcp.list_tools()
                tools = listed["tools"]
                names = [t["name"] for t in tools]
                self.assertEqual(
                    names,
                    [
                        "ivik_health",
                        "ivik_source_list",
                        "ivik_source_get",
                        "ivik_evidence_search",
                        "ivik_assess",
                        "ivik_source_put",
                    ],
                )
                by_name = {t["name"]: t for t in tools}

                expected_schemas = {
                    "ivik_health": (set(), []),
                    "ivik_source_list": (set(), []),
                    "ivik_source_get": ({"id", "revision", "as_of"}, ["id"]),
                    "ivik_evidence_search": ({"query", "limit", "budget", "as_of", "source"}, ["query"]),
                    "ivik_assess": ({"bundle", "subject", "relation", "as_of"}, ["bundle", "subject", "relation"]),
                    "ivik_source_put": (
                        {"id", "text", "kind", "author", "observed", "effective", "expected_revision"},
                        ["id", "text", "expected_revision"],
                    ),
                }

                for name, (prop_keys, req_keys) in expected_schemas.items():
                    tool = by_name[name]
                    self.assertNotIn("outputSchema", tool)
                    self.assertIsInstance(tool["description"], str)
                    self.assertTrue(tool["description"].strip())
                    schema = tool["inputSchema"]
                    self.assertEqual(schema["type"], "object")
                    self.assertEqual(set(schema["properties"].keys()), prop_keys)
                    self.assertEqual(schema["required"], req_keys)
                    self.assertIs(schema["additionalProperties"], False)

                # Annotations
                for read_tool in (
                    "ivik_health",
                    "ivik_source_list",
                    "ivik_source_get",
                    "ivik_evidence_search",
                    "ivik_assess",
                ):
                    ann = by_name[read_tool]["annotations"]
                    self.assertIs(ann["readOnlyHint"], True)
                    self.assertIs(ann["openWorldHint"], False)

                put_ann = by_name["ivik_source_put"]["annotations"]
                self.assertEqual(
                    put_ann,
                    {
                        "readOnlyHint": False,
                        "destructiveHint": False,
                        "idempotentHint": True,
                        "openWorldHint": False,
                    },
                )

                # Required description phrases
                search_desc = by_name["ivik_evidence_search"]["description"].lower()
                self.assertIn("unassessed", search_desc)
                self.assertIn("does not establish absence", search_desc)

                assess_desc = by_name["ivik_assess"]["description"]
                self.assertIn("coverage", assess_desc.lower())
                self.assertIn("ivik_evidence_search", assess_desc)

                put_desc = by_name["ivik_source_put"]["description"]
                self.assertIn("expected_revision", put_desc)
                self.assertIn("identical", put_desc.lower())

                # Nested bundle schema for ivik_assess
                bundle_schema = by_name["ivik_assess"]["inputSchema"]["properties"]["bundle"]
                self.assertEqual(bundle_schema["type"], "object")
                self.assertEqual(set(bundle_schema["properties"].keys()), {"scope", "coverage", "records"})
                self.assertEqual(bundle_schema["required"], ["scope", "coverage", "records"])
                self.assertIs(bundle_schema["additionalProperties"], False)
                rec_props = bundle_schema["properties"]["records"]["items"]["properties"]
                self.assertEqual(
                    rec_props["modality"]["enum"],
                    ["assertion", "denial", "proposal", "hedge", "attribution"],
                )
            finally:
                code, stderr = mcp.close()
                self.assertEqual((code, stderr), (0, b""))

    def test_ac8_ac9_source_put_get_and_list_parity(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # AC8: put rev 1 with expected_revision 0
                text_v1 = "Line 1: café naïve résumé\nLine 2: 東京 🚀"
                r1 = mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "doc.alpha-1",
                        "text": text_v1,
                        "kind": "document",
                        "author": "alice",
                        "observed": "2026-01-10T12:00:00Z",
                        "effective": "2026-01-10",
                        "expected_revision": 0,
                    },
                )
                self.assertFalse(r1["isError"])
                self.assertEqual(r1["structuredContent"]["result"], "stored")
                self.assertEqual(r1["structuredContent"]["revision"], 1)
                self.assertEqual(json.loads(r1["content"][0]["text"]), r1["structuredContent"])

                # AC8: put rev 2 with expected_revision 1
                text_v2 = "Updated line 1: über\nUpdated line 2: launch 2026-05-01"
                put2_args = {
                    "id": "doc.alpha-1",
                    "text": text_v2,
                    "kind": "document",
                    "author": "bob",
                    "observed": "2026-02-20T15:30:00Z",
                    "effective": "2026-02-20",
                    "expected_revision": 1,
                }
                r2 = mcp.call_tool("ivik_source_put", put2_args)
                self.assertFalse(r2["isError"])
                self.assertEqual(r2["structuredContent"]["result"], "stored")
                self.assertEqual(r2["structuredContent"]["revision"], 2)

                # AC8: repeating second call unchanged returns 'unchanged', revision 2
                r2_repeat = mcp.call_tool("ivik_source_put", put2_args)
                self.assertFalse(r2_repeat["isError"])
                self.assertEqual(r2_repeat["structuredContent"]["result"], "unchanged")
                self.assertEqual(r2_repeat["structuredContent"]["revision"], 2)

                # AC8: native API shows exact text, kind, author, observed, effective
                rc, native_latest = _native_api(env, "GET", "/v1/sources/doc.alpha-1")
                self.assertEqual(rc, 0)
                self.assertEqual(native_latest["text"], text_v2)
                self.assertEqual(native_latest["kind"], "document")
                self.assertEqual(native_latest["author"], "bob")
                self.assertEqual(native_latest["observed"], "2026-02-20T15:30:00Z")
                self.assertEqual(native_latest["effective"], "2026-02-20")

                # AC9: ivik_source_get without options returns latest and equals native GET
                get_latest = mcp.call_tool("ivik_source_get", {"id": "doc.alpha-1"})
                self.assertFalse(get_latest["isError"])
                self.assertEqual(get_latest["structuredContent"], native_latest)
                self.assertEqual(json.loads(get_latest["content"][0]["text"]), native_latest)

                # AC9: revision=1 returns old text with its own sha256, observed, author
                rc, native_rev1 = _native_api(env, "GET", "/v1/sources/doc.alpha-1?revision=1")
                self.assertEqual(rc, 0)
                get_rev1 = mcp.call_tool("ivik_source_get", {"id": "doc.alpha-1", "revision": 1})
                self.assertFalse(get_rev1["isError"])
                self.assertEqual(get_rev1["structuredContent"], native_rev1)
                self.assertEqual(json.loads(get_rev1["content"][0]["text"]), native_rev1)
                self.assertEqual(get_rev1["structuredContent"]["text"], text_v1)
                self.assertEqual(get_rev1["structuredContent"]["author"], "alice")
                self.assertEqual(get_rev1["structuredContent"]["observed"], "2026-01-10T12:00:00Z")
                self.assertNotEqual(
                    get_rev1["structuredContent"]["sha256"],
                    get_latest["structuredContent"]["sha256"],
                )

                # AC9: as_of between the two observed times returns rev 1
                as_of_mid = "2026-02-01T00:00:00Z"
                rc, native_as_of = _native_api(
                    env, "GET", f"/v1/sources/doc.alpha-1?as_of={as_of_mid}"
                )
                self.assertEqual(rc, 0)
                get_as_of = mcp.call_tool(
                    "ivik_source_get", {"id": "doc.alpha-1", "as_of": as_of_mid}
                )
                self.assertFalse(get_as_of["isError"])
                self.assertEqual(get_as_of["structuredContent"], native_as_of)
                self.assertEqual(json.loads(get_as_of["content"][0]["text"]), native_as_of)
                self.assertEqual(get_as_of["structuredContent"]["revision"], 1)

                # AC9: ivik_source_list equals native GET /v1/sources
                rc, native_list = _native_api(env, "GET", "/v1/sources")
                self.assertEqual(rc, 0)
                mcp_list = mcp.call_tool("ivik_source_list", {})
                self.assertFalse(mcp_list["isError"])
                self.assertEqual(mcp_list["structuredContent"], native_list)
                self.assertEqual(json.loads(mcp_list["content"][0]["text"]), native_list)
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_utf8_body_not_inflated_by_ascii_escaping(self):
        """Non-ASCII text sent as UTF-8 JSON fits under IVIK_V0_MAX_BODY where \\uXXXX would not."""
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            # 100 Japanese chars = 300 UTF-8 bytes, but 600 bytes if ASCII-escaped (\uXXXX).
            # With max_body=400, UTF-8 JSON succeeds while ASCII-escaped JSON would fail 413.
            env = _clean_env(root, IVIK_V0_MAX_BODY="400")
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                text = "あ" * 100
                res = mcp.call_tool(
                    "ivik_source_put",
                    {"id": "utf8doc", "text": text, "expected_revision": 0},
                )
                self.assertFalse(res["isError"], res)
                self.assertEqual(res["structuredContent"]["result"], "stored")
                got = mcp.call_tool("ivik_source_get", {"id": "utf8doc"})
                self.assertFalse(got["isError"])
                self.assertEqual(got["structuredContent"]["text"], text)
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac10_evidence_search_parity_truncation_and_empty(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "s1",
                        "text": "Header line\nThe launch date is 2026-03-01.\nFooter line\n",
                        "observed": "2026-01-01T00:00:00Z",
                        "expected_revision": 0,
                    },
                )
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "s1",
                        "text": "Header line\nThe launch date is 2026-04-01.\nMore launch details here.\n",
                        "observed": "2026-02-01T00:00:00Z",
                        "expected_revision": 1,
                    },
                )
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "s2",
                        "text": "Another document about launch schedule and milestones.\n" + ("padding " * 40),
                        "observed": "2026-02-05T00:00:00Z",
                        "expected_revision": 0,
                    },
                )

                # Full options parity including as_of and source
                for args in (
                    {"query": "launch date", "limit": 5, "budget": 2000},
                    {
                        "query": "launch date",
                        "limit": 5,
                        "budget": 2000,
                        "as_of": "2026-01-15T00:00:00Z",
                        "source": "s1",
                    },
                    # Small budget triggering truncation
                    {"query": "launch", "limit": 10, "budget": 100},
                ):
                    with self.subTest(args=args):
                        rc, native = _native_api(env, "POST", "/v1/evidence", args)
                        self.assertEqual(rc, 0)
                        res = mcp.call_tool("ivik_evidence_search", args)
                        self.assertFalse(res["isError"])
                        self.assertEqual(res["structuredContent"], native)
                        self.assertEqual(json.loads(res["content"][0]["text"]), native)

                # Verify truncation was actually set for budget=100
                trunc_res = mcp.call_tool("ivik_evidence_search", {"query": "launch", "limit": 10, "budget": 100})
                self.assertFalse(trunc_res["isError"])
                self.assertNotEqual(trunc_res["structuredContent"]["truncated"], "none")

                # Query matching nothing -> isError false, status 'unassessed', empty hits
                empty_res = mcp.call_tool("ivik_evidence_search", {"query": "zzzznonexistentterm"})
                self.assertFalse(empty_res["isError"])
                self.assertEqual(empty_res["structuredContent"]["status"], "unassessed")
                self.assertEqual(empty_res["structuredContent"]["hits"], [])
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac11_ac12_assess_all_statuses_and_coverage_reasons(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "rel",
                        "text": "Launch date is 2026-03-01.",
                        "observed": "2026-01-01T00:00:00Z",
                        "expected_revision": 0,
                    },
                )
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "rel",
                        "text": "Launch date is 2026-04-01.",
                        "observed": "2026-02-01T00:00:00Z",
                        "expected_revision": 1,
                    },
                )
                mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "alt",
                        "text": "Launch date is 2026-05-01.",
                        "observed": "2026-02-02T00:00:00Z",
                        "expected_revision": 0,
                    },
                )

                scope = {"subjects": ["launch"], "relations": ["date"]}
                complete_cov = {"complete": True, "missing": []}

                # AC11: supported, conflict, unconfirmed, unknown
                bundles = {
                    "supported": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [
                            {
                                "id": "r1",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-04-01",
                                "modality": "assertion",
                                "source": "rel",
                                "revision": 2,
                            }
                        ],
                    },
                    "conflict": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [
                            {
                                "id": "r1",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-04-01",
                                "modality": "assertion",
                                "source": "rel",
                                "revision": 2,
                            },
                            {
                                "id": "r2",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-05-01",
                                "modality": "assertion",
                                "source": "alt",
                                "revision": 1,
                            },
                        ],
                    },
                    "unconfirmed": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [
                            {
                                "id": "r1",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-04-01",
                                "modality": "proposal",
                                "source": "rel",
                                "revision": 2,
                            }
                        ],
                    },
                    "unknown": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [],
                    },
                }

                seen_statuses = set()
                for expected_status, bundle in bundles.items():
                    with self.subTest(status=expected_status):
                        args = {"bundle": bundle, "subject": "launch", "relation": "date"}
                        rc, native = _native_api(env, "POST", "/v1/assess", args)
                        self.assertEqual(rc, 0)
                        res = mcp.call_tool("ivik_assess", args)
                        self.assertFalse(res["isError"])
                        self.assertEqual(res["structuredContent"], native)
                        self.assertEqual(json.loads(res["content"][0]["text"]), native)
                        self.assertEqual(res["structuredContent"]["status"], expected_status)
                        seen_statuses.add(res["structuredContent"]["status"])
                        if expected_status == "supported":
                            self.assertIsNotNone(res["structuredContent"]["value"])
                        else:
                            self.assertIsNone(res["structuredContent"]["value"])
                self.assertEqual(len(seen_statuses), 4)

                # AC12: outside-scope
                outside_args = {
                    "bundle": {"scope": scope, "coverage": complete_cov, "records": []},
                    "subject": "other",
                    "relation": "date",
                }
                rc, native_out = _native_api(env, "POST", "/v1/assess", outside_args)
                self.assertEqual(rc, 0)
                res_out = mcp.call_tool("ivik_assess", outside_args)
                self.assertFalse(res_out["isError"])
                self.assertEqual(res_out["structuredContent"], native_out)
                self.assertEqual(res_out["structuredContent"]["status"], "unassessed")
                self.assertEqual(res_out["structuredContent"]["reason"]["code"], "outside-scope")

                # AC12: coverage-incomplete (missing items kept)
                incomp_args = {
                    "bundle": {
                        "scope": scope,
                        "coverage": {"complete": False, "missing": ["notes-2026", "slack"]},
                        "records": [],
                    },
                    "subject": "launch",
                    "relation": "date",
                }
                rc, native_inc = _native_api(env, "POST", "/v1/assess", incomp_args)
                self.assertEqual(rc, 0)
                res_inc = mcp.call_tool("ivik_assess", incomp_args)
                self.assertFalse(res_inc["isError"])
                self.assertEqual(res_inc["structuredContent"], native_inc)
                self.assertEqual(res_inc["structuredContent"]["status"], "unassessed")
                self.assertEqual(res_inc["structuredContent"]["reason"]["code"], "coverage-incomplete")
                self.assertEqual(
                    res_inc["structuredContent"]["reason"]["missing"],
                    ["notes-2026", "slack"],
                )

                # AC12: coverage-invalid listing missing-source and stale-revision record ids
                invalid_cov_args = {
                    "bundle": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [
                            {
                                "id": "r_stale",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-03-01",
                                "modality": "assertion",
                                "source": "rel",
                                "revision": 1,
                            },
                            {
                                "id": "r_missing",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-06-01",
                                "modality": "assertion",
                                "source": "ghost",
                                "revision": 1,
                            },
                        ],
                    },
                    "subject": "launch",
                    "relation": "date",
                }
                rc, native_inv = _native_api(env, "POST", "/v1/assess", invalid_cov_args)
                self.assertEqual(rc, 0)
                res_inv = mcp.call_tool("ivik_assess", invalid_cov_args)
                self.assertFalse(res_inv["isError"])
                self.assertEqual(res_inv["structuredContent"], native_inv)
                self.assertEqual(res_inv["structuredContent"]["status"], "unassessed")
                self.assertEqual(res_inv["structuredContent"]["reason"]["code"], "coverage-invalid")
                self.assertEqual(
                    res_inv["structuredContent"]["reason"]["missing_source"], ["r_missing"]
                )
                self.assertEqual(
                    res_inv["structuredContent"]["reason"]["stale_revision"], ["r_stale"]
                )

                # AC12: replacement coverage -> supported with stale record still shown as excluded
                replaced_args = {
                    "bundle": {
                        "scope": scope,
                        "coverage": complete_cov,
                        "records": [
                            {
                                "id": "r_old",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-03-01",
                                "modality": "assertion",
                                "source": "rel",
                                "revision": 1,
                            },
                            {
                                "id": "r_new",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-04-01",
                                "modality": "assertion",
                                "source": "rel",
                                "revision": 2,
                                "supersedes": ["r_old"],
                            },
                        ],
                    },
                    "subject": "launch",
                    "relation": "date",
                }
                rc, native_rep = _native_api(env, "POST", "/v1/assess", replaced_args)
                self.assertEqual(rc, 0)
                res_rep = mcp.call_tool("ivik_assess", replaced_args)
                self.assertFalse(res_rep["isError"])
                self.assertEqual(res_rep["structuredContent"], native_rep)
                self.assertEqual(res_rep["structuredContent"]["status"], "supported")
                self.assertEqual(res_rep["structuredContent"]["value"], "2026-04-01")
                by_rec = {r["id"]: r for r in res_rep["structuredContent"]["records"]}
                self.assertEqual(by_rec["r_old"]["decision"], "excluded")
                self.assertEqual(by_rec["r_old"]["reason"], "stale-revision")
                self.assertEqual(by_rec["r_new"]["decision"], "support")
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_ac13_native_error_relay(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # 1. get of unknown id -> not_found / 404, origin service
                r_404 = mcp.call_tool("ivik_source_get", {"id": "does-not-exist"})
                self.assertTrue(r_404["isError"])
                err_404 = r_404["structuredContent"]["error"]
                self.assertEqual(err_404["code"], "not_found")
                self.assertEqual(err_404["origin"], "service")
                self.assertEqual(err_404["http_status"], 404)
                self.assertNotIn("mutation_outcome", err_404)
                self.assertEqual(json.loads(r_404["content"][0]["text"]), r_404["structuredContent"])

                # 2. put with stale expected_revision and new text -> conflict / 409,
                #    'revision conflict: <id> latest <L>', mutation_outcome 'not_applied', no new rev
                r_p1 = mcp.call_tool(
                    "ivik_source_put",
                    {"id": "s1", "text": "v1", "expected_revision": 0},
                )
                self.assertFalse(r_p1["isError"])
                r_p2 = mcp.call_tool(
                    "ivik_source_put",
                    {"id": "s1", "text": "v2", "expected_revision": 1},
                )
                self.assertFalse(r_p2["isError"])

                r_409 = mcp.call_tool(
                    "ivik_source_put",
                    {"id": "s1", "text": "v3-stale", "expected_revision": 1},
                )
                self.assertTrue(r_409["isError"])
                self.assertEqual(
                    r_409["structuredContent"]["error"],
                    {
                        "code": "conflict",
                        "message": "revision conflict: s1 latest 2",
                        "origin": "service",
                        "http_status": 409,
                        "mutation_outcome": "not_applied",
                    },
                )
                # Confirm no new revision was added
                got = mcp.call_tool("ivik_source_get", {"id": "s1"})
                self.assertEqual(got["structuredContent"]["revision"], 2)
                self.assertEqual(got["structuredContent"]["text"], "v2")

                # 3. evidence limit of 51 -> invalid_request / 400 with native message
                rc, native_ev_err = _native_api(
                    env, "POST", "/v1/evidence", {"query": "v2", "limit": 51}
                )
                self.assertNotEqual(rc, 0)
                r_ev = mcp.call_tool("ivik_evidence_search", {"query": "v2", "limit": 51})
                self.assertTrue(r_ev["isError"])
                self.assertEqual(
                    r_ev["structuredContent"]["error"],
                    {
                        "code": "invalid_request",
                        "message": native_ev_err["error"]["message"],
                        "origin": "service",
                        "http_status": 400,
                    },
                )

                # 4. assess bundle with invalid modality -> invalid_request / 400 with native message
                bad_bundle_args = {
                    "bundle": {
                        "scope": {"subjects": ["launch"], "relations": ["date"]},
                        "coverage": {"complete": True, "missing": []},
                        "records": [
                            {
                                "id": "r1",
                                "subject": "launch",
                                "relation": "date",
                                "value": "2026-03-01",
                                "modality": "rumor",
                                "source": "s1",
                                "revision": 1,
                            }
                        ],
                    },
                    "subject": "launch",
                    "relation": "date",
                }
                rc, native_ass_err = _native_api(env, "POST", "/v1/assess", bad_bundle_args)
                self.assertNotEqual(rc, 0)
                r_ass = mcp.call_tool("ivik_assess", bad_bundle_args)
                self.assertTrue(r_ass["isError"])
                self.assertEqual(
                    r_ass["structuredContent"]["error"],
                    {
                        "code": "invalid_request",
                        "message": native_ass_err["error"]["message"],
                        "origin": "service",
                        "http_status": 400,
                    },
                )
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))

    def test_put_retry_guidance_and_spec_annotations(self):
        expected_put_desc = (
            "Store a new source or append a revision to an existing source. "
            "expected_revision is required: 0 for creation, or the current latest revision of an existing source. "
            "The write applies only while the source is still at that revision, so an identical retry never appends "
            "over a newer revision: it stores the text if nothing was written since, returns unchanged if that write "
            "is already the latest revision, or fails with conflict. "
            "A conflict means this attempt was not applied; it does not prove that an earlier attempt with an unknown "
            "outcome never committed. "
            "After a conflict, inspect the source with ivik_source_get and reconcile before deciding whether a new "
            "write with a new expected_revision is appropriate. "
            "The adapter never looks up expected_revision, changes arguments or retries."
        )
        expected_rev_desc = (
            "Required precondition: 0 for creation, or the current latest revision of an existing source. "
            "Keep it unchanged when retrying the same write."
        )
        expected_instructions_suffix = (
            "Every ivik_source_put call requires expected_revision (0 for creation, or the current latest revision). "
            "If its outcome is unknown, an identical retry with the same expected_revision never appends over a newer "
            "revision; it may still fail with conflict. "
            "A conflict rejects only the current attempt and does not prove that an earlier attempt never committed: "
            "inspect the source with ivik_source_get and reconcile before deciding whether a new write with a new "
            "expected_revision is appropriate."
        )
        forbidden_phrases = (
            "strongly prefer",
            "strongly recommended",
            "was omitted",
            "was supplied",
            "without expected_revision",
        )
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            mcp = _McpSession(env)
            try:
                init = mcp.initialize()
                instructions = init["instructions"]
                self.assertIn("a miss does not establish absence", instructions)
                self.assertIn("use ivik_evidence_search instead", instructions)
                self.assertTrue(
                    instructions.endswith(
                        "use ivik_evidence_search instead. " + expected_instructions_suffix
                    ),
                    instructions,
                )

                listed = mcp.list_tools()
                by_name = {t["name"]: t for t in listed["tools"]}
                put_tool = by_name["ivik_source_put"]

                self.assertEqual(
                    put_tool["inputSchema"]["required"], ["id", "text", "expected_revision"]
                )
                self.assertEqual(
                    put_tool["annotations"],
                    {
                        "readOnlyHint": False,
                        "destructiveHint": False,
                        "idempotentHint": True,
                        "openWorldHint": False,
                    },
                )

                # Tool and parameter descriptions match the conditional-precondition contract.
                self.assertEqual(put_tool["description"], expected_put_desc)
                rev_prop = put_tool["inputSchema"]["properties"]["expected_revision"]
                self.assertEqual(rev_prop["type"], "integer")
                self.assertEqual(rev_prop["minimum"], 0)
                self.assertEqual(rev_prop["description"], expected_rev_desc)

                descriptor_lower = json.dumps(put_tool).lower()
                instructions_lower = instructions.lower()
                for phrase in forbidden_phrases:
                    self.assertNotIn(phrase, instructions_lower)
                    self.assertNotIn(phrase, descriptor_lower)
            finally:
                code, stderr = mcp.close()
                self.assertEqual((code, stderr), (0, b""))

    def test_put_intervening_writer_with_and_without_expected_revision(self):
        with tempfile.TemporaryDirectory(dir="/tmp") as root:
            env = _clean_env(root)
            _write_token(env["IVIK_V0_TOKEN_FILE"])
            svc = _start_service(env)
            mcp = _McpSession(env)
            try:
                mcp.initialize()

                # Seed revision 1.
                r1 = mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "doc",
                        "text": "initial",
                        "observed": "2026-01-01T00:00:00Z",
                        "expected_revision": 0,
                    },
                )
                self.assertFalse(r1["isError"])
                self.assertEqual(r1["structuredContent"]["revision"], 1)

                # Writer A writes revision 2 with expected_revision=1.
                writer_a_args = {
                    "id": "doc",
                    "text": "writer-a content",
                    "observed": "2026-01-02T00:00:00Z",
                    "expected_revision": 1,
                }
                r2 = mcp.call_tool("ivik_source_put", writer_a_args)
                self.assertFalse(r2["isError"])
                self.assertEqual(r2["structuredContent"]["result"], "stored")
                self.assertEqual(r2["structuredContent"]["revision"], 2)

                # Intervening writer B writes revision 3 with expected_revision=2.
                writer_b_args = {
                    "id": "doc",
                    "text": "writer-b newer content",
                    "observed": "2026-01-03T00:00:00Z",
                    "expected_revision": 2,
                }
                r3 = mcp.call_tool("ivik_source_put", writer_b_args)
                self.assertFalse(r3["isError"])
                self.assertEqual(r3["structuredContent"]["result"], "stored")
                self.assertEqual(r3["structuredContent"]["revision"], 3)

                # 1. With expected_revision supplied: retrying Writer A's identical call safely conflicts
                #    instead of appending stale content over Writer B.
                r_a_retry = mcp.call_tool("ivik_source_put", writer_a_args)
                self.assertTrue(r_a_retry["isError"])
                self.assertEqual(
                    r_a_retry["structuredContent"]["error"],
                    {
                        "code": "conflict",
                        "message": "revision conflict: doc latest 3",
                        "origin": "service",
                        "http_status": 409,
                        "mutation_outcome": "not_applied",
                    },
                )

                #    And retrying Writer B's latest write with identical arguments + expected_revision=2
                #    preserves safe idempotent retry ('unchanged', revision 3).
                r_b_retry = mcp.call_tool("ivik_source_put", writer_b_args)
                self.assertFalse(r_b_retry["isError"])
                self.assertEqual(r_b_retry["structuredContent"]["result"], "unchanged")
                self.assertEqual(r_b_retry["structuredContent"]["revision"], 3)

                got_before = mcp.call_tool("ivik_source_get", {"id": "doc"})
                self.assertFalse(got_before["isError"])
                self.assertEqual(got_before["structuredContent"]["revision"], 3)
                self.assertEqual(got_before["structuredContent"]["text"], "writer-b newer content")

                # 2. Without expected_revision: repeating Writer A's content is rejected before any
                #    native request, so it cannot append stale content over Writer B.
                r_omitted = mcp.call_tool(
                    "ivik_source_put",
                    {
                        "id": "doc",
                        "text": "writer-a content",
                        "observed": "2026-01-04T00:00:00Z",
                    },
                )
                self.assertTrue(r_omitted["isError"])
                self.assertEqual(
                    r_omitted["structuredContent"]["error"],
                    {
                        "code": "invalid_request",
                        "message": "missing argument: expected_revision",
                        "origin": "adapter",
                        "http_status": None,
                        "mutation_outcome": "not_applied",
                    },
                )

                got_after = mcp.call_tool("ivik_source_get", {"id": "doc"})
                self.assertFalse(got_after["isError"])
                self.assertEqual(got_after["structuredContent"], got_before["structuredContent"])
            finally:
                code, stderr = mcp.close()
                _stop_service(svc)
                self.assertEqual((code, stderr), (0, b""))


if __name__ == "__main__":
    unittest.main()
