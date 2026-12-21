"""Standard-library offline checks. No requests, inference, ranking or changes to the archive."""
import argparse
import gzip
import hashlib
import json
import sys
import tarfile
from collections import Counter
from pathlib import Path
from types import ModuleType

HERE = Path(__file__).resolve().parent
SAMPLES = HERE.parents[3] / "samples"
EXP = SAMPLES / "experiment-008"
TEST = EXP / "runs/test"


def unpack(name):
    return gzip.decompress((HERE / name).read_bytes())


def check_other_archives():
    raw = unpack("002-records.jsonl.gz")
    investigation = (SAMPLES / "experiment-003/exp002-investigation.json").read_text()
    assert hashlib.sha256(raw).hexdigest() in investigation
    rows = [json.loads(x) for x in raw.splitlines()]
    print("002", len(rows), "responses", Counter(r["candidate"] for r in rows if r["outcome"] != "ok"))
    traces = unpack("006.7-traces.json.gz")
    trace_hash = (SAMPLES / "experiment-006.7/runs/heldout/traces.sha256").read_text().split()[0]
    assert hashlib.sha256(traces).hexdigest() == trace_hash
    print("002 and 006.7 uncompressed digests match the original archive.")


def replay(full):
    frozen = json.loads((EXP / "freeze.json").read_text())
    for f, digest in frozen["code"].items():
        assert hashlib.sha256((EXP / f).read_bytes()).hexdigest() == digest
    table = json.loads(unpack("008-outcomes.json.gz"))
    expected = json.loads((TEST / "confirm-test.json").read_text())
    # Substitute only the corpus-dependent input function. All statistics use
    # the unmodified, hash-checked modules from the original experiment.
    sys.path.insert(0, str(EXP))
    sys.dont_write_bytecode = True
    adapter = ModuleType("r8.compare")
    sys.modules["r8.compare"] = adapter
    ranks = {}
    with tarfile.open(TEST / "hits.tar.gz") as tar:
        for name in table["sets"]:
            for arm in table["arms"]:
                path = f"test/{name}/{arm}.summary.json"
                ranks[name, arm] = json.load(tar.extractfile(path))["ranks"]

    def outcomes(name, arm, split):
        assert split == "test"
        j = table["arms"].index(arm)
        out = {}
        for qid, row in table["sets"][name].items():
            n = row["reached"][j]
            rank = ranks[name, arm][qid]
            assert (n is None) == (rank is None)
            assert row["cluster"] == confirm.cluster(name, qid)
            metrics = {b: n is not None and n <= (2000 << i)
                       for i, b in enumerate(confirm.BUDGETS)}
            out[qid] = dict(metrics, found8=rank is not None, hit1=rank == 0)
        return out

    adapter.outcomes = outcomes
    from r8 import common, confirm

    assert confirm.ARMS == table["arms"] and confirm.BUDGETS == table["budgets"]
    for name, part in common._split().items():
        assert sorted(part["test"]) == sorted(table["sets"][name])
    data = confirm.load("test")
    for arm, values in data.items():
        row = expected["arms"][arm]
        assert len(values) == row["n"]
        for key in ["found8", "hit1", *confirm.BUDGETS]:
            assert sum(x[key] for x in values.values()) == row[key]
        assert round(sum(map(confirm.curve, values.values())) / len(values), 4) == row["curve"]
    clusters = {x["cluster"] for group in table["sets"].values() for x in group.values()}
    print(len(data), "arms,", len(data["C5"]), "questions,", len(clusters), "clusters")
    for kind, definitions in (("primary", confirm.PRIMARY), ("secondary", confirm.SECONDARY)):
        rows = expected[kind]
        assert [(r["id"], r["what"], r["base"], r["arm"]) for r in rows] == definitions
        ps = []
        for row in rows:
            base, arm = row["base"], row["arm"]
            assert confirm.per_set(data, base, arm, "test") == row["per_set"]
            for metric in ("found@8k", "found8"):
                x, y = [[data[a][k][metric] for k in sorted(data[a])] for a in (base, arm)]
                lost, gained, p = confirm.mcnemar(x, y)
                assert row[metric] == dict(base=sum(x), arm=sum(y), gain=gained, loss=lost, mcnemar_p=p)
            diffs = confirm.cluster_diffs(data, base, arm, "curve")
            diff = sum(d for d, _ in diffs) / sum(n for _, n in diffs)
            assert abs(row["curve"]["diff"] - diff) < 1e-12
            if full:
                result = confirm.contrast(data, base, arm, "curve")
                assert all(result[k] == row["curve"][k] for k in ("clusters", "questions", "p"))
                for x, y in zip([result["diff"], *result["ci95"]],
                                [row["curve"]["diff"], *row["curve"]["ci95"]]):
                    assert abs(x - y) < 1e-12
                ps.append(result["p"])
            print(row["id"], f"{diff:+.6f}", "OK", flush=True)
        if full and kind == "primary":
            rej, adj = confirm.holm(ps)
            for row, reject, p in zip(rows, rej, adj):
                assert row["holm_rejected"] == reject and row["holm_p"] == p
                assert row["verdict"] == confirm.verdict(reject, row["curve"]["diff"])
            print("Frozen Holm decisions reproduced.", adj)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Checks require Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--full", action="store_true", help="also rerun all frozen resampling statistics")
    check_other_archives()
    replay(parser.parse_args().full)
