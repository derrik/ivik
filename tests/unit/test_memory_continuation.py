"""Scientific-boundary regression checks; mocks here are tests only."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ivik.acquisition.clients import request_key
from ivik.runner.memory_weaver import MeasuredReader, pack_exact, verify_bge
from ivik.runner.neural_config import _pinned_local_model, model_identities, NeuralConfigError


class MeasurementTests(unittest.TestCase):
    def test_pack_counts_complete_rendered_text(self):
        items = [{"published": 0, "text": "one"}, {"published": 10, "text": "two"}]
        count = lambda text: len(text.encode())
        first = "[Year 0] one"
        text, chosen = pack_exact(items, [0, 1], count, len(first))
        self.assertEqual((text, chosen), (first, [0]))
        self.assertLessEqual(count(text), len(first))

    def test_fake_partial_bge_manifest_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bge-small"
            root.mkdir()
            (root / "manifest.json").write_text(json.dumps({"files": {"fake": "x"}}))
            with self.assertRaises(ValueError):
                verify_bge({"IVIK_MODEL_DIR": tmp})

    def test_legacy_weaver_requires_explicit_rehearsal_opt_in(self):
        with self.assertRaises(NeuralConfigError):
            model_identities("weaver", {})
        self.assertEqual(_pinned_local_model()["model_file"], "Qwen4-35B-A3B-Q4_K_M.gguf")

    def test_live_and_cached_time_and_tokens_are_separate(self):
        identity = {"model_sha256": "a", "build": "b", "model_file": "c", "n_ctx": 100}
        with tempfile.TemporaryDirectory() as tmp:
            reader = MeasuredReader("http://127.0.0.1:1/v1/chat/completions", identity, Path(tmp))
            reply = {"outcome": "ok", "text": '{"status":"abstain","value":null}',
                     "served_model": "test", "input_tokens": 10, "output_tokens": 5,
                     "latency_ms": 10000, "cost_usd": 0}
            with patch.object(reader.client, "call", return_value=reply) as call:
                for _ in range(2):
                    reader.read({"text": "Where?", "as_of": 0, "expected": "SECRET"}, "facts")
                self.assertEqual(call.call_count, 1)
                self.assertNotIn("SECRET", str(call.call_args))
            live, cached = reader.calls
            self.assertEqual((live["live_service_ms"], cached["live_service_ms"]), (10000, 0))
            self.assertEqual(cached["cached_original_service_ms"], 10000)
            self.assertEqual(cached["live_input_tokens"], 0)
            self.assertEqual(cached["replayed_input_tokens"], 10)
            request = json.loads(next((Path(tmp) / "replies").rglob("*.json")).read_text())["request"]
            old = request_key(request)
            request["artifact_identity"]["model_sha256"] = "different"
            self.assertNotEqual(old, request_key(request))

    def test_failed_reader_is_not_an_abstention_measurement(self):
        identity = {"model_sha256": "a", "build": "b", "model_file": "c", "n_ctx": 100}
        with tempfile.TemporaryDirectory() as tmp:
            reader = MeasuredReader("http://127.0.0.1:1/v1/chat/completions", identity, Path(tmp))
            with patch.object(reader.client, "call", return_value={"outcome": "http_error_500"}):
                with self.assertRaises(RuntimeError):
                    reader.read({"text": "Where?", "as_of": 0}, "facts")
            self.assertEqual(reader.calls, [])


try:
    import torch
except ImportError:
    torch = None


@unittest.skipIf(torch is None, "optional torch dependency")
class LogitEditTests(unittest.TestCase):
    def test_decode_limit_does_not_execute_an_unused_forward(self):
        from types import SimpleNamespace
        from ivik.memory.logit import FrozenLM
        class Characters:
            eos_token_id = 0
            def encode(self, text, **_):
                return [ord(c) for c in text]
            def decode(self, tokens, **_):
                return "".join(chr(i) for i in tokens)
        lm = object.__new__(FrozenLM)
        lm.tokenizer = Characters()
        lm.forward_calls = 0
        def forward(tokens, past=None):
            lm.forward_calls += 1
            logits = torch.zeros(1, len(tokens), 128)
            logits[:, :, ord("X")] = 1
            return SimpleNamespace(logits=logits, hidden_states=[torch.zeros(1, len(tokens), 2)],
                                   past_key_values=None)
        lm.forward = forward
        result = lm.generate("Where?", max_new_tokens=1)
        self.assertEqual(result["text"], "X")
        self.assertEqual(result["forward_calls"], 1)
        self.assertEqual(lm.forward_calls, 1)
        self.assertTrue(result["truncated"])

    def test_real_logit_change_and_delete_clear_active_emission(self):
        from ivik.memory.logit import LogitMemory
        class Characters:
            def encode(self, text, **_):
                return [ord(c) for c in text]
            def decode(self, tokens, **_):
                return "".join(chr(i) for i in tokens)
        tokenizer = Characters()
        memory = LogitMemory(tokenizer)
        h = torch.tensor([1., 0.])
        memory.put("Ada", "lives_in", "Morrow", h)
        logits = torch.zeros(128)
        tokens = tokenizer.encode("Question: Where does Ada live? Answer:")
        changed, trace = memory.apply(logits, h, tokens, "hidden-logit", "Where does Ada live?")
        self.assertEqual(int(changed.argmax()), ord(" "))
        self.assertEqual(float(changed[ord(" ")]), 1.5)
        self.assertTrue(trace["changed_logit"])
        memory.remove("Ada", "lives_in")
        restored, trace = memory.apply(logits, h, tokens + [ord(" ")], "hidden-logit", "Where does Ada live?")
        self.assertTrue(torch.equal(restored, logits))
        self.assertIsNone(trace["target"])
        memory.put("Ada", "lives_in", "Morrow", h)
        near = tokenizer.encode("Question: Where does Adason live? Answer:")
        self.assertIsNone(memory.select(h, near, "hidden-logit", "")[0])


if __name__ == "__main__":
    unittest.main()
