"""LLM-assisted extractors: mock-llm, local-llm and guarded frontier (S5/S6).

Each extractor turns one document into a JSON reply
``{claims: [{subject, predicate, object, modality, sentence}]}``. A reply that
cannot be parsed or is not shaped like that counts the document malformed (no
claims); a claim whose ``sentence`` is not exactly a sentence of the document
counts unprovenanced and is dropped (constraint S6).
"""

import json
import math
import os
import urllib.error
import urllib.request

from ivik.knowledge import grammar
from ivik.knowledge.corpus import load_corpus, sentence_spans
from ivik.knowledge.grammar import LITERAL_PREDICATES
from ivik.knowledge.store import MODALITIES

#: The fixed extraction instruction sent to every extractor.
INSTRUCTION = (
    "You are a knowledge extractor. Read the document and extract knowledge "
    "claims about people, places and institutions. Reply with JSON only, in "
    "the form {\"claims\": [{\"subject\": \"...\", \"predicate\": \"...\", "
    "\"object\": \"...\", \"modality\": \"...\", \"sentence\": \"...\"}]}. "
    "modality is one of asserted, hedged, disputed, denied, quoted. Every "
    "claim's sentence must be a sentence of the document, quoted exactly as "
    "it appears. Use literal objects as written for occupations, titles and "
    "other non-name objects. Reply with nothing else.")

DEFAULT_INPUT_PRICE = 3.00
DEFAULT_OUTPUT_PRICE = 15.00
DEFAULT_BUDGET = 15.00
#: Worst-case output tokens reserved per call (also the ESTIMATE figure).
MAX_OUTPUT_TOKENS = 2048
#: Output tokens assumed per call in the estimated (not worst-case) figure.
ESTIMATED_OUTPUT_TOKENS = 400
CALL_TIMEOUT = 120


class LLMExtractError(Exception):
    """User-facing error for an LLM-assisted extractor."""


def build_prompt(document):
    """The full prompt text for one document."""
    return "%s\n\nDocument %s (Year: %d):\n%s" % (
        INSTRUCTION, document.name, document.year,
        "\n".join(document.lines))


def prompt_bytes(document):
    return len(build_prompt(document).encode("utf-8"))


def parse_reply(text):
    """Return the claim list of a reply, or raise ValueError (S6)."""
    if not isinstance(text, str):
        raise ValueError("reply is not text")
    try:
        data = json.loads(text)
    except ValueError:
        raise ValueError("reply is not JSON")
    if not isinstance(data, dict) or not isinstance(data.get("claims"), list):
        raise ValueError("reply is not {claims: [...]}")
    out = []
    for item in data["claims"]:
        if not isinstance(item, dict):
            raise ValueError("claim is not an object")
        for field in ("subject", "predicate", "object", "modality",
                      "sentence"):
            value = item.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("claim lacks a usable %s" % field)
        if item["modality"] not in MODALITIES:
            raise ValueError("unknown modality: %s" % item["modality"])
        out.append(item)
    return out


def sentence_provenance(sentence, document):
    """The provenance entry of ``sentence`` in ``document``, or None."""
    target = grammar.nfc(sentence)
    for number, line in document.body():
        for start, end in sentence_spans(line):
            if grammar.nfc(line[start:end]) == target:
                return {"document": document.name, "line": number,
                        "start": start, "end": end,
                        "text": line[start:end]}
    return None


def claim_from(item, document, provenance):
    """One validated store claim (fields per S4)."""
    literal = item["predicate"] in LITERAL_PREDICATES
    subject = grammar.nfc(item["subject"])
    obj = grammar.nfc(item["object"])
    return {"subject": subject, "predicate": item["predicate"],
            "object": obj, "literal": literal,
            "modality": item["modality"], "polarity": "positive",
            "effective_from": document.year, "published": document.year,
            "provenance": [provenance]}


class _Extractor:
    """Shared reply validation and rejection counters."""

    def __init__(self):
        self.malformed = 0
        self.unprovenanced = 0

    def extract(self, document, index):
        raise NotImplementedError

    def close(self):
        pass

    def _finish(self, document, text):
        """Validate one reply text; return the store claims it yields."""
        if text is None:
            self.malformed += 1
            return []
        try:
            parsed = parse_reply(text)
        except ValueError:
            self.malformed += 1
            return []
        claims = []
        for item in parsed:
            provenance = sentence_provenance(item["sentence"], document)
            if provenance is None:
                self.unprovenanced += 1
                continue
            claims.append(claim_from(item, document, provenance))
        return claims


class MockExtractor(_Extractor):
    """Replays a script of reply strings: document i gets entry i mod len."""

    def __init__(self, path):
        super().__init__()
        with open(path, encoding="utf-8") as handle:
            script = json.load(handle)
        if (not isinstance(script, list) or not script
                or not all(isinstance(entry, str) for entry in script)):
            raise LLMExtractError(
                "mock script must be a non-empty JSON list of reply strings")
        self.script = script

    def extract(self, document, index):
        return self._finish(document, self.script[index % len(self.script)]), 0


class LocalExtractor(_Extractor):
    """An OpenAI-compatible chat endpoint at IVIK_LOCAL_LLM_URL (urllib)."""

    def __init__(self):
        super().__init__()
        self.url = os.environ.get("IVIK_LOCAL_LLM_URL")
        if not self.url:
            raise LLMExtractError("IVIK_LOCAL_LLM_URL is not set")
        self.model = os.environ.get("IVIK_LOCAL_LLM_MODEL") or "local"

    def extract(self, document, index):
        body = json.dumps({
            "model": self.model,
            "messages": [{"role": "user", "content": build_prompt(document)}],
            "temperature": 0,
        }).encode("utf-8")
        request = urllib.request.Request(
            self.url, data=body, method="POST",
            headers={"Content-Type": "application/json",
                     "Accept": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=CALL_TIMEOUT) as reply:
                raw = reply.read()
        except urllib.error.HTTPError:
            # The server answered, but not with a completion: malformed.
            return self._finish(document, None), 0
        except (urllib.error.URLError, OSError):
            raise LLMExtractError("local model unreachable: %s" % self.url)
        text = None
        try:
            data = json.loads(raw.decode("utf-8", "replace"))
            text = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            text = None
        if not isinstance(text, str):
            text = None
        return self._finish(document, text), 0


class FrontierExtractor(_Extractor):
    """Paid extraction through the ivik.llm broker, cost-guarded.

    Only constructed with --live, IVIK_LLM_API_KEY and --max-cost-usd; before
    every call the worst-case reservation is checked against the budget. The
    key reaches the broker over stdin and is never written anywhere.
    """

    def __init__(self, args):
        super().__init__()
        if not getattr(args, "live", False):
            raise LLMExtractError("frontier extraction requires --live")
        self.api_key = os.environ.get("IVIK_LLM_API_KEY")
        if not self.api_key:
            raise LLMExtractError("IVIK_LLM_API_KEY is not set")
        if args.max_cost_usd is None:
            raise LLMExtractError("frontier extraction requires --max-cost-usd")
        from ivik.llm.client import Broker
        from ivik.llm.http_provider import ENDPOINTS
        from ivik.runner.frontier import Budget
        self.model = args.model or os.environ.get("IVIK_LLM_MODEL") or "frontier"
        self.input_price = (DEFAULT_INPUT_PRICE
                            if args.input_price_per_mtok is None
                            else args.input_price_per_mtok)
        self.output_price = (DEFAULT_OUTPUT_PRICE
                             if args.output_price_per_mtok is None
                             else args.output_price_per_mtok)
        self.broker = Broker(
            "openai-chat", api_key=self.api_key,
            endpoint=os.environ.get("IVIK_LLM_URL") or ENDPOINTS["openai-chat"])
        self.budget = Budget({
            "max_calls": None, "max_cost_usd": args.max_cost_usd,
            "input_price_per_mtok": self.input_price,
            "output_price_per_mtok": self.output_price,
            "max_output_tokens": MAX_OUTPUT_TOKENS})

    def extract(self, document, index):
        request = {"model": self.model, "system": INSTRUCTION,
                   "messages": [{"role": "user",
                                 "content": build_prompt(document)}],
                   "max_output_tokens": MAX_OUTPUT_TOKENS,
                   "temperature": None}
        allowed, reservation = self.budget.check(request)
        if not allowed:
            # A call the budget refuses is not made at all.
            self.malformed += 1
            return [], 0
        reply = self.broker.call(request, CALL_TIMEOUT)
        response = reply["response"]
        usage = response or {}
        cost = None
        tokens = (usage.get("input_tokens"), usage.get("output_tokens"))
        if tokens[0] is not None and tokens[1] is not None:
            cost = (tokens[0] * self.input_price
                    + tokens[1] * self.output_price) / 1e6
        self.budget.record(cost, reservation)
        text = None
        if response is not None and not response.get("refusal"):
            text = response.get("text")
        return (self._finish(document, text if isinstance(text, str) else None),
                0)

    def close(self):
        self.broker.close()


def make_extractor(name, args):
    """Build the extractor named ``name`` for ``render-corpus --acquire``."""
    if name == "mock-llm":
        if not args.mock_script:
            raise LLMExtractError("mock-llm extractor requires --mock-script")
        try:
            return MockExtractor(args.mock_script)
        except OSError as exc:
            raise LLMExtractError("cannot read mock script: %s" % exc)
    if name == "local-llm":
        return LocalExtractor()
    if name == "frontier":
        return FrontierExtractor(args)
    raise LLMExtractError("extractor not supported: %s" % name)


def estimate(corpus_dir, input_price=None, output_price=None,
             budget_usd=None):
    """The offline frontier estimate line; reads the corpus, writes nothing."""
    documents = load_corpus(corpus_dir)
    input_price = DEFAULT_INPUT_PRICE if input_price is None else input_price
    output_price = DEFAULT_OUTPUT_PRICE if output_price is None else output_price
    budget = DEFAULT_BUDGET if budget_usd is None else budget_usd
    tokens, total_bytes = 0, 0
    for document in documents:
        size = prompt_bytes(document)
        total_bytes += size
        tokens += math.ceil(size / 3.6) + 40
    estimated = (tokens * input_price
                 + ESTIMATED_OUTPUT_TOKENS * len(documents) * output_price) / 1e6
    worst = (total_bytes * input_price
             + MAX_OUTPUT_TOKENS * len(documents) * output_price) / 1e6
    return ["ESTIMATE extractor=frontier documents=%d input_tokens=%d "
            "estimated_usd=%.4f worst_case_usd=%.4f budget_usd=%.2f fits=%s"
            % (len(documents), tokens, estimated, worst, budget,
               "yes" if worst <= budget else "no")]