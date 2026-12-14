"""HTTP service and CLI against a live process (reader disabled)."""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def env(tmp_path):
    e = dict(os.environ, PYTHONPATH=REPO, CUDA_VISIBLE_DEVICES="",
             IVIK_ALPHA_CONFIG=str(tmp_path / "none.json"),
             IVIK_ALPHA_DATA_DIR=str(tmp_path / "data"),
             IVIK_ALPHA_TOKEN_FILE=str(tmp_path / "token"),
             IVIK_ALPHA_PORT=str(free_port()),
             IVIK_ALPHA_LOAD_READER="0", IVIK_ALPHA_OTEL_ENABLED="0")
    yield e
    subprocess.run([sys.executable, "-m", "ivik_alpha.cli", "stop"], env=e,
                   capture_output=True)


def cli(env, *args):
    r = subprocess.run([sys.executable, "-m", "ivik_alpha.cli", "--json",
                        *args], env=env, capture_output=True, text=True,
                       timeout=60)
    return r.returncode, (json.loads(r.stdout) if r.stdout.strip() else None)


def http(env, method, path, body=None, token=True):
    req = urllib.request.Request(
        "http://127.0.0.1:%s%s" % (env["IVIK_ALPHA_PORT"], path),
        data=json.dumps(body).encode() if body is not None else None,
        method=method)
    if token:
        req.add_header("Authorization", "Bearer " + open(
            env["IVIK_ALPHA_TOKEN_FILE"]).read().strip())
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_lifecycle_idempotent_and_roundtrip(env):
    code, out = cli(env, "start")
    assert code == 0 and out["result"]["already_running"] is False
    code, out = cli(env, "start")
    assert code == 0 and out["result"]["already_running"] is True
    assert oct(os.stat(env["IVIK_ALPHA_TOKEN_FILE"]).st_mode & 0o777) == "0o600"

    code, out = cli(env, "add", "Marlo lives in Quessel.", "--subject",
                    "Marlo", "--attribute", "home", "--value", "Quessel")
    assert code == 0 and out["result"]["outcome"] == "added"
    mid = out["result"]["id"]
    code, out = cli(env, "query", "--subject", "Marlo", "--attribute", "home")
    assert out["result"]["status"] == "known"
    code, out = cli(env, "query", "Where does Marlo live?", "--mode", "text")
    assert code == 3 and out["error"]["code"] == "reader_not_ready"
    code, out = cli(env, "inspect", mid)
    assert out["result"]["provenance"][0]["origin"] == "explicit"
    code, out = cli(env, "delete", mid)
    assert out["result"]["deleted"] == [mid]
    code, out = cli(env, "inspect", mid)
    assert code == 1 and out["error"]["code"] == "not_found"
    code, out = cli(env, "status")
    assert out["result"]["store"]["tombstones"] == 1
    code, out = cli(env, "doctor")
    assert code == 0 and out["result"]["healthy"]

    code, out = cli(env, "stop")
    assert code == 0 and out["result"]["was_running"] is True
    code, out = cli(env, "stop")
    assert code == 0 and out["result"]["was_running"] is False
    code, out = cli(env, "status")
    assert code == 3 and out["error"]["code"] == "service_down"


def test_persistence_across_restart(env):
    cli(env, "start")
    _, out = cli(env, "add", "Ilsa keeps the lighthouse.")
    cli(env, "stop")
    cli(env, "start")
    _, out2 = cli(env, "list")
    assert [m["id"] for m in out2["result"]["memories"]] == [
        out["result"]["id"]]


def test_auth_and_errors(env):
    cli(env, "start")
    assert http(env, "GET", "/v1/health", token=False)[0] == 200
    code, out = http(env, "GET", "/v1/status", token=False)
    assert code == 401 and out["error"]["code"] == "unauthorized"
    assert http(env, "POST", "/v1/memories", {"text": ""})[0] == 400
    assert http(env, "GET", "/v1/nowhere")[0] == 404
    code, out = http(env, "POST", "/v1/query", {"question": "x",
                                                "mode": "psychic"})
    assert code == 400
    code, out = http(env, "POST", "/v1/query", {"question": "x",
                                                "mode": "neural"})
    assert code == 503 and out["error"]["code"] == "reader_not_ready"


def test_batch_add_reports_each(env):
    cli(env, "start")
    code, out = http(env, "POST", "/v1/memories", {"memories": [
        {"text": "a"}, {"text": ""}, {"text": "a"},
        {"text": "A.", "source": {"ref": "conv2"}}]})
    res = out["result"]["results"]
    assert [r["outcome"] for r in res] == ["added", "rejected", "added",
                                           "merged"]
    assert [r.get("replayed") for r in res] == [False, None, True, False]


def test_refuses_non_loopback(env):
    e = dict(env, IVIK_ALPHA_HOST="0.0.0.0")
    r = subprocess.run([sys.executable, "-m", "ivik_alpha.service"], env=e,
                       capture_output=True, text=True, timeout=30)
    assert r.returncode != 0 and "loopback" in r.stderr


def test_export_jsonl(env, tmp_path):
    cli(env, "start")
    cli(env, "add", "one")
    cli(env, "add", "two")
    out = tmp_path / "x.jsonl"
    code, res = cli(env, "export", "--out", str(out))
    assert code == 0 and res["result"]["records"] == 2
    assert len(out.read_text().splitlines()) == 2
