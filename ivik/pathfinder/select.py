"""Selection stage: choose evidence under line and token budgets.

A selector takes a :class:`Request` and returns a :class:`Selection`; new
selectors are added to :data:`SELECTORS`.
"""

from ivik.candidates.explore import GATE_STOP
from ivik.candidates.lexicon import tokens

DEFAULT_MAX_EXPANSIONS = 256
BEAM_WIDTH = 8  #: paths of each length that are extended


def query_concepts(query):
    """Distinct query tokens minus digit-only tokens and the gate stop list."""
    out = []
    for token in tokens(query):
        if not token.isdigit() and token not in GATE_STOP and token not in out:
            out.append(token)
    return out


def covered_concepts(concepts, texts):
    """The concepts covered by some token of some text."""
    words = set()
    for text in texts:
        words.update(tokens(text))
    prefixes = {word[:4] for word in words if len(word) >= 4}
    return [c for c in concepts
            if c in words or (len(c) >= 4 and c[:4] in prefixes)]


def token_cost(text):
    return len(text.split())


class Request:
    """Selector input. ``ranked``: [(PoolLine, score)] best first."""

    def __init__(self, ranked, lines=None, token_budget=None,
                 max_expansions=DEFAULT_MAX_EXPANSIONS, concepts=(),
                 lexicon=None, query_entities=(), max_length=1):
        self.ranked = ranked
        self.lines = lines                # None: no line limit
        self.token_budget = token_budget  # None: no token limit
        self.max_expansions = max_expansions
        self.concepts = list(concepts)
        self.lexicon = lexicon
        self.query_entities = list(query_entities)
        self.max_length = max_length      # lines per path (pool hops)


class Budget:
    """The selected (line, score) pairs, never exceeding either budget."""

    def __init__(self, request):
        self.limit = request.lines
        self.token_limit = request.token_budget
        self.chosen = []
        self.tokens = 0
        self.skipped_tokens = False
        self.token_skips = 0  # lines offered but rejected for T

    def full(self):
        return self.limit is not None and len(self.chosen) >= self.limit

    def offer(self, pair):
        """Take the pair if it fits the token budget (call while not full)."""
        cost = token_cost(pair[0].text)
        if self.token_limit is not None \
                and self.tokens + cost > self.token_limit:
            self.skipped_tokens = True
            self.token_skips += 1
            return False
        self.tokens += cost
        self.chosen.append(pair)
        return True


class Selection:
    def __init__(self, request, budget, paths=(), low_value=False,
                 stopped_early=0):
        self.chosen = budget.chosen
        # Budget rejections are token skips and the lines left once the line
        # budget was reached. Lines never considered because the adaptive
        # selector stopped on low marginal value are not budget rejections
        # (pre-freeze audit): they are counted in ``stopped_early``.
        self.stopped_early = stopped_early
        self.rejected_tokens = budget.token_skips
        self.rejected_budget = (len(request.ranked) - len(budget.chosen)
                                - stopped_early)
        self.paths = list(paths)
        if budget.full() and len(budget.chosen) < len(request.ranked):
            self.stop = "line-budget"
        elif low_value:
            self.stop = "low-marginal-value"
        elif budget.skipped_tokens:
            self.stop = "token-budget"
        else:
            self.stop = "pool-exhausted"


def select_top(request):
    budget = Budget(request)
    for pair in request.ranked:
        if budget.full():
            break
        budget.offer(pair)
    return Selection(request, budget)


def _jaccard(a, b):
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def select_mmr(request):
    budget = Budget(request)
    top = max((score for _line, score in request.ranked), default=0.0)
    # [pair, relevance, token set, max similarity to the selected lines]
    remaining = [[pair, pair[1] / top if top else 0.0,
                  set(tokens(pair[0].text)), 0.0] for pair in request.ranked]
    while remaining and not budget.full():
        # max() keeps the first of equal values: ties follow rank order.
        best = max(range(len(remaining)),
                   key=lambda i: 0.7 * remaining[i][1] - 0.3 * remaining[i][3])
        pair, _relevance, words, _similarity = remaining.pop(best)
        if budget.offer(pair):
            for entry in remaining:
                entry[3] = max(entry[3], _jaccard(entry[2], words))
    return Selection(request, budget)


def _mentions(request):
    """Per ranked position, the entities the line mentions."""
    return [request.lexicon.mentions(line.text)
            for line, _score in request.ranked]


def _path_record(request, mentions, path):
    """Trace record of one path (``path``: ranked positions)."""
    pairs = [request.ranked[i] for i in path]
    entities = []
    for i in path:
        entities.extend(e for e in mentions[i] if e not in entities)
    return {"refs": [line.ref for line, _score in pairs],
            "entities": entities,
            "concepts": covered_concepts(
                request.concepts, [line.text for line, _score in pairs]),
            "score": sum(score for _line, score in pairs)}


def _path_key(entry):
    """Covered concepts desc, length asc, summed score desc, refs asc."""
    _path, record = entry
    return (-len(record["concepts"]), len(record["refs"]), -record["score"],
            record["refs"])


def _search_paths(request):
    """Beam search by length: [(positions, record)] in generation order."""
    mentions = _mentions(request)
    query = set(request.query_entities)
    everything = range(len(request.ranked))
    if query:
        extensions = ((i,) for i in everything
                      if query.intersection(mentions[i]))
    else:
        extensions = ((i,) for i in everything
                      if request.ranked[i][0].hop == 0)
    generated = []
    for length in range(1, request.max_length + 1):
        level = []
        for path in extensions:
            if len(generated) >= request.max_expansions:
                return generated
            entry = (path, _path_record(request, mentions, path))
            generated.append(entry)
            level.append(entry)
        if not level or length == request.max_length:
            break
        beam = [path for path, _record in
                sorted(level, key=_path_key)[:BEAM_WIDTH]]
        extensions = (
            path + (i,) for path in beam for i in everything
            if i not in path
            and not set(mentions[path[-1]]).isdisjoint(mentions[i]))
    return generated


def select_path(request):
    budget = Budget(request)
    taken = set()
    paths = _search_paths(request)
    for path, _record in sorted(paths, key=_path_key):
        new = [i for i in path if i not in taken]
        if request.lines is not None \
                and len(budget.chosen) + len(new) > request.lines:
            continue
        cost = sum(token_cost(request.ranked[i][0].text) for i in new)
        if request.token_budget is not None \
                and budget.tokens + cost > request.token_budget:
            continue
        for i in new:
            budget.offer(request.ranked[i])
            taken.add(i)
    for i, pair in enumerate(request.ranked):
        if budget.full():
            break
        if i not in taken:
            budget.offer(pair)
    return Selection(request, budget,
                     paths=[record for _path, record in paths])


def select_adaptive(request):
    budget = Budget(request)
    covered = set()
    mentioned = set()
    low_value = False
    stopped_early = 0
    for position, pair in enumerate(request.ranked):
        if budget.full():
            break
        concepts = set(covered_concepts(request.concepts, [pair[0].text]))
        entities = set(request.lexicon.mentions(pair[0].text))
        if budget.chosen and concepts <= covered and entities <= mentioned:
            low_value = True
            stopped_early = len(request.ranked) - position
            break
        if budget.offer(pair):
            covered |= concepts
            mentioned |= entities
    return Selection(request, budget, low_value=low_value,
                     stopped_early=stopped_early)


SELECTORS = {
    "top": select_top,
    "mmr": select_mmr,
    "path": select_path,
    "adaptive": select_adaptive,
}
