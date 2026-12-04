"""Lexicon for the local exploration retrievers (Experiment 005).

Built from the candidate documents only (``Year <= as_of``): every document
heading (the text after ``# ``) with a trailing `` system`` removed is an
entity name; a content line ``<A> is also known as <B>.`` makes ``B`` an
alias resolving to ``A``. ``Mentions(text)`` returns the canonical names of
all names/aliases occurring case-sensitively in ``text`` with no
``[A-Za-z0-9]`` character immediately before or after; longer surfaces claim
their characters first, so a name nested in a longer matched name ('Port Zed'
in 'Port Zed North') is not also mentioned. An alias claimed for two
different entities, or equal to another entity's name, is ambiguous: it is
recorded in ``Lexicon.ambiguous`` and resolves to nothing (Experiment 005
audit fix; V3 corpora contain no aliases and no nested names). The frontier rule
orders newly discovered entities by the number of lines (or edges) that
reach them, descending, then by name ascending, and keeps at most
``BRANCHING_LIMIT`` of them.
"""

import re
import string

_TOKEN = re.compile(r"[a-z0-9]+")
_ALSO_KNOWN_AS = re.compile(r"^(.+?) is also known as (.+?)\.$")
_ALNUM = frozenset(string.ascii_letters + string.digits)
_SYSTEM_SUFFIX = " system"

#: Maximum number of entities expanded per hop.
BRANCHING_LIMIT = 8


def tokens(text):
    """Lowercase ``[a-z0-9]+`` tokens of ``text`` (duplicates kept)."""
    return _TOKEN.findall(text.lower())


def overlap(query, text):
    """Number of distinct query tokens that occur among ``text``'s tokens."""
    if isinstance(query, (set, frozenset)):
        q = query
    else:
        q = set(tokens(query))
    if not q:
        return 0
    return len(q & set(tokens(text)))


def heading_of(lines):
    """The document heading (text after ``# `` on the first line) or None."""
    if lines and lines[0].startswith("# "):
        return lines[0][2:].strip()
    return None


def canonical_name(heading):
    """Heading with a trailing ' system' removed ('Vex system' -> 'Vex')."""
    name = heading.strip()
    if name.endswith(_SYSTEM_SUFFIX):
        name = name[:-len(_SYSTEM_SUFFIX)]
    return name.strip()


def _bounded_spans(text, needle):
    """(start, end) of every occurrence of ``needle`` in ``text`` with no
    [A-Za-z0-9] immediately before or after."""
    spans = []
    if not needle:
        return spans
    start = 0
    while True:
        i = text.find(needle, start)
        if i < 0:
            return spans
        end = i + len(needle)
        before_ok = i == 0 or text[i - 1] not in _ALNUM
        after_ok = end >= len(text) or text[end] not in _ALNUM
        if before_ok and after_ok:
            spans.append((i, end))
        start = i + 1


def _occurs_bounded(text, needle):
    """True when ``needle`` occurs in ``text`` with no [A-Za-z0-9] adjacent."""
    return bool(_bounded_spans(text, needle))


class Lexicon:
    """Entity names and aliases of one as_of-filtered document set."""

    def __init__(self):
        self.names = []          # canonical names, in discovery order
        self.aliases = {}        # alias surface -> canonical name
        self.ambiguous = set()   # alias surfaces that resolve to nothing
        self._surfaces = []      # (surface, canonical), longest surface first

    def add_name(self, name):
        if name and name not in self.names:
            self.names.append(name)
            self._surfaces.append((name, name))
            self._resort()

    def add_alias(self, alias, canonical):
        if not alias or not canonical or alias == canonical \
                or alias in self.ambiguous:
            return
        if alias in self.names or (alias in self.aliases
                                   and self.aliases[alias] != canonical):
            # Claimed by two entities, or another entity's name: ambiguous.
            self.ambiguous.add(alias)
            self.aliases.pop(alias, None)
            self._surfaces = [pair for pair in self._surfaces
                              if pair[0] != alias or pair[1] == alias]
            return
        if alias not in self.aliases:
            self.aliases[alias] = canonical
            self._surfaces.append((alias, canonical))
            self._resort()

    def _resort(self):
        # Longest surface first so overlapping names match deterministically.
        self._surfaces.sort(key=lambda pair: (-len(pair[0]), pair[0]))

    def mention_details(self, text):
        """[(canonical, matched surface)] for every name/alias in ``text``."""
        found = []
        claimed = []
        for surface, canonical in self._surfaces:  # longest surface first
            free = [(a, b) for a, b in _bounded_spans(text, surface)
                    if not any(a < y and x < b for x, y in claimed)]
            if free:
                claimed.extend(free)
                found.append((canonical, surface))
        return found

    def mentions(self, text):
        """Canonical names of all names/aliases occurring in ``text``."""
        out = []
        for canonical, _surface in self.mention_details(text):
            if canonical not in out:
                out.append(canonical)
        return out


def build_lexicon(docs):
    """Lexicon over ``{name: (year, lines)}`` (already as_of-filtered)."""
    lexicon = Lexicon()
    for _doc in sorted(docs):
        _year, lines = docs[_doc]
        heading = heading_of(lines)
        if heading is not None:
            lexicon.add_name(canonical_name(heading))
    # Aliases: '<A> is also known as <B>.' resolves B to the entity A names.
    for _doc in sorted(docs):
        _year, lines = docs[_doc]
        for line in lines:
            if not line.strip() or line.startswith("# ") \
                    or line.startswith("Year:"):
                continue
            match = _ALSO_KNOWN_AS.match(line.strip())
            if not match:
                continue
            a = match.group(1).strip()
            target = lexicon.mentions(a)
            canonical = target[0] if target else a
            lexicon.add_name(canonical)
            lexicon.add_alias(match.group(2).strip(), canonical)
    return lexicon


def frontier_rule(new_texts, mentions, visited, limit=BRANCHING_LIMIT):
    """Next-hop entities from the lines added this hop (documented rule).

    New entities not yet ``visited``, found in ``new_texts``, sorted by the
    number of those lines mentioning them (descending), then name ascending;
    the first ``limit`` become the next frontier and are marked visited.
    """
    counts = {}
    for text in new_texts:
        counted = set()
        for entity in mentions(text):
            if entity in visited or entity in counted:
                continue
            counted.add(entity)
            counts[entity] = counts.get(entity, 0) + 1
    ranked = sorted(counts, key=lambda name: (-counts[name], name))
    frontier = ranked[:limit]
    visited.update(frontier)
    return frontier
