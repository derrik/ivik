"""Process-local service metrics and content-free structured logs."""

from collections import Counter, defaultdict
import json
import os
import sys
import tempfile
import threading

from ivik.v0.store import utc_now


def log_event(event, **fields):
    try:
        line = json.dumps(dict(ts=utc_now(), event=event, **fields), separators=(",", ":"))
        sys.stderr.write(line + "\n")
        sys.stderr.flush()
    except (OSError, ValueError):
        pass


BUCKETS = (0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1, 5, 10, float("inf"))


class Telemetry:
    def __init__(self):
        self.path = os.environ.get("IVIK_V0_METRICS_FILE")
        self.lock = threading.Lock()
        self.requests = Counter()
        self.seconds = Counter()
        self.buckets = defaultdict(Counter)
        self.in_flight = 0
        self.healthy = False
        self.recovery_seconds = 0.0
        self.builds = 0
        self.build_seconds = 0.0

    def index_built(self, elapsed):
        with self.lock:
            self.builds += 1
            self.build_seconds += elapsed

    def sample_health(self, healthy):
        with self.lock:
            self.healthy = healthy

    def begin(self):
        with self.lock:
            self.in_flight += 1

    def finish(self, route, status, outcome, elapsed):
        log_event("request", route=route, status=status, outcome=outcome,
                  duration_ms=round(elapsed * 1000, 3))
        with self.lock:
            self.in_flight -= 1
            self.requests[route, outcome] += 1
            self.seconds[route] += elapsed
            for limit in BUCKETS:
                if elapsed <= limit:
                    self.buckets[route][limit] += 1
            self._export_locked()

    def render(self):
        with self.lock:
            return self._render_locked()

    def _render_locked(self):
        lines = ["# TYPE ivik_v0_requests_total counter"]
        for (route, outcome), count in sorted(self.requests.items()):
            lines.append(f'ivik_v0_requests_total{{route="{route}",outcome="{outcome}"}} {count}')
        name = "ivik_v0_request_duration_seconds"
        lines.append(f"# TYPE {name} histogram")
        for route, seconds in sorted(self.seconds.items()):
            counts = self.buckets[route]
            for limit in BUCKETS:
                le = "+Inf" if limit == float("inf") else str(limit)
                lines.append(f'{name}_bucket{{route="{route}",le="{le}"}} {counts[limit]}')
            lines.append(f'{name}_sum{{route="{route}"}} {seconds}')
            lines.append(f'{name}_count{{route="{route}"}} {counts[BUCKETS[-1]]}')
        for metric, value in (
            ("in_flight_requests", self.in_flight),
            ("store_healthy", int(self.healthy)),
            ("recovery_seconds", self.recovery_seconds),
            ("index_builds_total", self.builds),
            ("index_build_seconds_total", self.build_seconds),
        ):
            kind = "counter" if metric.endswith("_total") else "gauge"
            lines.extend((f"# TYPE ivik_v0_{metric} {kind}", f"ivik_v0_{metric} {value}"))
        return "\n".join(lines) + "\n"

    def export(self):
        with self.lock:
            self._export_locked()

    def _export_locked(self):
        if not self.path:
            return
        try:
            directory = os.path.dirname(self.path) or "."
            tmp = tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False)
            try:
                with tmp:
                    tmp.write(self._render_locked())
                os.replace(tmp.name, self.path)
            finally:
                if os.path.exists(tmp.name):
                    os.unlink(tmp.name)
        except OSError:
            pass
