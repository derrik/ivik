"""Optional regeneration from the original trusted, frozen R8 source and corpus caches."""
import gzip
import hashlib
import json
import sys
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parents[3] / "samples/experiment-008"
sys.path.insert(0, str(EXP))
from r8 import common, corpus, structure
from r8.confirm import ARMS, BUDGETS, cluster


def export():
    freeze = json.loads((EXP / "freeze.json").read_text())
    for path, digest in freeze["code"].items():
        assert hashlib.sha256((EXP / path).read_bytes()).hexdigest() == digest
    split = common._split()
    out = {"arms": ARMS, "budgets": BUDGETS, "sets": {}}
    with tarfile.open(EXP / "runs/test/hits.tar.gz") as archive:
        for name, (source, _) in common.SETS.items():
            for group in ("corpus", "structure"):
                cache = common.HOME / "cache" / group / (name + ".pkl")
                if not cache.exists():
                    raise FileNotFoundError(cache)
            c = corpus.load(name)
            st = structure.load(c)
            questions = common.read_jsonl(common.SRC / source)
            gold = {q["id"]: [(g["session_id"], g["message"]) for g in q["gold"]]
                    for q in questions}
            dev = {k for q in split[name]["dev"] for k in gold[q]}
            sessions = {sid for sid, _ in dev}
            data = {}
            for q in sorted(split[name]["test"]):
                sid, pos = gold[q][0]
                i = c.row[sid, pos]
                role = ("user" if c.role[i] == "user" else
                        "report" if st.report.get((sid, c.ex_start[i])) == i else "other")
                data[q] = dict(cluster=cluster(name, q), first=role,
                               same_session=any(s in sessions for s, _ in gold[q]),
                               same_message=bool(set(gold[q]) & dev), reached=[])
            for arm in ARMS:
                stem = f"test/{name}/{arm}"
                summary = json.load(archive.extractfile(stem + ".summary.json"))
                totals = [0] * len(BUDGETS)
                for line in archive.extractfile(stem + ".jsonl"):
                    row = json.loads(line)
                    q = row["id"]
                    total = 0
                    reached = rank = None
                    for h, hit in enumerate(row["hits"]):
                        for m in hit:
                            k = (m["session_id"], m["message"])
                            total += len(c.text[c.row[k]])
                            if reached is None and k in gold[q]:
                                reached, rank = total, h
                    assert rank == summary["ranks"][q] and total == row["chars"]
                    data[q]["reached"].append(reached)
                    for j in range(len(totals)):
                        totals[j] += reached is not None and reached <= (2000 << j)
                assert totals == [summary[b] for b in BUDGETS]
            assert all(len(r["reached"]) == len(ARMS) for r in data.values())
            out["sets"][name] = data
    return json.dumps(out, separators=(",", ":")).encode()


if __name__ == "__main__":
    payload = export()
    target = HERE / "008-outcomes.json.gz"
    if target.exists():
        assert gzip.decompress(target.read_bytes()) == payload
        print("Reconstructed outcomes match.")
    else:
        target.write_bytes(gzip.compress(payload, mtime=0))
