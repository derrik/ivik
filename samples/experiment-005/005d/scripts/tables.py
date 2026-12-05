"""Markdown tables from an analyze.py report.  Usage: tables.py REPORT.json [budget]"""
import json
import sys

CONDS = ("control", "A", "B", "C", "B-delayed", "C-delayed", "v4")


def f(x, ci=False):
    if x is None or x.get("estimate") is None:
        return "n/a"
    s = "%.3f" % x["estimate"]
    if ci and x.get("ci95"):
        s += " [%+.3f, %+.3f]" % tuple(x["ci95"]) if x["estimate"] < 0 or "diff" in str(ci) \
            else " [%.3f, %.3f]" % tuple(x["ci95"])
    return s


def sf(x):
    if x is None or x.get("estimate") is None:
        return "n/a"
    s = "%+.3f" % (round(x["estimate"], 9) + 0.0)
    if x.get("ci95"):
        s += " [%+.3f, %+.3f]" % tuple(round(v, 9) + 0.0 for v in x["ci95"])
    return s


def main(path, budget="256"):
    r = json.load(open(path))
    out = []
    out.append("## Complete-path recall at T=%s tokens (all answerable)\n" % budget)
    out.append("| Candidate | " + " | ".join(CONDS) + " |")
    out.append("|---|" + "---|" * len(CONDS))
    for c in r["candidates"]:
        s = r["summary"][c]
        out.append("| `%s` | " % c + " | ".join(f(s[k]["recall@T%s" % budget]) for k in CONDS) + " |")
    out.append("\n## Multi-hop complete-path recall at T=%s\n" % budget)
    out.append("| Candidate | " + " | ".join(CONDS[:6]) + " |")
    out.append("|---|" + "---|" * 6)
    for c in r["candidates"]:
        s = r["summary"][c]
        out.append("| `%s` | " % c + " | ".join(f(s[k]["multihop@T%s" % budget]) for k in CONDS[:6]) + " |")
    c0 = r["candidates"][0]
    out.append("\nOracle feasibility at T=%s: " % budget + ", ".join(
        "%s %s" % (k, f(r["summary"][c0][k]["oracle@T%s" % budget])) for k in CONDS))
    out.append("\n## Factorial effects on recall@T%s (world-paired, 95%% CI)\n" % budget)
    out.append("| Candidate | question (A−ctl) | document (B−ctl) | combined (C−ctl) | interaction |")
    out.append("|---|---|---|---|---|")
    for c in r["candidates"]:
        e = r["factorial"][c]["recall@T%s" % budget]
        out.append("| `%s` | %s | %s | %s | %s |" % (c, sf(e["question"]), sf(e["document"]),
                                                     sf(e["combined"]), sf(e["interaction"])))
    out.append("\n## Recall across token budgets, conditions control / C\n")
    bs = r["budgets"]
    out.append("| Candidate | " + " | ".join("T%d" % b for b in bs) + " |")
    out.append("|---|" + "---|" * len(bs))
    for c in r["candidates"]:
        s = r["summary"][c]
        out.append("| `%s` | " % c + " | ".join(
            "%s / %s" % (f(s["control"]["recall@T%d" % b]), f(s["C"]["recall@T%d" % b])) for b in bs) + " |")
    out.append("\n## Failure classes at T=%s (share of answerable), control / B / C\n" % budget)
    cls = ("infeasible", "retrieval", "traversal", "budget", "selection")
    out.append("| Candidate | " + " | ".join(cls) + " |")
    out.append("|---|" + "---|" * len(cls))
    for c in r["candidates"]:
        s = r["summary"][c]
        out.append("| `%s` | " % c + " | ".join(
            "/".join("%.2f" % (s[k]["%s@T%s" % (x, budget)]["estimate"] or 0) for k in ("control", "B", "C"))
            for x in cls) + " |")
    out.append("\n## Line-depth diagnostic: recall@d8, control / A / B / C\n")
    for c in r["candidates"]:
        s = r["summary"][c]
        out.append("- `%s`: " % c + " / ".join(f(s[k]["recall@d8"]) for k in ("control", "A", "B", "C"))
                   + "  (mean tokens @d8 ctl %.0f, C %.0f)" % (s["control"]["tokens@d8"]["estimate"],
                                                               s["C"]["tokens@d8"]["estimate"]))
    out.append("\n## Realism: delayed − matched on questions answerable in both, T=%s\n" % budget)
    for c in r["candidates"]:
        rr = r["realism"][c]
        out.append("- `%s`: B-delayed %s; C-delayed %s (questions lost to delay: %d of %d)" % (
            c, sf(rr["B-delayed"]["delayed_minus_matched@T%s" % budget]),
            sf(rr["C-delayed"]["delayed_minus_matched@T%s" % budget]),
            rr["B-delayed"]["questions_lost"],
            rr["B-delayed"]["questions_lost"] + rr["B-delayed"]["questions_both"]))
    if r.get("mechanism"):
        out.append("\n## Mechanism (diagnostic projections), recall@T256 and multihop@T256\n")
        out.append("| Candidate | B−B-lex (entity) | B-lex−B-full (relation) | B-full−control (residual) | C−C-lex | C-lex−C-full | C-full−A |")
        out.append("|---|---|---|---|---|---|---|")
        for c in r["candidates"]:
            m = r["mechanism"][c]["recall@T256"]
            out.append("| `%s` | " % c + " | ".join(sf(m[k]) for k in (
                "B:entity_recognition", "B:relation_extraction", "B:residual",
                "C:entity_recognition", "C:relation_extraction", "C:residual")) + " |")
        out.append("\nRecall@T256 by condition (control / B / B-lex / B-full | A / C / C-lex / C-full):\n")
        for c in r["candidates"]:
            s = r["summary"][c]
            out.append("- `%s`: " % c + " / ".join(f(s[k]["recall@T256"]) for k in ("control", "B", "B-lex", "B-full"))
                       + " | " + " / ".join(f(s[k]["recall@T256"]) for k in ("A", "C", "C-lex", "C-full"))
                       + "; multi-hop " + " / ".join(f(s[k]["multihop@T256"]) for k in ("control", "B", "B-lex", "B-full")))
    cats = sorted({k.split(":")[1].split("@")[0] for c in r["candidates"]
                   for k in r["summary"][c]["v4"] if k.startswith("cat:")})
    if cats:
        out.append("\n## v4 challenge track: recall@T%s by category (n answerable over all worlds; oracle feasibility)\n" % budget)
        out.append("| Candidate | " + " | ".join(cats) + " |")
        out.append("|---|" + "---|" * len(cats))
        c0 = r["candidates"][0]
        out.append("| n | " + " | ".join(str(sum(w["v4"].get("catn:%s" % k, 0) for w in r["_per_world"][c0].values())) for k in cats) + " |")
        out.append("| oracle | " + " | ".join(f(r["summary"][c0]["v4"].get("catoracle:%s@T%s" % (k, budget))) for k in cats) + " |")
        for c in r["candidates"]:
            v = r["summary"][c]["v4"]
            out.append("| `%s` | " % c + " | ".join(f(v.get("cat:%s@T%s" % (k, budget))) for k in cats) + " |")
    out.append("\n## Resources (mean per world)\n")
    out.append("| Candidate | ingest ms template / narrative | query ms per question (narrative) | peak RSS MiB |")
    out.append("|---|---|---|---|")
    for c in r["candidates"]:
        res = r["resources"][c]
        g = lambda k: res.get(k, {}).get("mean")
        q = (g("matched:query_ms_total") or 0) / max(g("matched:queries") or 1, 1)
        rss = max(res.get(k, {}).get("max", 0) or 0 for k in res if k.endswith("peak_rss_kib")) / 1024
        out.append("| `%s` | %.0f / %.0f | %.1f | %.0f |" % (c, g("template:ingest_ms") or 0, g("matched:ingest_ms") or 0, q, rss))
    if r.get("contrasts"):
        out.append("\n## Candidate contrasts (first − second)\n")
        for name, by_metric in r["contrasts"].items():
            for metric, cc in by_metric.items():
                out.append("- %s, %s: " % (name, metric) + "; ".join(
                    "%s %s" % (k, sf(v)) for k, v in cc.items()))
    print("\n".join(out))


if __name__ == "__main__":
    main(*sys.argv[1:])
