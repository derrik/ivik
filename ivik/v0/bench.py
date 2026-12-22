"""Reproducible synthetic benchmark for the IVIK V0 local service."""

from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import platform
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

from ivik.v0.client import OutcomeUnknown, read_token, send_request
from ivik.v0.errors import V0Error

MIN_SOURCES = 1
MAX_SOURCES = 10000
MIN_CLIENTS = 1
MAX_CLIENTS = 64
MIN_REQUESTS = 1
MAX_REQUESTS = 100000

_ENTRYPOINT = Path(__file__).resolve().parents[2] / "ivik.py"

_TOPICS = (
    ("telemetry", "latency", "collector", "histogram", "journald"),
    ("storage", "ledger", "revision", "checksum", "snapshot"),
    ("deployment", "systemd", "socket", "restart", "umask"),
    ("retrieval", "segment", "scoring", "ranking", "budget"),
    ("assessment", "coverage", "support", "conflict", "scope"),
    ("backup", "restore", "staging", "integrity", "orphan"),
    ("locking", "ordering", "timeout", "exclusive", "fsync"),
    ("recovery", "tombstone", "pending", "cleanup", "atomic"),
)

_STATUSES = ("active", "verified", "draft", "archived")

_LIMITATIONS = [
    "Synthetic English prose corpus with fixed template structure; real corpora vary in vocabulary, document length and segment counts.",
    "Runs over a local Unix-domain socket on the same host with warm OS page cache after initial writes; no network latency or cold-disk I/O is modelled.",
    "All store reads and writes serialize on a single exclusive directory flock(2), so multi-client throughput reflects lock contention rather than parallel I/O.",
    "The disposable BM25 index is rebuilt in full on the first evidence query after any ledger change; evidence_warm measures steady-state queries without concurrent writes.",
    "Numbers characterize this machine and workload only and are not service-level objectives.",
]


def validate_bench_args(sources: int, clients: int, requests: int) -> None:
    if not isinstance(sources, int) or isinstance(sources, bool) or not (MIN_SOURCES <= sources <= MAX_SOURCES):
        raise V0Error("invalid --sources")
    if not isinstance(clients, int) or isinstance(clients, bool) or not (MIN_CLIENTS <= clients <= MAX_CLIENTS):
        raise V0Error("invalid --clients")
    if not isinstance(requests, int) or isinstance(requests, bool) or not (MIN_REQUESTS <= requests <= MAX_REQUESTS):
        raise V0Error("invalid --requests")


def _memory_bytes() -> int:
    try:
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages > 0 and page_size > 0:
            return int(pages * page_size)
    except (OSError, ValueError, AttributeError):
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    parts = line.split()
                    if len(parts) >= 2:
                        return int(parts[1]) * 1024
    except (OSError, ValueError):
        pass
    return 0


def _hardware_info() -> Dict[str, Any]:
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "cpu_count": os.cpu_count() or 1,
        "memory_bytes": _memory_bytes(),
    }


def _percentile(sorted_values: List[float], pct: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return round(sorted_values[0], 3)
    pos = (len(sorted_values) - 1) * (pct / 100.0)
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return round(sorted_values[lo], 3)
    frac = pos - lo
    val = sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac
    return round(val, 3)


def _summarize(samples_ms: List[float]) -> Dict[str, Any]:
    ordered = sorted(samples_ms)
    return {
        "count": len(ordered),
        "p50_ms": _percentile(ordered, 50.0),
        "p95_ms": _percentile(ordered, 95.0),
        "p99_ms": _percentile(ordered, 99.0),
        "max_ms": round(ordered[-1], 3) if ordered else 0.0,
    }


def _source_text(index: int, revision: int = 1) -> str:
    topic = _TOPICS[index % len(_TOPICS)]
    secondary = _TOPICS[(index * 3 + 1) % len(_TOPICS)]
    status = _STATUSES[(index + revision) % len(_STATUSES)]
    day = (index % 28) + 1
    month = (index % 12) + 1
    return (
        f"# Synthetic Note {index:05d} (rev {revision})\n\n"
        f"Component {topic[0]} tracks {topic[1]} and {topic[2]} behaviour for project-alpha-{index % 17:02d}.\n"
        f"Current status is {status} as of 2026-{month:02d}-{day:02d}, with {topic[3]} and {topic[4]} checks enabled.\n\n"
        f"Secondary notes cover {secondary[0]} {secondary[1]} under {secondary[2]} review.\n"
        f"Operator checklist confirms {secondary[3]} and {secondary[4]} invariants for item-{index:05d}.\n"
    )


def _dir_bytes(path: Path) -> int:
    if not path.exists():
        return 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def _parse_metric(metrics_text: str, metric_name: str) -> float:
    pattern = re.compile(rf"^{re.escape(metric_name)}\s+([0-9eE.+\-]+)$", re.MULTILINE)
    match = pattern.search(metrics_text)
    if not match:
        return 0.0
    try:
        return float(match.group(1))
    except ValueError:
        return 0.0


def _call_json(
    socket_path: str,
    token: str,
    method: str,
    path: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Tuple[int, str, float]:
    body = None
    if payload is not None:
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    started = time.perf_counter()
    status, text = send_request(socket_path, token, method, path, body=body)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    return status, text, elapsed_ms


def _start_isolated_server(
    store_dir: Path, socket_path: str, token_path: str, stderr_path: Path, clients: int
) -> subprocess.Popen:
    env = dict(os.environ)
    env["IVIK_V0_STORE"] = str(store_dir)
    env["IVIK_V0_SOCKET"] = socket_path
    env["IVIK_V0_TOKEN_FILE"] = token_path
    env["IVIK_V0_LOCK_TIMEOUT"] = "120"
    env["IVIK_V0_MAX_CONCURRENCY"] = str(max(8, min(64, clients)))
    env["IVIK_V0_MAX_BODY"] = "1048576"
    env.pop("IVIK_V0_METRICS_FILE", None)

    stderr_handle = open(stderr_path, "wb")
    try:
        proc = subprocess.Popen(
            [sys.executable, str(_ENTRYPOINT), "serve"],
            env=env,
            stdout=subprocess.PIPE,
            stderr=stderr_handle,
            text=True,
        )
    finally:
        stderr_handle.close()
    try:
        ready, _, _ = select.select([proc.stdout], [], [], 15.0)
        if not ready:
            raise V0Error("benchmark server failed to start in time")
        line = proc.stdout.readline() if proc.stdout is not None else ""
        if not line.startswith("SERVING socket="):
            try:
                err = stderr_path.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                err = ""
            raise V0Error(f"benchmark server failed to start: {err or line.strip()}")
    except BaseException:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        if proc.stdout is not None:
            proc.stdout.close()
        raise
    return proc


def _stop_server(proc: subprocess.Popen) -> None:
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
    if proc.stdout is not None:
        proc.stdout.close()
    if proc.stderr is not None:
        proc.stderr.close()


def run_benchmark(
    out_path: str,
    sources: int = 100,
    clients: int = 4,
    requests: int = 200,
) -> Dict[str, Any]:
    """Run the isolated synthetic benchmark and write the JSON report to out_path."""
    validate_bench_args(sources, clients, requests)

    errors = 0
    put_new_ms: List[float] = []
    put_update_ms: List[float] = []
    delete_ms: List[float] = []
    evidence_cold_ms: List[float] = []
    evidence_warm_ms: List[float] = []
    assess_cold_ms: List[float] = []
    assess_warm_ms: List[float] = []
    index_rebuild_ms: List[float] = []

    corpus_bytes = 0
    store_bytes = 0
    index_bytes = 0
    evidence_rps = 0.0
    assess_rps = 0.0

    with tempfile.TemporaryDirectory(prefix="ivik-bench-", dir="/tmp") as tmp_dir:
        root = Path(tmp_dir)
        store_dir = root / "store"
        socket_path = str(root / "sock")
        token_path = str(root / "token")
        stderr_path = root / "server.stderr"

        proc = _start_isolated_server(store_dir, socket_path, token_path, stderr_path, clients)
        try:
            token = read_token(token_path)

            # 1. put_new: ingest N synthetic sources
            for idx in range(sources):
                text = _source_text(idx, revision=1)
                corpus_bytes += len(text.encode("utf-8"))
                payload = {
                    "text": text,
                    "kind": "document",
                    "author": "bench",
                    "observed": "2026-01-01T00:00:00Z",
                }
                try:
                    status, _body, elapsed = _call_json(
                        socket_path, token, "PUT", f"/v1/sources/bench-{idx:05d}", payload
                    )
                    put_new_ms.append(elapsed)
                    if status != 201:
                        errors += 1
                except (V0Error, OutcomeUnknown):
                    errors += 1

            # 2. put_update: revise a subset of sources
            update_count = min(sources, max(1, min(20, sources)))
            for idx in range(update_count):
                text = _source_text(idx, revision=2)
                payload = {
                    "text": text,
                    "kind": "document",
                    "author": "bench",
                    "observed": "2026-02-01T00:00:00Z",
                    "expected_revision": 1,
                }
                try:
                    status, _body, elapsed = _call_json(
                        socket_path, token, "PUT", f"/v1/sources/bench-{idx:05d}", payload
                    )
                    put_update_ms.append(elapsed)
                    if status != 201:
                        errors += 1
                except (V0Error, OutcomeUnknown):
                    errors += 1

            # 3. evidence_cold + index_rebuild: drop index before each cold query
            cold_runs = min(3, requests) if sources <= 1000 else 1
            queries = [
                f"{topic[0]} {topic[1]} {topic[3]}" for topic in _TOPICS
            ]
            for i in range(cold_runs):
                index_dir = store_dir / "index"
                if index_dir.exists():
                    shutil.rmtree(index_dir, ignore_errors=True)
                try:
                    m_status, m_before, _ = _call_json(socket_path, token, "GET", "/v1/metrics")
                    before_sec = _parse_metric(m_before, "ivik_v0_index_build_seconds_total") if m_status == 200 else 0.0
                    status, _body, elapsed = _call_json(
                        socket_path,
                        token,
                        "POST",
                        "/v1/evidence",
                        {"query": queries[i % len(queries)], "limit": 5},
                    )
                    evidence_cold_ms.append(elapsed)
                    if status != 200:
                        errors += 1
                    m_status2, m_after, _ = _call_json(socket_path, token, "GET", "/v1/metrics")
                    after_sec = _parse_metric(m_after, "ivik_v0_index_build_seconds_total") if m_status2 == 200 else before_sec
                    rebuild_delta_ms = max(0.0, (after_sec - before_sec) * 1000.0)
                    index_rebuild_ms.append(rebuild_delta_ms)
                except (V0Error, OutcomeUnknown):
                    errors += 1

            # Capture storage footprint with freshly built index
            store_bytes = _dir_bytes(store_dir)
            index_bytes = _dir_bytes(store_dir / "index")

            # 4. evidence_warm: concurrent queries against warm index
            def _run_evidence(i: int) -> Tuple[bool, float]:
                try:
                    status, _body, elapsed = _call_json(
                        socket_path,
                        token,
                        "POST",
                        "/v1/evidence",
                        {"query": queries[i % len(queries)], "limit": 5},
                    )
                    return (status == 200, elapsed)
                except (V0Error, OutcomeUnknown):
                    return (False, 0.0)

            ev_started = time.perf_counter()
            with ThreadPoolExecutor(max_workers=clients) as pool:
                for ok, elapsed in pool.map(_run_evidence, range(requests)):
                    if ok:
                        evidence_warm_ms.append(elapsed)
                    else:
                        errors += 1
            ev_wall = time.perf_counter() - ev_started
            evidence_rps = round(requests / ev_wall, 2) if ev_wall > 0 else 0.0

            # 5. assess_cold & assess_warm: scoped assessment against active sources
            assessed_sources = [f"bench-{i:05d}" for i in range(min(sources, 2))]
            records = []
            for idx_s, src_id in enumerate(assessed_sources):
                rev = 2 if idx_s < update_count else 1
                records.append(
                    {
                        "id": f"rec-{idx_s + 1}",
                        "subject": "project-alpha-00",
                        "relation": "status",
                        "value": "verified",
                        "modality": "assertion",
                        "source": src_id,
                        "revision": rev,
                    }
                )
            assess_payload = {
                "bundle": {
                    "scope": {
                        "subjects": ["project-alpha-00"],
                        "relations": ["status"],
                    },
                    "coverage": {"complete": True, "missing": []},
                    "records": records,
                },
                "subject": "project-alpha-00",
                "relation": "status",
            }

            for _ in range(cold_runs):
                try:
                    status, _body, elapsed = _call_json(
                        socket_path, token, "POST", "/v1/assess", assess_payload
                    )
                    assess_cold_ms.append(elapsed)
                    if status != 200:
                        errors += 1
                except (V0Error, OutcomeUnknown):
                    errors += 1

            def _run_assess(_i: int) -> Tuple[bool, float]:
                try:
                    status, _body, elapsed = _call_json(
                        socket_path, token, "POST", "/v1/assess", assess_payload
                    )
                    return (status == 200, elapsed)
                except (V0Error, OutcomeUnknown):
                    return (False, 0.0)

            as_started = time.perf_counter()
            with ThreadPoolExecutor(max_workers=clients) as pool:
                for ok, elapsed in pool.map(_run_assess, range(requests)):
                    if ok:
                        assess_warm_ms.append(elapsed)
                    else:
                        errors += 1
            as_wall = time.perf_counter() - as_started
            assess_rps = round(requests / as_wall, 2) if as_wall > 0 else 0.0

            # 6. delete: delete a small subset of sources
            delete_count = min(sources, max(1, min(10, sources)))
            for idx in range(delete_count):
                try:
                    status, _body, elapsed = _call_json(
                        socket_path,
                        token,
                        "DELETE",
                        f"/v1/sources/bench-{idx:05d}",
                        {"observed": "2026-03-01T00:00:00Z"},
                    )
                    delete_ms.append(elapsed)
                    if status != 200:
                        errors += 1
                except (V0Error, OutcomeUnknown):
                    errors += 1
        finally:
            _stop_server(proc)

    report: Dict[str, Any] = {
        "hardware": _hardware_info(),
        "corpus": {
            "sources": sources,
            "bytes": corpus_bytes,
        },
        "workload": {
            "clients": clients,
            "requests": requests,
        },
        "operations": {
            "put_new": _summarize(put_new_ms),
            "put_update": _summarize(put_update_ms),
            "delete": _summarize(delete_ms),
            "evidence_cold": _summarize(evidence_cold_ms),
            "evidence_warm": _summarize(evidence_warm_ms),
            "assess_cold": _summarize(assess_cold_ms),
            "assess_warm": _summarize(assess_warm_ms),
            "index_rebuild": _summarize(index_rebuild_ms),
        },
        "throughput": {
            "evidence_rps": evidence_rps,
            "assess_rps": assess_rps,
        },
        "storage": {
            "store_bytes": store_bytes,
            "index_bytes": index_bytes,
        },
        "errors": errors,
        "limitations": list(_LIMITATIONS),
    }

    try:
        out_file = Path(out_path)
        if out_file.parent and not out_file.parent.exists():
            out_file.parent.mkdir(parents=True, exist_ok=True)
        out_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise V0Error(f"cannot write benchmark report: {out_path}: {exc}")

    return report
