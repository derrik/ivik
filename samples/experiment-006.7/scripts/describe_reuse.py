"""Descriptive summary of a reuse.py output (no verdict weight):
modular / best control and modular / text per scenario group."""
import json
import sys
from collections import defaultdict

CONTROLS = ("text", "exact", "radix", "radix-canon-name", "radix-canon-pop")
rows = json.load(open(sys.argv[1]))["rows"]
by = defaultdict(dict)
text = {}
for r in rows:
    if "total_s" not in r:
        continue
    sc = r["scenario"]
    key = json.dumps(sc, sort_keys=True)
    by[(key, r["capacity"])][r["arm"]] = r
    if r["arm"] == "text":
        text[key] = r
groups = defaultdict(list)
for (key, cap), arms in by.items():
    sc = json.loads(key)
    arms.setdefault("text", text[key])
    if "modular" not in arms or any(c not in arms for c in CONTROLS):
        continue
    best = min(CONTROLS, key=lambda c: arms[c]["total_s"])
    g = (sc["stream"], sc.get("mode", "-"), sc["width"], cap)
    groups[g].append((arms["modular"]["total_s"] / arms[best]["total_s"],
                      arms["modular"]["total_s"] / arms["text"]["total_s"],
                      arms["modular"]["p95_ms"] / arms[best]["p95_ms"]))
print("%-8s %-11s %3s %-12s %3s %22s %22s %18s" % (
    "stream", "mode", "w", "capacity", "n", "mod/best (min-max)",
    "mod/text (min-max)", "p95 mod/best med"))
for g in sorted(groups):
    v = groups[g]
    a = sorted(x[0] for x in v); b = sorted(x[1] for x in v)
    c = sorted(x[2] for x in v)
    print("%-8s %-11s %3d %-12s %3d %10.2f (%4.2f-%4.2f) %10.2f (%4.2f-%4.2f) %18.2f" % (
        g[0], g[1], g[2], g[3], len(v), a[len(a) // 2], a[0], a[-1],
        b[len(b) // 2], b[0], b[-1], c[len(c) // 2]))
