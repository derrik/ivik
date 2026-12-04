"""Selection stage: choose evidence under line and token budgets.

A selector takes a :class:`Request` and returns a :class:`Selection`; new
selectors are added to :data:`SELECTORS`. ``path`` and ``adaptive`` are not
implemented yet: their registry entries currently select exactly like ``top``.
"""

from ivik.candidates.explore import GATE_STOP
from ivik.candidates.lexicon import tokens

DEFAULT_MAX_EXPANSIONS = 256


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
                 lexicon=None, query_entities=()):
        self.ranked = ranked
        self.lines = lines                # None: no line limit
        self.token_budget = token_budget  # None: no token limit
        self.max_expansions = max_expansions
        self.concepts = list(concepts)
        self.lexicon = lexicon
        self.query_entities = list(query_entities)


class Budget:
    """The selected (line, score) pairs, never exceeding either budget."""

    def __init__(self, request):
        self.limit = request.lines
        self.token_limit = request.token_budget
        self.chosen = []
        self.tokens = 0
        self.skipped_tokens = False

    def full(self):
        return self.limit is not None and len(self.chosen) >= self.limit

    def offer(self, pair):
        """Take the pair if it fits the token budget (call while not full)."""
        cost = token_cost(pair[0].text)
        if self.token_limit is not None \
                and self.tokens + cost > self.token_limit:
            self.skipped_tokens = True
            return False
        self.tokens += cost
        self.chosen.append(pair)
        return True


class Selection:
    def __init__(self, request, budget, paths=(), low_value=False):
        self.chosen = budget.chosen
        # Everything left out so far is a budget rejection (token skips and
        # lines left once the line budget was reached).
        self.rejected_budget = len(request.ranked) - len(budget.chosen)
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


SELECTORS = {
    "top": select_top,
    "mmr": select_mmr,
    "path": select_top,      # hook: not implemented yet
    "adaptive": select_top,  # hook: not implemented yet
}
