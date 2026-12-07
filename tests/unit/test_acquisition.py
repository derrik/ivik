"""Unit tests for the 005G.2 acquisition study (offline, no model calls)."""

import json
import os
import tempfile
import unittest

from ivik.acquisition import AcquisitionError, schema
from ivik.acquisition.clients import (AnthropicClient, MockClient, PaidLedger,
                                      ReplyCache, cached_call, request_key)
from ivik.acquisition.study import (Packer, bootstrap, contrast,
                                    score_package, score_reply, sources_sha256)
from ivik.knowledge.corpus import Document


def _doc(body, year=2, name="a.md"):
    lines = ["# A", "Year: %d" % year, ""] + body
    return Document(name, "0" * 64, year, lines)


def _reply(*claims):
    return json.dumps({"claims": [dict(zip(
        ("sentence", "subject", "predicate", "object", "modality", "year"), c))
        for c in claims]})


class ParseReplyTest(unittest.TestCase):
    def setUp(self):
        self.doc = _doc(["Ada Rook keeps a house. She lives in Osk. "
                         "In year 1, the Grey Court took Osk."])

    def test_valid_claim_gets_provenance(self):
        parsed = schema.parse_reply(_reply(
            ("She lives in Osk.", "Ada Rook", "lives_in", "Osk", "asserted", None)),
            self.doc)
        self.assertEqual(len(parsed.claims), 1)
        claim = parsed.claims[0]
        self.assertEqual(claim["provenance"][0]["line"], 4)
        self.assertEqual(claim["provenance"][0]["text"], "She lives in Osk.")
        self.assertEqual(claim["effective_from"], 2)

    def test_unquoted_sentence_is_unprovenanced(self):
        parsed = schema.parse_reply(_reply(
            ("Ada lives in Osk.", "Ada Rook", "lives_in", "Osk", "asserted", None)),
            self.doc)
        self.assertEqual((len(parsed.claims), parsed.unprovenanced), (0, 1))

    def test_name_absent_from_document_is_ungrounded(self):
        parsed = schema.parse_reply(_reply(
            ("She lives in Osk.", "Ada Rooke", "lives_in", "Osk", "asserted", None)),
            self.doc)
        self.assertEqual((len(parsed.claims), parsed.ungrounded), (0, 1))

    def test_year_and_leading_the(self):
        parsed = schema.parse_reply(_reply(
            ("In year 1, the Grey Court took Osk.", "Osk", "controlled_by",
             "the Grey Court", "asserted", 1)), self.doc)
        self.assertEqual(parsed.claims[0]["object"], "Grey Court")
        self.assertEqual(parsed.claims[0]["effective_from"], 1)

    def test_future_year_falls_back_to_document_year(self):
        parsed = schema.parse_reply(_reply(
            ("In year 1, the Grey Court took Osk.", "Osk", "controlled_by",
             "Grey Court", "asserted", 9)), self.doc)
        self.assertEqual(parsed.claims[0]["effective_from"], 2)

    def test_malformed_and_invalid(self):
        self.assertTrue(schema.parse_reply("not json", self.doc).malformed)
        self.assertTrue(schema.parse_reply(None, self.doc).malformed)
        parsed = schema.parse_reply(_reply(
            ("She lives in Osk.", "Ada Rook", "dwells", "Osk", "asserted", None)),
            self.doc)
        self.assertEqual(parsed.invalid, 1)

    def test_denied_claim_is_negative(self):
        doc = _doc(["It is not true that Ada Rook lives in Osk."])
        parsed = schema.parse_reply(_reply(
            ("It is not true that Ada Rook lives in Osk.", "Ada Rook",
             "lives_in", "Osk", "denied", None)), doc)
        self.assertEqual(parsed.claims[0]["polarity"], "negative")

    def test_prompt_identity_is_stable_and_benchmark_free(self):
        self.assertEqual(schema.prompt_sha256(), schema.prompt_sha256())
        for word in ("Feina", "Traezamix", "presided", "Sworn to"):
            self.assertNotIn(word, schema.INSTRUCTION)


class CacheTest(unittest.TestCase):
    def test_cached_call_replays_and_skips_failures(self):
        calls = []

        def reply(request):
            calls.append(request)
            return '{"claims": []}'

        with tempfile.TemporaryDirectory() as tmp:
            cache = ReplyCache(tmp)
            client = MockClient(reply)
            request = client.request("sys", "user", {}, 10)
            first, cached1 = cached_call(cache, "extract", client, request)
            second, cached2 = cached_call(cache, "extract", client, request)
            self.assertEqual((cached1, cached2), (False, True))
            self.assertEqual(first, second)
            self.assertEqual(len(calls), 1)

            class Failing:
                def call(self, request):
                    return {"outcome": "http_error_500", "text": None}
            other = dict(request, user="other")
            cached_call(cache, "extract", Failing(), other)
            self.assertIsNone(cache.get("extract", other))

    def test_request_key_is_order_independent(self):
        self.assertEqual(request_key({"a": 1, "b": 2}), request_key({"b": 2, "a": 1}))


class PaidGuardTest(unittest.TestCase):
    def test_reservation_refuses_over_cap_without_calling(self):
        class Broker:
            calls = 0

            def call(self, request, timeout):
                Broker.calls += 1
                return {"response": {"text": "{}", "input_tokens": 10,
                                     "output_tokens": 5}, "outcome": "ok",
                        "latency_ms": 1.0}

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            ledger = PaidLedger(os.path.join(tmp, "ledger.json"), 15.0)
            client = AnthropicClient("m", (3.0, 15.0), 0.001, ledger, "t",
                                     broker=Broker())
            request = client.request("s" * 100, "u", {}, 256)
            reply = client.call(request)
            self.assertEqual(reply["outcome"], "budget_refused")
            self.assertEqual(Broker.calls, 0)
            client.stage_cap = 1.0
            reply = client.call(request)
            self.assertEqual(reply["outcome"], "ok")
            self.assertAlmostEqual(reply["cost_usd"], (10 * 3 + 5 * 15) / 1e6)
            self.assertAlmostEqual(PaidLedger(ledger.path, 15).spent,
                                   (10 * 3 + 5 * 15) / 1e6)

    def test_transient_errors_retry_unbilled_and_timeouts_count_worst_case(self):
        script = [{"response": None, "outcome": "provider_error",
                   "error": "HTTP 529", "latency_ms": 1.0},
                  {"response": None, "outcome": "timeout",
                   "error": "deadline", "latency_ms": 1.0},
                  {"response": {"text": "{}", "input_tokens": 10,
                                "output_tokens": 5, "stop_reason": "end_turn"},
                   "outcome": "ok", "latency_ms": 1.0}]

        class Broker:
            def call(self, request, timeout):
                return script.pop(0)

            def close(self):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            ledger = PaidLedger(os.path.join(tmp, "ledger.json"), 15.0)
            client = AnthropicClient("m", (3.0, 15.0), 1.0, ledger, "t",
                                     broker=Broker())
            request = client.request("s" * 100, "u", {}, 256)
            waits = []
            reply = client.call(request, sleep=waits.append)
            self.assertEqual(reply["outcome"], "ok")
            self.assertEqual(reply["finish_reason"], "end_turn")
            self.assertEqual(waits, [10, 30])
            # The provider error is not billed; the timeout counts its
            # worst-case reservation; the success its actual usage.
            expected = client.reservation(request) + (10 * 3 + 5 * 15) / 1e6
            self.assertAlmostEqual(client.spent, expected)
            self.assertEqual(PaidLedger(ledger.path, 15).data["calls"], 3)

    def test_missing_key_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            ledger = PaidLedger(os.path.join(tmp, "l.json"), 15.0)
            with self.assertRaises(AcquisitionError):
                AnthropicClient("m", (3, 15), 1.0, ledger, "t", environ={})


class PackageTest(unittest.TestCase):
    def test_packer_counts_rendered_lines(self):
        packer = Packer(lambda text: len(text.split()), 8)
        items = [{"text": "a b c", "published": 1},
                 {"text": "d e f", "published": 2},
                 {"text": "g", "published": 3}]
        chosen, total = packer.pack(items, [0, 1, 2])
        # "[Year 1] a b c" is 5 tokens; the second line would exceed 8.
        self.assertEqual((chosen, total), ([0], 5))
        self.assertEqual(packer.text(items, chosen), "[Year 1] a b c")

    def _question(self, ends):
        return {"proof": [{"groups": [[("d", 3, 0, 10), ("d", 3, 11, 20)]],
                           "ends": ends}]}

    def test_factual_needs_only_the_claim_sentence(self):
        question = self._question([["ada rook"], ["osk"]])
        core_only = [{"spans": [("d", 3, 11, 20)]}]
        both = [{"spans": [("d", 3, 0, 10)]}, {"spans": [("d", 3, 11, 20)]}]
        self.assertEqual(score_package(question, core_only, "He lives in Osk."),
                         (0, 1, 0))
        self.assertEqual(score_package(
            question, both, "Ada Rook keeps house. He lives in Osk."), (1, 1, 1))

    def test_interpretable_requires_question_form(self):
        question = self._question([["kestrel"], ["osk"]])
        both = [{"spans": [("d", 3, 0, 10)]}, {"spans": [("d", 3, 11, 20)]}]
        self.assertEqual(score_package(
            question, both, "Ada Rook keeps house. He lives in Osk."), (1, 1, 0))


class ScoringTest(unittest.TestCase):
    def test_strict_and_lenient(self):
        question = {"answerable": True, "expected": "Grey Court",
                    "accepted": ["Grey Court", "Ashen Hand"]}
        reply = {"outcome": "ok", "text": '{"status":"answer","value":"Ashen Hand"}'}
        self.assertEqual(score_reply(question, reply)[2:], (0, 1))
        reply = {"outcome": "ok", "text": "oops"}
        self.assertEqual(score_reply(question, reply)[0], "malformed")
        unavailable = {"answerable": False, "expected": None, "accepted": []}
        reply = {"outcome": "ok", "text": '{"status":"abstain","value":null}'}
        self.assertEqual(score_reply(unavailable, reply)[2:], (1, 1))


class StatisticsTest(unittest.TestCase):
    def test_bootstrap_is_deterministic(self):
        data = [(5, 10), (7, 10), (6, 10)]
        self.assertEqual(bootstrap(data, 200), bootstrap(data, 200))
        est, lo, hi = bootstrap(data, 200)
        self.assertAlmostEqual(est, 0.6)
        self.assertLessEqual(lo, est)
        self.assertGreaterEqual(hi, est)

    def test_contrast_pairs_answerable_rows(self):
        def rows(values):
            return {"rows": [{"answerable": 1, "strict": v} for v in values]
                    + [{"answerable": 0, "strict": 1}]}
        results = [{"arms": {"a": rows([1, 1]), "b": rows([0, 1])}},
                   {"arms": {"a": rows([1, 0]), "b": rows([0, 0])}}]
        config = {"arms": ["a", "b"], "bootstrap_replicates": 100}
        found = contrast("x", "accuracy", "a", "b", results, config)
        self.assertAlmostEqual(found["delta"], 0.5)

    def test_sources_hash_is_stable(self):
        self.assertEqual(sources_sha256(), sources_sha256())


if __name__ == "__main__":
    unittest.main()
