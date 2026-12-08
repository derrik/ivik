"""The symbolic control: executes stated rules and induces from examples.

It reads knowledge only from the current store documents delivered with each
question: stated ``RULE`` lines are executed directly, ``PROCEDURE`` lines
are executed step by step, a stated ``PRECEDENCE`` decides between
conflicting sources, and example-only induction fits a hidden rule by
enumerating candidate rules over the delivered examples.
"""

import re

_RULE = re.compile(r"RULE pack=([a-z0-9-]+): result = \(input \* (\d+)\) \+ (\d+)")
_PROCEDURE = re.compile(r"PROCEDURE pack=([a-z0-9-]+): (.+)")
_STEP = re.compile(r"step (add|subtract|multiply) (\d+)")
_EXAMPLE = re.compile(r"example pack=([a-z0-9-]+) input=(\d+) output=(\d+)")
_PRECEDENCE = re.compile(r"PRECEDENCE: ([a-z0-9-]+) over ([a-z0-9-]+)")

#: The enumeration space of the inducer; the true rules of every generated
#: world lie inside it and are uniquely determined by three examples.
_MULTIPLIERS = range(0, 65)
_OFFSETS = range(0, 257)


def _parse(documents):
    rules, procedures, examples = {}, {}, {}
    for text in documents.values():
        for line in text.splitlines():
            match = _RULE.fullmatch(line)
            if match:
                rules[match.group(1)] = (int(match.group(2)),
                                         int(match.group(3)))
                continue
            match = _PROCEDURE.fullmatch(line)
            if match:
                steps = [(op, int(value)) for op, value in
                         _STEP.findall(match.group(2))]
                procedures[match.group(1)] = steps
                continue
            match = _EXAMPLE.fullmatch(line)
            if match:
                examples.setdefault(match.group(1), []).append(
                    (int(match.group(2)), int(match.group(3))))
    return rules, procedures, examples


def _apply(rule, value):
    multiplier, offset = rule
    return multiplier * value + offset


def _induce(examples):
    """Enumerative induction: the first (multiplier, offset) fitting all."""
    for multiplier in _MULTIPLIERS:
        for offset in _OFFSETS:
            if all(multiplier * seen + offset == expected
                   for seen, expected in examples):
                return multiplier, offset
    raise ValueError("no rule fits the delivered examples")


def answer(question, documents):
    """The symbolic answer to one question from the delivered documents."""
    packs = re.findall(r"pack=([a-z0-9-]+)", question)
    match = re.search(r"input=(\d+)", question)
    number = int(match.group(1)) if match else None
    rules, procedures, examples = _parse(documents)

    if "precedence" in question:
        winner = None
        for text in documents.values():
            found = _PRECEDENCE.search(text)
            if found:
                winner = found.group(1)
                break
        if winner is None or winner not in rules or number is None:
            return None
        return str(_apply(rules[winner], number))

    if "hidden rule" in question:
        if not packs or packs[0] not in examples or number is None:
            return None
        return str(_apply(_induce(examples[packs[0]]), number))

    if "procedure" in question:
        if not packs or packs[0] not in procedures or number is None:
            return None
        value = number
        for op, operand in procedures[packs[0]]:
            value = {"add": lambda v: v + operand,
                     "subtract": lambda v: v - operand,
                     "multiply": lambda v: v * operand}[op](value)
        return str(value)

    if len(packs) >= 2:
        # Composition: the first pack's rule feeds the second pack's rule.
        if number is None or packs[0] not in rules or packs[1] not in rules:
            return None
        return str(_apply(rules[packs[1]], _apply(rules[packs[0]], number)))

    if packs and packs[0] in rules and number is not None:
        return str(_apply(rules[packs[0]], number))
    return None