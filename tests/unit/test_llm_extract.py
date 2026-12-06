"""LLM-assisted extractors (AC15/AC16): mock, local, guarded frontier."""

import json
import os
import tempfile
import types
import unittest

from ivik.knowledge import llm_extract
from ivik.knowledge.corpus import load_corpus
from ivik.knowledge.store import acquire, search

A0 = "# A\nYear: 0\nMira Holt lives in Port Avel. Mira Holt works as a weaver.\n"


def _args(**extra):
    base = dict(extractor=None, mock_script=None, estimate=False, live=False,
                max_cost_usd=None, input_price_per_mtok=None,
                output_price_per_mtok=None, model=None)
    base.update(extra)
    return types.SimpleNamespace(**base)


def _corpus(root):
    directory = os.path.join(root, "corpus")
    os.makedirs(directory)
    with open(os.path.join(directory, "a.md"), "w", encoding="utf-8") as h:
        h.write(A0)
    return directory


GOOD = json.dumps({"claims": [
    {"subject": "Mira Holt", "predicate": "lives_in", "object": "Port Avel",
     "modality": "asserted", "sentence": "Mira Holt lives in Port Avel."},
    {"subject": "Mira Holt", "predicate": "holds_office", "object": "queen",
     "modality": "asserted", "sentence": "Mira Holt is a queen."}]})


class ReplyValidationTests(unittest.TestCase):
    def test_malformed_replies_raise(self):
        for text in ("not json", "[1, 2]", '{"claims": {}}',
                     '{"claims": [{"subject": "x"}]}',
                     '{"claims": [{"subject": "Mira Holt", "predicate": '
                     '"lives_in", "object": "Port Avel", "modality": '
                     '"unclear", "sentence": "x."}]}'):
            with self.assertRaises(ValueError):
                llm_extract.parse_reply(text)

    def test_valid_reply_parses(self):
        claims = llm_extract.parse_reply(GOOD)
        self.assertEqual(len(claims), 2)


class MockExtractorTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.corpus = _corpus(self.root)
        self.store = os.path.join(self.root, "store")
        self.script = os.path.join(self.root, "script.json")
        with open(self.script, "w", encoding="utf-8") as h:
            h.write(json.dumps([GOOD]))

    def test_unprovenanced_claim_rejected_fact_kept(self):
        source = llm_extract.make_extractor("mock-llm", _args(mock_script=self.script))
        path, info = acquire(self.corpus, self.store, "mock-llm",
                             extract=source.extract)
        self.assertEqual((source.malformed, source.unprovenanced), (0, 1))
        self.assertEqual(info["claims"], 1)
        lines = search(self.store, "Mira Holt")
        self.assertIn("FACT lives_in Port Avel from=0 sources=a.md:3", lines)

    def test_non_json_reply_counts_malformed(self):
        with open(self.script, "w", encoding="utf-8") as h:
            h.write(json.dumps(["this is not JSON"]))
        source = llm_extract.make_extractor("mock-llm", _args(mock_script=self.script))
        acquire(self.corpus, self.store, "mock-llm", extract=source.extract)
        self.assertEqual((source.malformed, source.unprovenanced), (1, 0))

    def test_missing_script_errors(self):
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            llm_extract.make_extractor("mock-llm", _args())
        self.assertEqual(str(caught.exception),
                         "mock-llm extractor requires --mock-script")

    def test_cache_replay_avoids_second_call(self):
        source = llm_extract.make_extractor("mock-llm", _args(mock_script=self.script))
        acquire(self.corpus, self.store, "mock-llm", extract=source.extract)
        # A changed script must not matter: the cached reply is replayed.
        with open(self.script, "w", encoding="utf-8") as h:
            h.write(json.dumps(["garbage"]))
        source = llm_extract.make_extractor("mock-llm", _args(mock_script=self.script))
        _, info = acquire(self.corpus, self.store, "mock-llm",
                          extract=source.extract)
        self.assertEqual(info["claims"], 1)
        self.assertEqual((source.malformed, source.unprovenanced), (0, 0))
        self.assertEqual(info["update"],
                         {"added": 0, "changed": 0, "removed": 0,
                          "unchanged": 1})


class LocalExtractorTests(unittest.TestCase):
    def test_missing_url_errors(self):
        os.environ.pop("IVIK_LOCAL_LLM_URL", None)
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            llm_extract.make_extractor("local-llm", _args())
        self.assertEqual(str(caught.exception), "IVIK_LOCAL_LLM_URL is not set")

    def test_transport_failure_is_unreachable_and_writes_nothing(self):
        os.environ["IVIK_LOCAL_LLM_URL"] = "http://127.0.0.1:9/chat"
        self.addCleanup(os.environ.pop, "IVIK_LOCAL_LLM_URL", None)
        root = tempfile.mkdtemp()
        corpus = _corpus(root)
        store = os.path.join(root, "store")
        source = llm_extract.make_extractor("local-llm", _args())
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            acquire(corpus, store, "local-llm", extract=source.extract)
        self.assertEqual(str(caught.exception),
                         "local model unreachable: http://127.0.0.1:9/chat")
        self.assertFalse(os.path.exists(store))


class FrontierGuardTests(unittest.TestCase):
    def test_live_required(self):
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            llm_extract.make_extractor("frontier", _args())
        self.assertEqual(str(caught.exception),
                         "frontier extraction requires --live")

    def test_key_required(self):
        os.environ.pop("IVIK_LLM_API_KEY", None)
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            llm_extract.make_extractor("frontier", _args(live=True))
        self.assertEqual(str(caught.exception), "IVIK_LLM_API_KEY is not set")

    def test_max_cost_required(self):
        os.environ["IVIK_LLM_API_KEY"] = "sk-test"
        self.addCleanup(os.environ.pop, "IVIK_LLM_API_KEY", None)
        with self.assertRaises(llm_extract.LLMExtractError) as caught:
            llm_extract.make_extractor("frontier", _args(live=True))
        self.assertEqual(str(caught.exception),
                         "frontier extraction requires --max-cost-usd")


class EstimateTests(unittest.TestCase):
    def test_estimate_line_shape_and_no_writes(self):
        root = tempfile.mkdtemp()
        corpus = _corpus(root)
        out = os.path.join(root, "store")
        lines = llm_extract.estimate(corpus)
        self.assertEqual(len(lines), 1)
        self.assertRegex(lines[0],
                         r"^ESTIMATE extractor=frontier documents=1 "
                         r"input_tokens=\d+ estimated_usd=\d+\.\d{4} "
                         r"worst_case_usd=\d+\.\d{4} budget_usd=15\.00 "
                         r"fits=(yes|no)$")
        self.assertFalse(os.path.exists(out))

    def test_estimate_counts_every_document(self):
        root = tempfile.mkdtemp()
        corpus = _corpus(root)
        with open(os.path.join(corpus, "b.md"), "w", encoding="utf-8") as h:
            h.write("# B\nYear: 1\nRen Vale lives in Osk.\n")
        documents = load_corpus(corpus)
        line = llm_extract.estimate(corpus)[0]
        self.assertIn("documents=2", line)
        # input_tokens matches the documented formula
        import math
        expected = sum(math.ceil(len(llm_extract.build_prompt(d)
                                         .encode("utf-8")) / 3.6) + 40
                       for d in documents)
        self.assertIn("input_tokens=%d" % expected, line)


if __name__ == "__main__":
    unittest.main()