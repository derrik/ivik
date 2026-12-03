"""Independent benchmark validation.

The truth re-derivation here is deliberately independent of the benchmark
generator: it parses the question *text* of each benchmark question with its
own template parser and looks the answer up in ``world.json`` (via
``ivik.world`` only).  It never imports ``ivik.benchmark.generator``.

Also provides the shared normalisation and duplicate/equivalence predicates
used both by benchmark version 2 de-duplication and by ``validate-benchmark``.
"""

import re

from ivik.world import index, state_at

CATEGORIES = ("direct", "paraphrase", "reverse", "multihop", "correction",
              "unanswerable")

_ENTITY_COLLECTIONS = ("systems", "planets", "settlements", "characters",
                       "factions")


class UnparseableQuestion(Exception):
    """Raised when question text matches no known template."""


def normalize(text):
    """N(text): lowercase, no punctuation, single spaces."""
    chars = [" " if not (ch.isalnum() or ch.isspace()) else ch
             for ch in text.lower()]
    return " ".join("".join(chars).split())


def entity_name_set(world):
    """Every entity name in the world."""
    names = set()
    for key in _ENTITY_COLLECTIONS:
        for rec in world.get(key, []):
            names.add(rec["name"])
    return names


def capitalized_names(text, names):
    """Set of world entity names appearing (case-sensitively) in ``text``.

    Multi-word names are matched as whole word sequences; longest match wins.
    """
    words = re.findall(r"[A-Za-z]+", text)
    found = set()
    i = 0
    while i < len(words):
        if i + 1 < len(words) and "%s %s" % (words[i], words[i + 1]) in names:
            found.add("%s %s" % (words[i], words[i + 1]))
            i += 2
        elif words[i] in names:
            found.add(words[i])
            i += 1
        else:
            i += 1
    return found


def is_duplicate(text1, as_of1, expected1, text2, as_of2, expected2, names):
    """True if the two questions (of one category) duplicate or are equivalent.

    Exact: equal N(question) and equal as_of.  Equivalent: equal as_of, equal
    expected answer and the same set of capitalized entity names.
    """
    if normalize(text1) == normalize(text2) and as_of1 == as_of2:
        return True
    if (as_of1 == as_of2 and expected1 == expected2
            and capitalized_names(text1, names)
            == capitalized_names(text2, names)):
        return True
    return False


# ---------------------------------------------------------------------------
# Independent truth derivation
# ---------------------------------------------------------------------------

_YEAR_PREFIX = re.compile(r"^As of year (\d+): (.*)$")

# (regex, kind, requires_year).  Order matters: more specific templates first.
_TEMPLATES = [
    (r"In which star system is the settlement where (.+) lives\?",
     "multihop_system", True),
    (r"Which faction controls the settlement where (.+) lives\?",
     "multihop_faction", True),
    (r"Who leads the (.+)\?", "leader", True),
    (r"Which person is the leader of the (.+)\?", "leader", True),
    (r"In which settlement does (.+) live\?", "residence", True),
    (r"Where does (.+) currently reside\?", "residence", True),
    (r"Which faction controls (.+)\?", "control", True),
    (r"Which faction holds control of (.+)\?", "control", True),
    (r"What type of star does the (.+) system orbit\?", "star", False),
    (r"Which kind of star is at the centre of the (.+) system\?", "star",
     False),
    (r"What is the climate of (.+)\?", "climate", False),
    (r"Which climate does the planet (.+) have\?", "climate", False),
    (r"What is the occupation of (.+)\?", "occupation", False),
    (r"What does (.+) do for a living\?", "occupation", False),
    (r"Which settlement is located on the planet (.+)\?",
     "settlement_on_planet", False),
    (r"Which star system contains the planet (.+)\?", "system_of_planet",
     False),
    (r"What is the registration code of (.+)\?", "registration_code", True),
]

_COMPILED = [(re.compile("^%s$" % pattern), kind, needs_year)
             for pattern, kind, needs_year in _TEMPLATES]


def _named(world_state, collection, name):
    for rec in world_state.get(collection, []):
        if rec["name"] == name:
            return rec
    raise UnparseableQuestion("no %s named %r" % (collection, name))


def derive_answer(world, question_text):
    """Re-derive the expected answer for ``question_text`` from ``world``.

    Raises :class:`UnparseableQuestion` when the text matches no known
    template or an entity cannot be resolved.
    """
    match = _YEAR_PREFIX.match(question_text)
    if match:
        year, body = int(match.group(1)), match.group(2)
    else:
        year, body = None, question_text
    for pattern, kind, needs_year in _COMPILED:
        m = pattern.match(body)
        if not m:
            continue
        name = m.group(1)
        if needs_year:
            if year is None:
                raise UnparseableQuestion("missing as-of year: %r"
                                          % question_text)
            state = state_at(world, year)
            ids = index(state)
            if kind == "leader":
                return ids[_named(state, "factions", name)["leader"]]["name"]
            if kind == "residence":
                return ids[_named(state, "characters", name)
                          ["residence"]]["name"]
            if kind == "control":
                return ids[_named(state, "settlements", name)
                          ["controlled_by"]]["name"]
            if kind == "multihop_system":
                home = ids[ids[_named(state, "characters", name)
                              ["residence"]]["planet"]]
                return ids[home["system"]]["name"]
            if kind == "multihop_faction":
                return ids[ids[_named(state, "characters", name)
                              ["residence"]]["controlled_by"]]["name"]
            if kind == "registration_code":
                _named(state, "characters", name)
                return "unknown"
            raise UnparseableQuestion("unknown kind %r" % kind)
        ids = index(world)
        if kind == "star":
            return _named(world, "systems", name)["star"]
        if kind == "climate":
            return _named(world, "planets", name)["climate"]
        if kind == "occupation":
            return _named(world, "characters", name)["occupation"]
        if kind == "settlement_on_planet":
            planet = _named(world, "planets", name)
            for settlement in world.get("settlements", []):
                if settlement["planet"] == planet["id"]:
                    return settlement["name"]
            raise UnparseableQuestion("no settlement on %r" % name)
        if kind == "system_of_planet":
            return ids[_named(world, "planets", name)["system"]]["name"]
        raise UnparseableQuestion("unknown kind %r" % kind)
    raise UnparseableQuestion("no template matches %r" % question_text)


# ---------------------------------------------------------------------------
# Corpus documents
# ---------------------------------------------------------------------------

_YEAR_LINE = re.compile(r"^Year:[ \t]*(\d+)[ \t]*$", re.MULTILINE)


def parse_document(text):
    """Return ``(year, text)`` for a corpus document."""
    m = _YEAR_LINE.search(text)
    return (int(m.group(1)) if m else 0), text


# ---------------------------------------------------------------------------
# Full validation
# ---------------------------------------------------------------------------

def count_unique(questions, answers, names):
    """Unique questions per category using the duplicate/equivalence rule."""
    by_category = {cat: [] for cat in CATEGORIES}
    seen = {cat: [] for cat in CATEGORIES}
    for q, a in zip(questions, answers):
        cat = q.get("category")
        by_category.setdefault(cat, []).append((q, a))
    for cat, pairs in by_category.items():
        for q, a in pairs:
            if not any(is_duplicate(q["question"], q["as_of"],
                                    a.get("expected"), other_q["question"],
                                    other_q["as_of"], other_a.get("expected"),
                                    names)
                       for other_q, other_a in seen[cat]):
                seen[cat].append((q, a))
    return {cat: len(seen[cat]) for cat in seen}


def validate_benchmark(world, questions, answers, documents, per_category):
    """Run the independent checks; return ``(lines, ok)``.

    ``documents`` is a list of raw document texts.
    """
    names = entity_name_set(world)
    docs = [parse_document(text) for text in documents]
    from .facts import FactIndex, derive_path
    facts = FactIndex({'document-%03d.md' % n: text for n, text in enumerate(documents)})
    by_id = {a.get("id"): a for a in answers}

    truth_issues = []
    for q in questions:
        answer = by_id.get(q["id"]) or {}
        expected = answer.get("expected")
        try:
            derived = derive_answer(world, q["question"])
        except UnparseableQuestion:
            truth_issues.append("ISSUE unparseable %s" % q["id"])
            continue
        if derived != expected:
            truth_issues.append("ISSUE truth %s expected=%s derived=%s"
                                % (q["id"], expected, derived))

    availability_issues = []
    for q in questions:
        answer = by_id.get(q["id"]) or {}
        as_of = q.get("as_of")
        if q.get("category") == "unanswerable":
            if answer.get("available") is not False:
                availability_issues.append("ISSUE unsupported %s" % q["id"])
            true_answer = answer.get("true_answer")
            if true_answer and any(true_answer in text for _, text in docs):
                availability_issues.append("ISSUE evidence-present %s"
                                           % q["id"])
        else:
            try:
                _, available, path = derive_path(world, q)
                supported = available and all(facts.proof(path, as_of))
            except (UnparseableQuestion, KeyError, TypeError, ValueError):
                supported = False
            if not supported or answer.get('available') is not True:
                availability_issues.append("ISSUE unsupported %s" % q["id"])

    duplicate_issues = []
    kept = {cat: [] for cat in CATEGORIES}
    actual_by_cat = {cat: 0 for cat in CATEGORIES}
    for q in questions:
        cat = q.get("category")
        actual_by_cat.setdefault(cat, 0)
        actual_by_cat[cat] += 1
        answer = by_id.get(q["id"]) or {}
        match = next((other_id for other_id, other_q, other_a in kept[cat]
                      if is_duplicate(q["question"], q["as_of"],
                                      answer.get("expected"),
                                      other_q["question"], other_q["as_of"],
                                      other_a.get("expected"), names)), None)
        if match is None:
            kept[cat].append((q["id"], q, answer))
        else:
            duplicate_issues.append("ISSUE duplicate %s of %s"
                                    % (q["id"], match))

    duplicates = len(duplicate_issues)
    actual = len(questions)
    unique = actual - duplicates
    unique_by_cat = {cat: len(kept[cat]) for cat in kept}

    lines = []
    lines.append("TRUTH checked=%d mismatches=%d"
                 % (actual, len(truth_issues)))
    lines.append("AVAILABILITY checked=%d unsupported=%d"
                 % (actual, len(availability_issues)))
    lines.append("SAMPLE requested=%d actual=%d unique=%d duplicates=%d"
                 % (len(CATEGORIES) * per_category, actual, unique,
                    duplicates))
    for cat in CATEGORIES:
        lines.append("COVERAGE %s requested=%d actual=%d unique=%d"
                     % (cat, per_category, actual_by_cat.get(cat, 0),
                        unique_by_cat.get(cat, 0)))
    lines.extend(truth_issues)
    lines.extend(availability_issues)
    lines.extend(duplicate_issues)
    ok = not (truth_issues or availability_issues or duplicate_issues)
    lines.append("VALID" if ok else "INVALID")
    return lines, ok
