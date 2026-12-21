"""Independent integer count checks behind the revisions. Uses only local saved rows."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SAMPLES = ROOT / "samples"


def data(path):
    if path.suffix == ".gz":
        return json.loads(gzip.decompress(path.read_bytes()))
    return json.loads(path.read_text())


def rows(path):
    with gzip.open(path, "rt") as f:
        yield from map(json.loads, f)


def claims():
    folder = SAMPLES / "experiment-005/005g/llm/runs"
    arms = ["raw-bm25", "raw-bge", "connected-local-llm", "connected-oracle"]
    for run, correct in (("heldout", [36, 42, 23, 24]), ("paid-p2-read", [40, 44, 23])):
        worlds = [data(f)["arms"] for f in (folder / run).glob("worlds/*/result.json.gz")]
        assert len(worlds) == 10
        for j, count in enumerate(correct):
            records = [r for w in worlds for r in w[arms[j]]["rows"]]
            changed = [r for r in records if r["category"] == "correction"]
            assert len(changed) == 50 and sum(r["strict"] for r in changed) == count
            if run == "heldout":
                assert sum(r["factual"] for r in changed) == [42, 50, 25, 26][j]
            a = [r["strict"] for r in records if r["answerable"]]
            u = [r["strict"] for r in records if not r["answerable"]]
            assert (len(a), len(u)) == (560, 140)
            print(run, arms[j], "corrections", count, "accuracy and abstention",
                  round(sum(a)/560, 3), round(sum(u)/140, 3))


def compiler():
    folder = SAMPLES / "experiment-006.7/runs/heldout"
    raw = data(folder / "w48/evaluate.json")["questions"]
    excluded = data(folder / "exclusions.json")["excluded"]
    kept = [r for r in raw if r["question_id"] not in excluded.get(f"48|{r['seed']}", [])]
    for records, counts in [(raw, (720, 682, 626, 72, 70, 41)), (kept, (697, 659, 607, 69, 67, 40))]:
        actual = []
        for group in (records, [r for r in records if r["workload"] == "conflict"]):
            actual.append(len(group))
            for arm in ("text", "selected"):
                actual.append(sum(r["arms"][arm]["answer"] == r["expected"] for r in group))
        assert tuple(actual) == counts
        print("48 documents, N/text/C2, overall then conflict", actual)


def epistemics():
    answered = {"known", "inferred"}
    methods = ("L0", "L1", "H-full", "D-ext", "D-ext-qp")
    errors = defaultdict(Counter)
    gates = Counter()
    totals = Counter()
    for folder in sorted((SAMPLES / "experiment-007/runs/heldout").glob("heldout-*")):
        items = {i["id"]: i for i in data(folder / "items.json.gz")["items"]}
        for r in rows(folder / "outputs.jsonl.gz"):
            q = items.pop(r["id"])
            c = r["conditions"]["package"]
            can = q["gold"]["status"] in answered
            totals[can] += 1
            if not can:
                for m in methods:
                    errors[q["cell"]][m] += c[m]["status"] in answered
            elif c["H-full"]["status"] not in answered:
                gate = c["H-full"]["gate"]
                gates["ledger" if gate.startswith("contract") else gate] += 1
        assert not items
    assert totals == {True: 385, False: 480}
    assert gates == {"cites-invisible": 43, "pass-through": 30, "ledger": 45}
    print("Answerable withholding by first cause", gates)
    for group, expected in {
        "hedged": [58, 14, 0, 0, 0], "conflict": [43, 22, 8, 14, 12],
        "absent": [5, 6, 0, 0, 0], "before": [30, 6, 0, 0, 0],
        "link_removed": [12, 5, 0, 0, 0], "false_premise": [15, 14, 0, 0, 23]
    }.items():
        assert [errors[group][m] for m in methods] == expected
        print(group, expected)


def alpha():
    research = ROOT / "ivik_alpha/research"
    labels = data(research / "probes-heldout/hand_labels.json")["labels"]
    differences = Counter()
    for item, result in labels.items():
        differences[item.split("-")[0]] += ((result["c2"]["label"] == "correct")
                                            - (result["text"]["label"] == "correct"))
    assert sorted(differences.values()) == [-9, -8, -7, -7, -4]
    print("Alpha per-world C2 minus text, of 22", differences)
    suite = research / "probes-alpha1"
    grid = list(rows(suite / "rows.jsonl.gz"))
    for a, expected in [("base", [155, 108, 67]), ("ledger_r", [166, 125, 81]),
                        ("ledger_v+rules", [188, 171, 175])]:
        for b, count in zip(("text", "c2", "untrained"), expected):
            cell = [r for r in grid if r["arm"] == a and r["backend"] == b]
            assert len(cell) == 190 and sum(r["label"] == "correct" for r in cell) == count
            if b == "text":
                aba = [r for r in cell if r["cell"] == "aba"]
                print(a, "text A-B-A", sum(r["label"] == "correct" for r in aba), len(aba))
    missed = Counter(r["cell"] for r in grid if r["label"] != "correct"
                     and r["verification"] in ("pass", "not_applicable"))
    assert sum(missed.values()) == 78
    assert sum(missed[k] for k in ["direct_u", "composition", "deleted_u", "correction_u"]) == 71
    sample = defaultdict(set)
    for r in data(suite / "sample/key.json")["key"].values():
        sample[r["arm"], r["backend"]].add(r["item"])
    assert all(len(s) == 48 for s in sample.values())
    base = sample["base", "text"]
    assert len(base & sample["ledger_v+rules", "text"]) == 11
    assert len(base & sample["base", "c2"]) == 13
    print("Alpha.1 unflagged by category", missed)


def recall():
    table = data(HERE / "008-outcomes.json.gz")
    flat = [(s, row) for s, group in table["sets"].items() for row in group.values()]
    assert sum(r["same_message"] for _, r in flat) == 34
    assert sum(r["same_session"] for _, r in flat) == 97

    def score(r, arm):
        n = r["reached"][table["arms"].index(arm)]
        return sum(n is not None and n <= 2000 << i for i in range(5))

    def output(label, subset):
        paired = [("C5+K2Wp", "C5+Wp"), ("C5+E", "C5"), ("C5+E", "C5+Wp")]
        diffs = [sum(score(r, a) - score(r, b) for r in subset) for a, b in paired]
        print(label, len(subset), "H1, H2, H3", [round(d/(len(subset)*5), 5) for d in diffs])

    output("All", [r for _, r in flat])
    output("No shared session", [r for _, r in flat if not r["same_session"]])
    for group in ("funes-memory", "sharegpt", "swe-chat-zh", "swe-chat-pt", "thomasmustier"):
        output(group, [r for s, r in flat if s.startswith(group)])
        output("Without " + group, [r for s, r in flat if not s.startswith(group)])
    for role in ("user", "report", "other"):
        output(role, [r for _, r in flat if r["first"] == role])


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks require Python without -O")
    for check in (claims, compiler, epistemics, alpha, recall):
        check()
