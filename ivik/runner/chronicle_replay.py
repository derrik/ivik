"""Offline replay verification for Chronicle runs (Experiment 005D.F).

``replay-frontier --chronicle RUN`` re-verifies a recorded run without any
provider call:

* the prompts are rebuilt from the run's frozen protocol, freshly regenerated
  studies and the committed archives, and their sha256 digests are compared
  with the ones recorded in the run's ``plan.json``;
* every completed record's ``text`` is re-parsed with
  ``ivik.llm.parsing.parse_answer`` and re-scored with
  ``ivik.evaluation.strict.score_answer`` against the regenerated answer key;
* the recorded ``model`` must equal the protocol model.

Any disagreement prints ``MISMATCH <key> prompt|correct|answer|model``; the
run then ends with ``REPLAY <run> calls=<n> mismatches=<n>`` plus ``VERIFIED``
(exit 0) or ``NOT VERIFIED`` (exit 1), and ``state.json`` records the result
as ``verified`` or ``failed``.
"""

import hashlib
import re
import tempfile
from pathlib import Path

from ivik.evaluation.strict import score_answer
from ivik.llm.parsing import parse_answer
from ivik.llm.prompt import SYSTEM_PROMPT

from ivik.runner.chronicle import (COMPLETED_OUTCOMES, ChronicleError,
                                   _atomic_json, _build_plan, _checkpoint,
                                   chronicle_home, read_json)


def _prompt_sha256(content):
    return hashlib.sha256((SYSTEM_PROMPT + content).encode("utf-8")).hexdigest()


def replay_chronicle(run):
    """``(lines, exit_code)`` of ``replay-frontier --chronicle RUN``."""
    run = str(run)
    if not re.fullmatch(r"cf-\d{4,}", run):
        raise ChronicleError(f"run not found: {run}")
    base = chronicle_home()
    directory = base / run
    if not (directory / "state.json").is_file():
        raise ChronicleError(f"run not found: {run}")
    state = read_json(directory / "state.json")
    plan = read_json(directory / "plan.json")
    frozen = read_json(directory / "protocol.json")
    records, _, _ = _checkpoint(directory / "calls.jsonl")
    completed = [record for record in records
                 if record.get("outcome") in COMPLETED_OUTCOMES]

    # Rebuild the prompts from scratch (regenerated studies + archives) and
    # compare their digests with the digests recorded in the plan.
    with tempfile.TemporaryDirectory(prefix="ivik-chronicle-replay-") as temporary:
        try:
            items, rows = _build_plan(Path(temporary) / "studies", frozen,
                                      plan["worlds"], plan["arms"], True, "")
        except ChronicleError:
            items, rows = [], []
    by_key = {item["key"]: item for item in items}
    plan_rows = {row["key"]: row for row in plan.get("items", [])}

    lines, mismatches = [], 0
    for record in completed:
        key = record.get("key")
        item = by_key.get(key)
        plan_row = plan_rows.get(key)
        failed = False
        if item is None or plan_row is None:
            lines.append(f"MISMATCH {key} prompt")
            failed = True
        elif _prompt_sha256(item["content"]) != plan_row.get("prompt_sha256"):
            lines.append(f"MISMATCH {key} prompt")
            failed = True
        parsed = parse_answer(record.get("text"))
        if parsed != record.get("answer"):
            lines.append(f"MISMATCH {key} answer")
            failed = True
        if item is not None:
            answer = item["answer"]
            correct = score_answer(answer["expected"], answer["available"], parsed)
            if correct != record.get("correct"):
                lines.append(f"MISMATCH {key} correct")
                failed = True
        if record.get("model") != frozen.get("model"):
            lines.append(f"MISMATCH {key} model")
            failed = True
        mismatches += failed

    state["verification"] = "verified" if mismatches == 0 else "failed"
    _atomic_json(directory / "state.json", state)
    lines.append(f"REPLAY {run} calls={len(completed)} mismatches={mismatches}")
    lines.append("VERIFIED" if mismatches == 0 else "NOT VERIFIED")
    return lines, 0 if mismatches == 0 else 1