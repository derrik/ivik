"""Compare this harness's hits with the official baseline's, question by question."""
import json
import sys

from .common import DEV_SETS, HOME, questions, read_jsonl

OFFICIAL = HOME / "runs" / "official-baseline" / "hits"


def compare(arm, official_file):
    total = same = same_ranked = 0
    for name in DEV_SETS:
        ids = {q["id"] for q in questions(name)}
        off = {l["id"]: l for l in read_jsonl(OFFICIAL / name / official_file) if l["id"] in ids}
        mine = {l["id"]: l for l in read_jsonl(HOME / "runs" / "dev" / name / f"{arm}.jsonl")}
        for qid, o in off.items():
            total += 1
            same += o["hits"] == mine[qid]["hits"]
            same_ranked += sorted(map(json.dumps, o["hits"])) == sorted(map(json.dumps, mine[qid]["hits"]))
    print(f"{arm} vs official {official_file}: identical hit lists {same}/{total}, same set of hits {same_ranked}/{total}")


if __name__ == "__main__":
    compare(sys.argv[1], sys.argv[2])
