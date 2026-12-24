"""Jobs that run beside the V0 service: a daily snapshot, and metrics for the local collector.

Both report names, counts and ages only, never a token or stored text. deploy/ has their units.
"""

from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import time
import urllib.error
import urllib.parse
import urllib.request

from ivik.v0.backup import backup_store
from ivik.v0.errors import V0Error
from ivik.v0.mcp_client import exchange
from ivik.v0.store import SourceStore

KEEP_DAYS = 7
MIN_FREE = 2 * 1024**3
METRICS_MAX_AGE = 300  # seconds
SNAPSHOT = re.compile(r"ivik-v0-(\d{8})T\d{6}Z")
TOOL = "ivik/v0"
TOOLS = (TOOL, "workbench/ivik-v0")  # the second made the snapshots before 2026-12-24

# The only metrics that leave the service, each with the only labels it may carry.
ALLOWED = {
    "ivik_v0_requests_total": {"route", "outcome"},
    "ivik_v0_request_duration_seconds": {"route"},
    "ivik_v0_in_flight_requests": set(),
    "ivik_v0_store_healthy": set(),
    "ivik_v0_recovery_seconds": set(),
    "ivik_v0_index_builds_total": set(),
    "ivik_v0_index_build_seconds_total": set(),
}
SAMPLE = re.compile(r"([a-zA-Z_:][\w:]*)(?:\{(.*)\})? (\S+)(?: \d+)?")
LABEL = re.compile(r'(\w+)="((?:[^"\\]|\\.)*)"')


# -- snapshots ----------------------------------------------------------------

def backups_dir() -> Path:
    return Path(os.environ.get("IVIK_V0_BACKUPS") or Path.home() / ".local/share/ivik-v0-backups")


def snapshots(directory: Path) -> list:
    """Complete snapshots made here, oldest first. Anything else in the directory is not ours."""
    found = []
    for d in sorted(directory.iterdir()) if directory.is_dir() else ():
        if SNAPSHOT.fullmatch(d.name) and d.is_dir() and not d.is_symlink():
            try:
                tool = json.loads((d / "manifest.json").read_text()).get("tool")
            except (OSError, ValueError, AttributeError):
                continue
            if tool in TOOLS:
                found.append(d)
    return found


def expired(names) -> list:
    """All but the newest snapshot of each of the KEEP_DAYS most recent days that have one."""
    newest = {}
    for name in sorted(names):
        newest[SNAPSHOT.fullmatch(name)[1]] = name
    keep = {newest[day] for day in sorted(newest)[-KEEP_DAYS:]}
    return [n for n in sorted(names) if n not in keep]


def _files(directory: Path) -> list:
    return sorted(f for f in directory.rglob("*") if f.is_file() and not f.is_symlink())


def snapshot() -> str:
    """Back up the store, then drop snapshots that have expired. Returns one line of counts."""
    directory, store = backups_dir(), SourceStore()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    with (directory / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise V0Error("another snapshot is running") from None
        size = sum(f.stat().st_size for f in _files(store.root))
        if shutil.disk_usage(directory).free < MIN_FREE + 3 * size:
            raise V0Error("not enough free space for a snapshot")
        # Names go down to the second, and a small store is copied faster than that.
        while (directory / (name := datetime.now(timezone.utc).strftime("ivik-v0-%Y%m%dT%H%M%SZ"))).exists():
            time.sleep(0.05)
        partial = directory / f".partial-{name}"
        partial.mkdir(mode=0o700)
        try:
            summary = backup_store(store, str(partial / "snapshot"))
            (partial / "manifest.json").write_text(json.dumps({"tool": TOOL, "commit": release(), "files": {
                str(f.relative_to(partial)): hashlib.sha256(f.read_bytes()).hexdigest()
                for f in _files(partial)}}, indent=1))
            partial.rename(directory / name)
        finally:
            shutil.rmtree(partial, ignore_errors=True)
        old = expired([d.name for d in snapshots(directory)])
        for d in old:
            shutil.rmtree(directory / d)
    return "SNAPSHOT %s sources=%d revisions=%d deleted=%d expired=%d" % (
        name, summary.sources, summary.revisions, summary.deleted, len(old))


def release() -> str:
    """The commit this code was deployed from; scripts/deploy.sh writes it."""
    try:
        return (Path(__file__).resolve().parents[2] / "COMMIT").read_text().strip()
    except OSError:
        return "unknown"


# -- metrics ------------------------------------------------------------------

def _family(name: str, types: dict) -> str:
    for suffix in ("_bucket", "_sum", "_count"):
        base = name.removesuffix(suffix)
        if base != name and types.get(base) == "histogram":
            return base
    return name


def to_otlp(text: str, now_ns: int) -> tuple:
    """(OTLP metrics, families held back) from the Prometheus text format. A family with an unknown
    label is held back whole: dropping the label would merge its series."""
    types, points, held = {}, {}, set()
    for line in text.splitlines():
        if line.startswith("# TYPE "):
            _, _, name, kind = line.split(None, 3)
            types[name] = kind.strip()
            continue
        match = SAMPLE.fullmatch(line)
        if line.startswith("#") or not match:
            continue
        name, labels, value = match[1], dict(LABEL.findall(match[2] or "")), float(match[3])
        family = _family(name, types)
        kind = types.get(family, "gauge")
        if not labels.keys() - {"le"} <= ALLOWED.get(family, set()) or family not in ALLOWED:
            held.add(family)
            continue
        le = labels.pop("le", None) if kind == "histogram" else None
        key = tuple(sorted(labels.items()))
        if kind == "histogram":
            h = points.setdefault(family, {}).setdefault(key, {"buckets": {}, "sum": 0.0, "count": 0})
            if name.endswith("_bucket"):
                h["buckets"][float(le)] = int(value)
            else:
                h["sum" if name.endswith("_sum") else "count"] = value
        else:
            points.setdefault(family, {})[key] = value
    metrics, now = [], str(now_ns)
    for family in points.keys() - held:
        kind, rows = types.get(family, "gauge"), []
        for key, v in points[family].items():
            row = {"attributes": [{"key": k, "value": {"stringValue": x}} for k, x in key], "timeUnixNano": now}
            if kind == "histogram":
                bounds = sorted(b for b in v["buckets"] if b != float("inf"))
                cumulative = [v["buckets"][b] for b in bounds] + [int(v["count"])]
                row.update(count=str(int(v["count"])), sum=v["sum"], explicitBounds=bounds,
                           bucketCounts=[str(c - b) for b, c in zip([0] + cumulative, cumulative)])
            else:
                row["asDouble"] = v
            rows.append(row)
        body = {"dataPoints": rows}
        if kind != "gauge":
            body["aggregationTemporality"] = 2
        if kind == "counter":
            body["isMonotonic"] = True
        metrics.append({"name": family.removesuffix("_total") if kind == "counter" else family,
                        {"counter": "sum"}.get(kind, kind): body})
    return metrics, held


def _refresh(path: Path) -> None:
    """V0 rewrites its metrics file only at startup, at shutdown and after a request, so an idle V0
    looks like a dead one. Ask for readiness, which also samples its health, and wait for the
    rewrite: it comes just after the answer. If V0 doesn't answer, the file stays old and says so."""
    def written():
        return path.stat().st_mtime_ns if path.exists() else None
    before = written()
    exchange("GET", "/v1/health/ready", timeout=5, max_response=65536)
    deadline = time.monotonic() + 2
    while written() == before and time.monotonic() < deadline:
        time.sleep(0.02)


def _collector() -> str:
    """The local collector only: these metrics never leave the machine."""
    url = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT") or "http://127.0.0.1:4318"
    if urllib.parse.urlsplit(url).hostname not in ("127.0.0.1", "localhost", "::1"):
        raise V0Error("OTEL_EXPORTER_OTLP_ENDPOINT is not on this machine")
    return url.rstrip("/")


def push_metrics() -> tuple:
    """Send the metrics file, its age and the age of the newest snapshot. Returns (line, healthy)."""
    configured = os.environ.get("IVIK_V0_METRICS_FILE")
    if not configured:
        raise V0Error("IVIK_V0_METRICS_FILE is not set")
    url, path = _collector(), Path(configured)
    _refresh(path)
    now, metrics, held, own = time.time(), [], set(), {}
    if path.exists():
        own["ivik_v0_metrics_age_seconds"] = age = now - path.stat().st_mtime
        if age <= METRICS_MAX_AGE:
            metrics, held = to_otlp(path.read_text(), time.time_ns())
    fresh = bool(metrics)
    snaps = snapshots(backups_dir())
    if snaps:
        own["ivik_v0_backup_age_seconds"] = now - (snaps[-1] / "manifest.json").stat().st_mtime
    metrics += [{"name": n, "gauge": {"dataPoints": [{"timeUnixNano": str(time.time_ns()), "asDouble": v}]}}
                for n, v in own.items()]
    resource = {"service.namespace": "ivik", "service.name": "ivik-v0", "service.instance.id": socket.gethostname(),
                "service.version": release()[:12], "deployment.environment": "production"}
    payload = {"resourceMetrics": [{
        "resource": {"attributes": [{"key": k, "value": {"stringValue": v}} for k, v in resource.items()]},
        "scopeMetrics": [{"scope": {"name": TOOL}, "metrics": metrics}]}]}
    request = urllib.request.Request(url + "/v1/metrics", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            code = response.status
    except urllib.error.HTTPError as exc:
        code = exc.code
    except OSError:
        code = 0
    return ("METRICS sent=%d held_back=%d fresh=%s collector=%d" % (
        len(metrics), len(held), "yes" if fresh else "no", code), fresh and 200 <= code < 300)
