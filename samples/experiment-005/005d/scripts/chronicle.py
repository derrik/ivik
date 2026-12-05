"""Evaluator-side library for Experiment 005D (corrected study layout).

Everything here runs in the evaluator, never in a candidate worker.

* Study loading: per condition the public corpus and questions and the
  private proof hops (each hop: alternative line groups; a group: frozenset
  of (document, line) that must all be delivered).
* Token accounting (``Tokens``): the pinned Qwen3 tokenizer
  (``Qwen/Qwen3-Embedding-0.6B`` revision 97b0c614, tokenizer.json sha256
  def76fb0...b50a), without special tokens. A selection is serialized as
  delivered to a reader: for every distinct document, in order of first
  appearance, its first two lines ("# title" and "Year: N") once; then each
  selected line. Cost = sum over distinct documents of
  tokens(title + "\\n" + year line + "\\n") + sum over lines of
  tokens(text + "\\n"). The cost is additive by definition (pieces are
  tokenized separately), which keeps oracles exact.
* Packaging (``fit``): the longest prefix of a ranked selection whose
  cost is <= the budget.
* Oracles: ``min_cost(hops)`` is the minimum serialized cost (and the
  minimum line count) of any complete evidence path - one group per hop -
  restricted optionally to a reachable set of lines.
"""

import hashlib
import itertools
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), *[".."] * 4))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from ivik.narrative.contract import Access, read_document_years  # noqa: E402
from ivik.runner.narrative import _claim_groups  # noqa: E402
from ivik.validation.facts import FactIndex, derive_path  # noqa: E402
from ivik.world import index  # noqa: E402

TOKENIZER = os.path.expanduser(
    "~/.local/share/ivik/models/qwen3-0.6b/files/tokenizer.json")
TOKENIZER_SHA256 = "def76fb086971c7867b829c23a26261e38d9d74e02139253b38aeb9df8b4b50a"
TOKENIZER_ID = "Qwen/Qwen3-Embedding-0.6B@97b0c614 tokenizer.json"

CONDITIONS = ("control", "A", "B", "C", "B-delayed", "C-delayed", "v4")
ANNOTATIONS = {"B": "matched", "C": "matched", "B-delayed": "delayed",
               "C-delayed": "delayed", "v4": "delayed"}
PREDICATES = {"leader": "led_by", "residence": "lives_in",
              "control": "controlled_by", "planet": "located_on",
              "system": "in_system", "star": "star", "climate": "climate",
              "occupation": "occupation"}
MUTABLE = ("leader", "residence", "control")
SUBJECTS = {"leader": "factions", "residence": "characters",
            "control": "settlements", "system": "planets",
            "planet": "settlements", "star": "systems",
            "climate": "planets", "occupation": "characters"}
MAX_PATHS = 20000  # cap on enumerated group combinations per question


def read_json(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def documents(corpus_dir):
    out = {}
    for name in sorted(os.listdir(corpus_dir)):
        if name.endswith(".md"):
            with open(os.path.join(corpus_dir, name), encoding="utf-8") as handle:
                out[name] = handle.read()
    return out


class Tokens:
    """Pinned tokenizer with per-corpus caches of header and line costs."""

    def __init__(self, path=TOKENIZER):
        with open(path, "rb") as handle:
            digest = hashlib.sha256(handle.read()).hexdigest()
        if digest != TOKENIZER_SHA256:
            raise SystemExit("tokenizer hash mismatch: %s" % digest)
        from tokenizers import Tokenizer
        self.tokenizer = Tokenizer.from_file(path)
        self.cache = {}

    def count(self, text):
        found = self.cache.get(text)
        if found is None:
            found = len(self.tokenizer.encode(text, add_special_tokens=False).ids)
            self.cache[text] = found
        return found


class Corpus:
    """Line texts and serialized costs of one corpus."""

    def __init__(self, corpus_dir, tokens):
        self.dir = corpus_dir
        self.docs = documents(corpus_dir)
        self.lines = {n: t.split("\n") for n, t in self.docs.items()}
        self.tokens = tokens
        self.header = {n: tokens.count(ls[0] + "\n" + ls[1] + "\n")
                       for n, ls in self.lines.items()}
        self.words = sum(len(t.split()) for t in self.docs.values())
        self.total_tokens = sum(tokens.count(t) for t in self.docs.values())

    def line_cost(self, ref):
        doc, line = ref
        return self.tokens.count(self.lines[doc][line - 1] + "\n")

    def cost(self, refs):
        """Serialized cost of a selection (iterable of (doc, line))."""
        seen, total = set(), 0
        for ref in refs:
            if ref[0] not in seen:
                seen.add(ref[0])
                total += self.header[ref[0]]
            total += self.line_cost(ref)
        return total

    def fit(self, refs, budget):
        """Longest prefix of ``refs`` whose serialized cost is <= budget."""
        seen, total, out = set(), 0, []
        for ref in refs:
            add = self.line_cost(ref) + (0 if ref[0] in seen else self.header[ref[0]])
            if total + add > budget:
                break
            total += add
            seen.add(ref[0])
            out.append(ref)
        return out, total


def complete(hops, refs):
    refs = set(refs)
    covered = sum(any(group <= refs for group in groups) for groups in hops)
    if hops and covered == len(hops):
        return "complete"
    return "partial" if covered else "none"


def min_cost(corpus, hops, allowed=None):
    """(min tokens, min lines) of a complete path; None if none exists.

    ``allowed``: optional set of refs; groups not inside it are excluded
    (reach-level oracle)."""
    options = []
    for groups in hops:
        usable = [g for g in groups if allowed is None or g <= allowed]
        if not usable:
            return None
        options.append(sorted(set(usable), key=lambda g: sorted(g)))
    best_tokens, best_lines, n = None, None, 0
    for combo in itertools.product(*options):
        n += 1
        if n > MAX_PATHS:
            break
        refs = sorted(set().union(*combo))
        tokens = corpus.cost(refs)
        if best_tokens is None or tokens < best_tokens:
            best_tokens = tokens
        if best_lines is None or len(refs) < best_lines:
            best_lines = len(refs)
    return best_tokens, best_lines


class Study:
    """One corrected study: per-condition corpora, questions and proof hops."""

    def __init__(self, path, tokens):
        self.path = path
        public, private = os.path.join(path, "public"), os.path.join(path, "private")
        self.meta = read_json(os.path.join(path, "study.json"))
        self.world = read_json(os.path.join(private, "world.json"))
        self.corpus_dir = {c: os.path.join(public, c, "corpus") for c in CONDITIONS}
        self.questions = {c: read_json(os.path.join(public, c, "questions.json"))
                          for c in CONDITIONS}
        self.answers = {c: {a["id"]: a for a in read_json(
            os.path.join(private, c, "answers.json"))} for c in CONDITIONS}
        mapping = read_json(os.path.join(private, "mapping.json"))
        self.pairs = mapping
        corpora = {}
        for condition in CONDITIONS:
            key = self.meta["conditions"][condition]["corpus"]
            if key not in corpora:
                corpora[key] = Corpus(self.corpus_dir[condition], tokens)
        self.corpus = {c: corpora[self.meta["conditions"][c]["corpus"]]
                       for c in CONDITIONS}
        control = {q["id"]: q for q in self.questions["control"]}
        original = {c: {pair[c]: control[pair["control"]] for pair in mapping}
                    for c in CONDITIONS if c != "v4"}
        facts = FactIndex(self.corpus["control"].docs)
        access = {}
        for kind in ("matched", "delayed"):
            ann = {n: read_json(os.path.join(private, "annotations-" + kind, n + ".json"))
                   for n in ("entities", "claims", "evidence")}
            cond = "B" if kind == "matched" else "B-delayed"
            access[kind] = Access(ann["entities"], ann["claims"], ann["evidence"],
                                  read_document_years(self.corpus_dir[cond]))
        names = index(self.world)
        subjects = {key: {r["name"]: r["id"] for r in self.world[key]}
                    for key in set(SUBJECTS.values())}

        def template_hops(question):
            _, _, path_ = derive_path(self.world, question)
            return [[frozenset([ref]) for ref in
                     sorted(facts.support(edge, question["as_of"]))]
                    for edge in path_]

        def narrative_hops(question, acc):
            _, _, path_ = derive_path(self.world, question)
            hops = []
            for edge in path_:
                predicate = edge["predicate"]
                subject = subjects[SUBJECTS[predicate]][edge["subject"]]
                groups = []
                for claim in acc.by_sp.get((subject, PREDICATES[predicate]), ()):
                    value = claim["object"]
                    if value in names:
                        value = names[value]["name"]
                    if (not claim["truth"] or value != edge["object"]
                            or (predicate in MUTABLE
                                and claim["valid_from"] != edge["since"])):
                        continue
                    groups.extend(_claim_groups(acc, claim["claim_id"],
                                                question["as_of"]))
                hops.append(groups)
            return hops

        # condition -> qid -> hops (answerable questions only)
        self.hops = {c: {} for c in CONDITIONS}
        self.hop_count = {c: {} for c in CONDITIONS}
        for condition in CONDITIONS:
            for question in self.questions[condition]:
                answer = self.answers[condition][question["id"]]
                if not answer["available"]:
                    continue
                if condition == "v4":
                    hops = [_claim_groups(access["delayed"], claim, question["as_of"])
                            for claim in answer["proof"]]
                elif condition in ("control", "A"):
                    hops = template_hops(original[condition][question["id"]])
                else:
                    hops = narrative_hops(original[condition][question["id"]],
                                          access[ANNOTATIONS[condition]])
                self.hops[condition][question["id"]] = hops
                self.hop_count[condition][question["id"]] = len(hops)
