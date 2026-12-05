"""Tests for the Chronicle frozen protocol, plan builder and audit (T1)."""

import contextlib
import io
import json
import os
import shutil
import tempfile
import unittest

from ivik.cli import main
from ivik.runner import chronicle


def run_cli(*argv, environ=None):
    out, err = io.StringIO(), io.StringIO()
    saved = dict(os.environ)
    if environ is not None:
        for key, value in environ.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(argv))
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return code, out.getvalue().splitlines(), err.getvalue()


class ProtocolTests(unittest.TestCase):
    def test_default_protocol_is_frozen_and_valid(self):
        protocol = chronicle.load_protocol()
        ok, detail = chronicle.check_protocol(protocol)
        self.assertTrue(ok, detail)
        self.assertEqual(protocol["worlds"], chronicle.protocol_seeds(10))
        self.assertEqual(protocol["arms"][0], "none")
        self.assertEqual(protocol["arms"][-1], "corpus")
        self.assertEqual(len(protocol["contrasts"]), 6)
        classes = [c["class"] for c in protocol["contrasts"]]
        self.assertEqual(classes.count("preregistered"), 5)
        self.assertEqual(classes.count("exploratory"), 1)
        exploratory = [c for c in protocol["contrasts"]
                       if c["class"] == "exploratory"][0]
        self.assertEqual(exploratory["a"], "pkg:dense-bge-small@T256")
        self.assertEqual(exploratory["b"], "pkg:sqlite-bm25@T256")

    def test_candidate_source_hash_matches_protocol(self):
        protocol = chronicle.load_protocol()
        self.assertEqual(chronicle.candidate_source_sha256(),
                         protocol["candidate_source_sha256"])

    def test_altered_source_hash_fails_audit(self):
        protocol = chronicle.load_protocol()
        protocol["candidate_source_sha256"] = "0" * 64
        temporary = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, temporary, True)
        path = os.path.join(temporary, "protocol.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(protocol, handle)
        home = os.path.join(temporary, "home")
        code, lines, err = run_cli(
            "validate-benchmark", "--chronicle", "--protocol", path,
            "--worlds", "1",
            environ={"IVIK_HOME": home, "IVIK_MODEL_DIR": home + "/models",
                     "IVIK_LLM_API_KEY": None, "HOME": temporary})
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("CHECK candidate_sources fail")
                            for line in lines), lines)
        self.assertEqual(lines[-1], "AUDIT fail")


class AuditCliTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.temporary, True)
        self.environ = {"HOME": self.temporary,
                        "IVIK_HOME": os.path.join(self.temporary, "home"),
                        "IVIK_MODEL_DIR": os.path.join(self.temporary, "models"),
                        "IVIK_EMBED_DEVICE": "cpu",
                        "IVIK_LLM_API_KEY": None}

    def test_ac1_audit_passes(self):
        code, lines, err = run_cli("validate-benchmark", "--chronicle",
                                   "--worlds", "1", environ=self.environ)
        self.assertEqual(code, 0, err)
        names = [line.split()[1] for line in lines if line.startswith("CHECK")]
        self.assertEqual(names, ["protocol", "candidate_sources", "worlds",
                                 "archives", "budgets", "isolation",
                                 "accounting", "tokenizer", "credentials"])
        statuses = {line.split()[1]: line.split()[2] for line in lines
                    if line.startswith("CHECK")}
        self.assertEqual(statuses["tokenizer"], "skip")
        self.assertTrue(all(statuses[name] == "pass" for name in names
                            if name != "tokenizer"))
        accounting = [line for line in lines if line.startswith("CHECK accounting")][0]
        self.assertIn("answerable=24 unanswerable=5 contradictory=0", accounting)
        self.assertEqual(lines[-1], "AUDIT pass")

    def test_ac3_credential_leak_fails_without_leaking_the_secret(self):
        directory = os.path.join(self.environ["IVIK_HOME"], "chronicle")
        os.makedirs(directory)
        secret = "sk-ant-supersecretvalue"
        with open(os.path.join(directory, "notes.txt"), "w",
                  encoding="utf-8") as handle:
            handle.write("api key: %s\n" % secret)
        environ = dict(self.environ, IVIK_LLM_API_KEY=secret)
        code, lines, err = run_cli("validate-benchmark", "--chronicle",
                                   "--worlds", "1", environ=environ)
        self.assertEqual(code, 1)
        self.assertTrue(any(line.startswith("CHECK credentials fail")
                            for line in lines), lines)
        self.assertEqual(lines[-1], "AUDIT fail")
        self.assertNotIn(secret, "\n".join(lines) + err)

    def test_worlds_range_error(self):
        for worlds in ("0", "11"):
            code, lines, err = run_cli("validate-benchmark", "--chronicle",
                                       "--worlds", worlds, environ=self.environ)
            self.assertEqual(code, 2)
            self.assertEqual(err, "error: --worlds must be between 1 and 10\n")
            self.assertEqual(lines, [])

    def test_fixed_settings_error(self):
        code, lines, err = run_cli("validate-benchmark", "--chronicle",
                                   "--world", "/tmp/world",
                                   environ=self.environ)
        self.assertEqual(code, 2)
        self.assertEqual(err, "error: settings are fixed by --chronicle\n")

    def test_legacy_mode_still_requires_its_options(self):
        code, lines, err = run_cli("validate-benchmark", environ=self.environ)
        self.assertEqual(code, 2)
        self.assertIn("the following arguments are required", err)


class PlanBuilderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.mkdtemp()
        cls.study = os.path.join(cls.temporary, "eval-943788608")
        chronicle.rebuild_study("943788608", cls.study)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.temporary, ignore_errors=True)

    def test_rebuilt_world_matches_manifest(self):
        built = chronicle.read_json(os.path.join(self.study, "study.json"))
        manifest = chronicle.read_json(os.path.join(
            chronicle.ROOT, "samples", "experiment-005", "005d", "evaluation",
            "studies", "eval-943788608", "study.json"))
        self.assertEqual(built, manifest)

    def test_item_order_and_evidence_classes(self):
        studies = {"943788608": self.study}
        raw = os.path.join(chronicle.ROOT,
                           "samples", "experiment-005", "005d", "evaluation", "raw")
        arms = ["none", "pkg:sqlite-bm25@T256", "pkg:dense-bge-small@T256"]
        items = chronicle.build_items(studies, raw, arms)
        self.assertEqual(len(items), 29 * 3)
        keys = [(item["seed"], item["question"]["id"], item["arm"])
                for item in items]
        self.assertEqual(keys, sorted(keys, key=lambda k: (k[0], k[1],
                                                           arms.index(k[2]))))
        for item in items:
            available = item["answer"]["available"]
            if item["arm"] == "none":
                self.assertEqual(item["evidence"],
                                 "absent" if available else "n/a")
            else:
                self.assertIn(item["evidence"],
                              ("complete", "partial", "absent", "n/a"))
                if not available:
                    self.assertEqual(item["evidence"], "n/a")

    def test_corpus_arm_comes_last_on_first_worlds_only(self):
        studies = {"943788608": self.study, "1976834704": self.study,
                   "304542492": self.study}
        raw = os.path.join(chronicle.ROOT,
                           "samples", "experiment-005", "005d", "evaluation", "raw")
        items = chronicle.build_items(studies, raw, ["none", "corpus"],
                                      corpus_worlds=2)
        corpus_items = [item for item in items if item["arm"] == "corpus"]
        self.assertEqual(len(corpus_items), 29 * 2)
        self.assertEqual({item["seed"] for item in corpus_items},
                         {"943788608", "1976834704"})
        last_non_corpus = max(i for i, item in enumerate(items)
                              if item["arm"] != "corpus")
        first_corpus = min(i for i, item in enumerate(items)
                           if item["arm"] == "corpus")
        self.assertLess(last_non_corpus, first_corpus)

    def test_estimate_and_worst_case_figures(self):
        # estimated ((bytes/3.6+40)*in+30*out)/1e6, worst (bytes*in+256*out)/1e6
        self.assertAlmostEqual(
            chronicle.estimate_call(3600.0, 3.0, 15.0),
            ((1000.0 + 40) * 3.0 + 30 * 15.0) / 1e6)
        self.assertAlmostEqual(
            chronicle.worst_call(3600.0, 3.0, 15.0),
            (3600.0 * 3.0 + 256 * 15.0) / 1e6)

    def test_oracle_arm_needs_the_tokenizer(self):
        studies = {"943788608": self.study}
        raw = os.path.join(chronicle.ROOT,
                           "samples", "experiment-005", "005d", "evaluation", "raw")
        with self.assertRaises(chronicle.ChronicleError):
            chronicle.build_items(studies, raw, ["oracle@T256"])


if __name__ == "__main__":
    unittest.main()