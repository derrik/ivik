"""The deterministic reader: a symbolic executor of the stated rules.

The reader is given a question text and the evidence lines delivered to it
(and nothing else: no expected answers, no gold labels, no workload names).
It parses the question against its stated-rule templates, extracts the rule
it needs from the evidence lines and executes it symbolically.  It abstains
(``None``) on questions it has no executor for -- the induction series
questions, whose packs state only examples -- and whenever the rule it needs
is missing from the evidence.  Answers are normalized before comparison:
stripped, whitespace collapsed, one trailing '.' removed, casefolded.
"""

import re

#: Question templates the reader can execute (development and held-out sets).
_QUESTIONS = (
    ("rule", re.compile(r"Apply the (?P<a>.+?) rule to (?P<n>\d+)\.")),
    ("rule", re.compile(r"Use the (?P<a>.+?) rule on input (?P<n>\d+)\.")),
    ("procedural", re.compile(
        r"Execute the (?P<a>.+?) procedure from the beginning\. What is the "
        r"counter value at the end\?")),
    ("procedural", re.compile(
        r"Following the (?P<a>.+?) procedure to the end, what does the "
        r"counter read\?")),
    ("synthetic", re.compile(r"In (?P<a>.+?), what is the plural of "
                             r"(?P<w>[A-Za-z]+)\?")),
    ("synthetic", re.compile(r"What plural does (?P<a>.+?) give for "
                             r"(?P<w>[A-Za-z]+)\?")),
    ("simulation", re.compile(r"Where is the (?P<a>.+?) token after "
                              r"(?P<k>\d+) turns\?")),
    ("simulation", re.compile(r"After (?P<k>\d+) turns, what position does "
                              r"the (?P<a>.+?) token occupy\?")),
    ("counter", re.compile(r"According to the (?P<a>.+?) almanac, what is the "
                           r"gravity constant\?")),
    ("counter", re.compile(r"What gravity constant does the (?P<a>.+?) "
                           r"almanac record\?")),
)

# Stated rules the reader can execute from evidence lines.
_RULE = re.compile(r"The ([A-Za-z]+) rule maps an input to (\d+) times the "
                   r"input plus (\d+)\.")
_BEGINS = re.compile(r"The ([A-Za-z]+) procedure begins at ([A-Za-z]+)\.")
_ONCE = re.compile(r"Once ([A-Za-z]+) is reached, go to ([A-Za-z]+)\.")
_GAINS = re.compile(r"At ([A-Za-z]+), the counter gains (\d+)\.")
_PLURAL = re.compile(r"In ([A-Za-z]+), the plural of a word ending in (.) "
                     r"adds ([A-Za-z]+) after it\.")
_START = re.compile(r"The ([A-Za-z]+) grid starts the token at position "
                    r"\((\d+), (\d+)\)\.")
_MOVE = re.compile(r"Each turn, the ([A-Za-z]+) token moves (\d+) east and "
                   r"(\d+) north\.")
_ALMANAC = re.compile(r"The ([A-Za-z]+) almanac records the gravity constant "
                      r"as ([A-Za-z0-9.]+)\.")


def normalize(text):
    """Strip, collapse whitespace, drop one trailing '.', casefold."""
    if text is None:
        return None
    text = " ".join(text.split())
    if text.endswith("."):
        text = text[:-1]
    return text.casefold()


def _procedural(a, evidence):
    start = None
    edges, gains = {}, {}
    for text in evidence:
        match = _BEGINS.fullmatch(text)
        if match and match.group(1) == a:
            start = match.group(2)
            continue
        match = _ONCE.fullmatch(text)
        if match:
            edges[match.group(1)] = match.group(2)
            continue
        match = _GAINS.fullmatch(text)
        if match:
            gains[match.group(1)] = int(match.group(2))
    if start is None:
        return None
    current, total, seen = start, 0, set()
    while current is not None and current not in seen:
        seen.add(current)
        if current in gains:
            total += gains[current]
        current = edges.get(current)
    return str(total)


def _synthetic(a, w, evidence):
    for text in evidence:
        match = _PLURAL.fullmatch(text)
        if match and match.group(1) == a:
            if w.endswith(match.group(2)):
                return w + match.group(3)
            return None
    return None


def _simulation(a, k, evidence):
    start = move = None
    for text in evidence:
        match = _START.fullmatch(text)
        if match and match.group(1) == a:
            start = (int(match.group(2)), int(match.group(3)))
            continue
        match = _MOVE.fullmatch(text)
        if match and match.group(1) == a:
            move = (int(match.group(2)), int(match.group(3)))
    if start is None or move is None:
        return None
    return "(%d, %d)" % (start[0] + move[0] * k, start[1] + move[1] * k)


def _counter(a, evidence):
    for text in evidence:
        match = _ALMANAC.fullmatch(text)
        if match and match.group(1) == a:
            return match.group(2)
    return None


def read(question, evidence):
    """Answer ``question`` from ``evidence`` line texts, or None to abstain."""
    for kind, pattern in _QUESTIONS:
        match = pattern.fullmatch(question)
        if not match:
            continue
        groups = match.groupdict()
        if kind == "rule":
            for text in evidence:
                stated = _RULE.fullmatch(text)
                if stated and stated.group(1) == groups["a"]:
                    return str(int(stated.group(2)) * int(groups["n"])
                               + int(stated.group(3)))
            return None
        if kind == "procedural":
            return _procedural(groups["a"], evidence)
        if kind == "synthetic":
            return _synthetic(groups["a"], groups["w"], evidence)
        if kind == "simulation":
            return _simulation(groups["a"], int(groups["k"]), evidence)
        if kind == "counter":
            return _counter(groups["a"], evidence)
    return None
