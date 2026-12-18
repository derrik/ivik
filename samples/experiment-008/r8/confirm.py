"""The preregistered analysis of Experiment 008 (frozen with PREREGISTRATION.md).

usage: python -m r8.confirm --split dev|test

Primary measure, per question: the budget curve, the mean over budgets
B in {2k, 4k, 8k, 16k, 32k} characters of found-within-B (evaluate.found_within):
messages are read in reply order and a question counts at B when a gold
message is reached before the running total of characters passes B.

Unit of analysis: the question, clustered so a sharegpt question and its
machine translation form one cluster (their differences are summed).

Primary contrasts (Holm over the three, familywise alpha 0.05, two-sided):
  H1 knowledge acquisition   C5+K2Wp vs C5+Wp
  H2 evidence completeness   C5+E    vs C5
  H3 exchange framing vs conventional neighbour framing, at matched
     character budgets                                 C5+E vs C5+Wp
Test: cluster sign-flip permutation on the per-question mean difference
(100,000 draws, seed 8008). Interval: cluster bootstrap 95% CI (10,000 draws,
seed 8008), each resample's mean taken over the questions it contains.
Verdict: Holm-rejected and positive = supported; Holm-rejected and negative =
contrary evidence; otherwise not distinguished.

Secondary contrasts are reported with the same statistics, uncorrected, as
estimates; they confirm nothing.
"""
import argparse
import json
import random

from .common import DEV_SETS, HOME, SETS
from .compare import outcomes
from .evaluate import mcnemar

BUDGETS = ["found@2k", "found@4k", "found@8k", "found@16k", "found@32k"]
PRIMARY = [("H1", "knowledge acquisition at matched budget", "C5+Wp", "C5+K2Wp"),
           ("H2", "evidence completeness (exchange frame vs bare hit)", "C5", "C5+E"),
           ("H3", "exchange framing vs conventional neighbour framing at matched budgets", "C5+Wp", "C5+E")]
SECONDARY = [("S1", "prose-only pool vs all messages", "C4", "C5"),
             ("S2", "neighbour window vs bare hit", "C5", "C5+Wp"),
             ("S3", "claim-expanded reranking, no frame", "C5", "C5+K2"),
             ("S4", "claim store alone vs messages", "C5", "C5+K3"),
             ("S5", "claims with exchange frame vs exchange frame", "C5+E", "C5+K2E"),
             ("S6", "connected retrieval (exchange links) vs base", "C5", "C5+L1"),
             ("S7", "connected retrieval with frame vs frame", "C5+E", "C5+L1E"),
             ("S8", "supersession vs base", "C5", "C5+T2"),
             ("S9", "strongest conventional vs official reranker baseline", "C1", "C5+Wp"),
             ("S10", "alpha lexical retrieval vs official BM25", "C0", "A0"),
             ("S11", "strongest conventional vs funes 1.14.0 (published hits)", "X-funes", "C5+Wp"),
             ("S12", "knowledge acquisition arm vs funes 1.14.0 (published hits)", "X-funes", "C5+K2Wp")]
ARMS = sorted({a for c in PRIMARY + SECONDARY for a in c[2:]})
PERMS, BOOTS, SEED = 100_000, 10_000, 8008


def sets_for(split):
    return DEV_SETS if split == "dev" else list(SETS)


def cluster(name, qid):
    return f"sharegpt:{qid}" if name.startswith("sharegpt") else f"{name}:{qid}"


def curve(o):
    return sum(o[b] for b in BUDGETS) / len(BUDGETS)


def load(split):
    data = {}
    for a in ARMS:
        per = {}
        for s in sets_for(split):
            o = outcomes(s, a, split)
            if o is None:
                raise SystemExit(f"missing run: {split}/{s}/{a}")
            for q, v in o.items():
                per[(s, q)] = v
        data[a] = per
    return data


def cluster_diffs(data, base, arm, metric):
    """[(sum of per-question differences, number of questions)] per cluster."""
    f = curve if metric == "curve" else (lambda o: float(o[metric]))
    by = {}
    for k in sorted(data[base]):
        by.setdefault(cluster(*k), []).append(f(data[arm][k]) - f(data[base][k]))
    return [(sum(v), len(v)) for v in by.values()]


def permutation_p(cl, perms=PERMS, seed=SEED):
    """Two-sided cluster sign-flip test of the per-question mean difference. The number of
    questions is fixed under sign flips, so the statistic's denominator is constant."""
    n_q = sum(n for _, n in cl)
    obs = sum(d for d, _ in cl) / n_q
    rnd = random.Random(seed)
    extreme = 0
    for _ in range(perms):
        s = sum(d if rnd.random() < 0.5 else -d for d, _ in cl) / n_q
        if abs(s) >= abs(obs) - 1e-12:
            extreme += 1
    return obs, (extreme + 1) / (perms + 1)


def bootstrap_ci(cl, boots=BOOTS, seed=SEED):
    """Cluster bootstrap 95% CI of the per-question mean difference. Each resample divides by
    the number of questions in the clusters drawn, since cluster sizes vary (1 or 2)."""
    rnd = random.Random(seed)
    m = len(cl)
    est = []
    for _ in range(boots):
        sd = sn = 0
        for _ in range(m):
            d, n = cl[rnd.randrange(m)]
            sd += d
            sn += n
        est.append(sd / sn)
    est.sort()
    return est[int(0.025 * boots)], est[int(0.975 * boots) - 1]


def contrast(data, base, arm, metric):
    cl = cluster_diffs(data, base, arm, metric)
    obs, p = permutation_p(cl)
    lo, hi = bootstrap_ci(cl)
    return {"diff": obs, "ci95": [lo, hi], "p": p, "questions": sum(n for _, n in cl), "clusters": len(cl)}


def verdict(rejected, diff):
    """Holm rejection with a positive difference supports the hypothesis; with a negative
    difference it is contrary evidence; otherwise the arms are not distinguished."""
    if not rejected:
        return "not distinguished"
    return "supported" if diff > 0 else "contrary"


def holm(ps, alpha=0.05):
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    reject, adj, running = [False] * len(ps), [1.0] * len(ps), 0.0
    stop = False
    for rank, i in enumerate(order):
        a = min(1.0, ps[i] * (len(ps) - rank))
        running = max(running, a)
        adj[i] = running
        if not stop and ps[i] <= alpha / (len(ps) - rank):
            reject[i] = True
        else:
            stop = True
    return reject, adj


def per_set(data, base, arm, split):
    out = {}
    for s in sets_for(split):
        ks = [k for k in data[base] if k[0] == s]
        out[s] = {"n": len(ks),
                  "curve": [round(sum(curve(data[x][k]) for k in ks) / len(ks), 4) for x in (base, arm)],
                  "found@8k": [sum(data[x][k]["found@8k"] for k in ks) for x in (base, arm)],
                  "found8": [sum(data[x][k]["found8"] for k in ks) for x in (base, arm)]}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev")
    a = ap.parse_args()
    data = load(a.split)
    report = {"split": a.split, "arms": {}, "primary": [], "secondary": []}
    for arm in ARMS:
        v = list(data[arm].values())
        report["arms"][arm] = {"n": len(v), "curve": round(sum(map(curve, v)) / len(v), 4),
                               **{m: sum(o[m] for o in v) for m in ["found8", "hit1"] + BUDGETS}}
    for kind, rows in (("primary", PRIMARY), ("secondary", SECONDARY)):
        for hid, what, base, arm in rows:
            r = {"id": hid, "what": what, "base": base, "arm": arm,
                 "curve": contrast(data, base, arm, "curve")}
            keys = sorted(data[base])
            for m in ("found@8k", "found8"):
                x, y = [data[base][k][m] for k in keys], [data[arm][k][m] for k in keys]
                lose, gain, p = mcnemar(x, y)
                r[m] = {"base": sum(x), "arm": sum(y), "gain": gain, "loss": lose, "mcnemar_p": p}
            r["per_set"] = per_set(data, base, arm, a.split)
            report[kind].append(r)
    rej, adj = holm([r["curve"]["p"] for r in report["primary"]])
    for r, j, q in zip(report["primary"], rej, adj):
        r["holm_p"], r["holm_rejected"] = q, j
        r["verdict"] = verdict(j, r["curve"]["diff"])
    out = HOME / "analysis" / f"confirm-{a.split}.json"
    out.write_text(json.dumps(report, indent=1))
    for kind in ("primary", "secondary"):
        print(kind)
        for r in report[kind]:
            c = r["curve"]
            extra = f"  holm {r['holm_p']:.4f} {r['verdict'].upper()}" \
                if kind == "primary" else ""
            print(f"  {r['id']:4} {r['arm']:9} vs {r['base']:7} curve {c['diff']:+.4f} "
                  f"[{c['ci95'][0]:+.4f}, {c['ci95'][1]:+.4f}] p {c['p']:.4f}{extra}   "
                  f"found@8k {r['found@8k']['base']}->{r['found@8k']['arm']}  "
                  f"found8 {r['found8']['base']}->{r['found8']['arm']}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
