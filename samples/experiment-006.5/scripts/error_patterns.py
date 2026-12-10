"""Descriptive: classify rule-application questions text gets right and
the adapted 8-15 arm (CLI `neural`) gets wrong.

    error_patterns.py REPORT_JSON

The teacher's reply has the form "x * m = y; y + a = z". A loss is a
*procedure* error if the neural reply uses the same m and a (it read both
constants) but computes something else, and a *constant* error otherwise.
Not a preregistered criterion.
"""
import json
import re
import sys
from collections import defaultdict

TEACHER = re.compile(r"\s*(\d+) \* (\d+) = (\d+); \3 \+ (\d+) = (\d+)")


def main(path):
    report = json.load(open(path))
    by = defaultdict(dict)
    for record in report["records"]:
        by[(record["seed"], record["question_id"])][record["arm"]] = record
    kinds = defaultdict(list)
    for key, arms in sorted(by.items()):
        text, neural = arms["text"], arms["neural"]
        if (text["workload"] != "rule-application" or not text["correct"]
                or neural["correct"]):
            continue
        match = TEACHER.match(text["reply"] or "")
        if not match:
            kinds["teacher-unparsed"].append((key, text["reply"][:60]))
            continue
        m, a = match.group(2), match.group(4)
        reply = neural["reply"] or ""
        same = (re.search(r"\* %s\b" % m, reply)
                and re.search(r"\+ %s\b" % a, reply))
        kind = "procedure (both constants read)" if same else "constant"
        kinds[kind].append((key, "expected %s: %r" % (
            text["expected"], reply.split("\n")[0])))
    for kind, items in sorted(kinds.items()):
        print("%s: %d" % (kind, len(items)))
        for key, line in items:
            print("  %s %s %s" % (key[0], key[1], line))


if __name__ == "__main__":
    main(sys.argv[1])
