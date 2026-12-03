"""T2: embedding model registry, manifest verification and unavailability.

Covers list-models output, fetch-model from a local source (manifest content
and stdout), artifact-verification reasons used by list-retrievers, and the
documented fetch errors. Standard library only; torch/transformers are never
imported.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


class ModelCliTestCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.models = self.root / "models"
        self.models.mkdir()
        self.env = dict(os.environ, IVIK_HOME=str(self.root / "home"),
                        IVIK_MODEL_DIR=str(self.models),
                        IVIK_EMBED_DEVICE="cpu")

    def cli(self, *args, check=0):
        result = subprocess.run(
            [sys.executable, "ivik.py", *map(str, args)],
            cwd=str(REPO), env=self.env, capture_output=True, text=True,
            timeout=60)
        if check is not None:
            self.assertEqual(result.returncode, check,
                             "stderr: %s stdout: %s" % (result.stderr, result.stdout))
        return result

    def listed_files(self, key):
        line = next(line for line in self.cli("list-models").stdout.splitlines()
                    if line.startswith("MODEL %s " % key))
        return re.search(r" files=(\S+)", line)[1].split(",")

    def make_source(self, key, name="source", skip=()):
        source = self.root / name
        for name_ in self.listed_files(key):
            if name_ in skip:
                continue
            path = source / name_
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("content of %s" % name_, encoding="utf-8")
        return source


class TestRegistry(ModelCliTestCase):
    def test_list_models_order_and_fields(self):
        lines = self.cli("list-models").stdout.splitlines()
        self.assertEqual([line.split()[1] for line in lines],
                         ["hash", "minilm", "bge-small", "qwen3-0.6b"])
        self.assertIn("MODEL hash repo=- revision=- dim=256 pooling=hashing "
                      "normalize=l2 query_prefix=no files=- status=builtin",
                      lines)
        by_key = {line.split()[1]: line for line in lines}
        for key, repo, dim, pooling, prefix in (
                ("minilm", "sentence-transformers/all-MiniLM-L6-v2", 384, "mean", "no"),
                ("bge-small", "BAAI/bge-small-en-v1.5", 384, "cls", "yes"),
                ("qwen3-0.6b", "Qwen/Qwen3-Embedding-0.6B", 1024, "last-token", "yes")):
            line = by_key[key]
            self.assertIn("repo=%s" % repo, line)
            self.assertIn("dim=%d pooling=%s" % (dim, pooling), line)
            self.assertIn("normalize=l2", line)
            self.assertIn("query_prefix=%s" % prefix, line)
            revision = re.search(r" revision=(\S+)", line)[1]
            self.assertTrue(revision == "unpinned"
                            or re.fullmatch(r"[0-9a-f]{40}", revision),
                            revision)

    def test_missing_when_model_dir_empty(self):
        for key in ("minilm", "bge-small", "qwen3-0.6b"):
            line = next(l for l in self.cli("list-models").stdout.splitlines()
                        if l.startswith("MODEL %s " % key))
            self.assertIn("status=missing", line)


class TestFetch(ModelCliTestCase):
    def test_fetch_local_writes_manifest_and_prints_digest(self):
        source = self.make_source("minilm")
        result = self.cli("fetch-model", "--model", "minilm", "--source", source)
        names = self.listed_files("minilm")
        manifest_path = self.models / "minilm" / "manifest.json"
        digest = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        self.assertEqual(result.stdout.splitlines(),
                         ["FETCHED minilm files=%d manifest=%s" % (len(names), digest)])
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["model"], "minilm")
        self.assertEqual(manifest["repo"], "sentence-transformers/all-MiniLM-L6-v2")
        self.assertEqual(manifest["source"], "local")
        self.assertEqual(set(manifest["files"]), set(names))
        for name in names:
            copied = self.models / "minilm" / "files" / name
            self.assertEqual(manifest["files"][name],
                             hashlib.sha256(copied.read_bytes()).hexdigest())
        line = next(l for l in self.cli("list-models").stdout.splitlines()
                    if l.startswith("MODEL minilm "))
        self.assertIn("status=verified", line)

    def test_fetch_unknown_model(self):
        result = self.cli("fetch-model", "--model", "nope", check=2)
        self.assertEqual(result.stderr, "error: unknown model: nope\n")

    def test_fetch_hash_needs_no_artifacts(self):
        result = self.cli("fetch-model", "--model", "hash", check=2)
        self.assertEqual(result.stderr, "error: model needs no artifacts: hash\n")

    def test_fetch_source_missing_file_writes_no_manifest(self):
        source = self.make_source("minilm", skip=("model.safetensors",))
        result = self.cli("fetch-model", "--model", "minilm", "--source", source,
                          check=2)
        self.assertEqual(result.stderr,
                         "error: source missing file: model.safetensors\n")
        self.assertFalse((self.models / "minilm" / "manifest.json").exists())

    def test_hub_fetch_requires_pinned_revision(self):
        from ivik.retrieval import models
        spec = models.BY_KEY["bge-small"]
        if re.fullmatch(r"[0-9a-f]{40}", spec.revision or ""):
            self.skipTest("revision is pinned in this checkout")
        result = self.cli("fetch-model", "--model", "bge-small", check=2)
        self.assertEqual(result.stderr,
                         "error: model revision not pinned: bge-small\n")


class TestAvailability(ModelCliTestCase):
    def test_empty_model_dir_reason(self):
        lines = self.cli("list-retrievers").stdout.splitlines()
        self.assertIn("RETRIEVER dense-minilm architecture=dense model=minilm "
                      "status=unavailable: model artifacts missing: minilm", lines)
        self.assertIn("RETRIEVER hybrid-qwen3-0.6b architecture=hybrid "
                      "model=qwen3-0.6b status=unavailable: model artifacts "
                      "missing: qwen3-0.6b", lines)

    def test_modified_file_breaks_verification(self):
        source = self.make_source("minilm")
        self.cli("fetch-model", "--model", "minilm", "--source", source)
        victim = self.models / "minilm" / "files" / "config.json"
        victim.write_text("tampered", encoding="utf-8")
        lines = self.cli("list-retrievers").stdout.splitlines()
        self.assertIn("RETRIEVER dense-minilm architecture=dense model=minilm "
                      "status=unavailable: model artifacts do not match "
                      "manifest: minilm", lines)
        line = next(l for l in self.cli("list-models").stdout.splitlines()
                    if l.startswith("MODEL minilm "))
        self.assertIn("status=mismatch", line)

    def test_missing_file_breaks_verification(self):
        source = self.make_source("minilm")
        self.cli("fetch-model", "--model", "minilm", "--source", source)
        (self.models / "minilm" / "files" / "vocab.txt").unlink()
        lines = self.cli("list-retrievers").stdout.splitlines()
        self.assertIn("RETRIEVER dense-minilm architecture=dense model=minilm "
                      "status=unavailable: model artifacts missing: minilm", lines)

    def test_dependency_checked_after_artifacts(self):
        """Artifacts verified but torch absent => dependency reason (not missing)."""
        source = self.make_source("minilm")
        self.cli("fetch-model", "--model", "minilm", "--source", source)
        reason = next(l for l in self.cli("list-retrievers").stdout.splitlines()
                      if l.startswith("RETRIEVER dense-minilm "))
        try:
            import torch  # noqa: F401
            expected = "status=available"
        except ImportError:
            expected = "status=unavailable: optional dependency missing: torch"
        self.assertTrue(reason.endswith(expected), reason)

    def test_hash_and_bm25_stay_available(self):
        lines = self.cli("list-retrievers").stdout.splitlines()
        self.assertIn("RETRIEVER sqlite-bm25 architecture=bm25 model=- "
                      "status=available", lines)
        self.assertIn("RETRIEVER dense-hash architecture=dense model=hash "
                      "status=available", lines)


class TestWorkerEmbedder(ModelCliTestCase):
    def test_embed_module_imports_without_torch(self):
        """Importing the worker embedder must not require torch/transformers."""
        code = ("import sys; sys.path.insert(0, %r); "
                "import ivik.candidates.embed as e; "
                "assert 'torch' not in sys.modules; print('ok')" % str(REPO))
        result = subprocess.run([sys.executable, "-c", code], capture_output=True,
                                text=True, env=dict(os.environ, PYTHONPATH=""))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "ok")

    def test_registry_reports_dependency_not_artifacts_for_worker_launch(self):
        from ivik.retrieval import registry
        environ = dict(os.environ, IVIK_MODEL_DIR=str(self.models))
        # empty dir: artifacts reason comes first regardless of dependencies
        self.assertEqual(registry.unavailable_reason("dense-bge-small", environ),
                         "model artifacts missing: bge-small")


if __name__ == "__main__":
    unittest.main()
