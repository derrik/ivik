"""Optional local embedding inference with torch/transformers (worker side).

The inference dependencies are *optional*: ``import torch`` and
``import transformers`` happen only inside :meth:`TorchModelEmbedder.load`,
which runs solely when a model-backed retriever actually executes inside the
isolated worker. The controller refuses to start such a worker when the
artifacts are missing, do not match their manifest, or the dependency is not
importable, so importing this module itself never requires torch.

Model location and device come from the worker environment set from the
setup message: ``IVIK_MODEL_DIR`` (the verified artifact directory, the only
model path the worker may read) and ``IVIK_EMBED_DEVICE`` (``cpu``, ``cuda``
or ``auto``; auto picks cuda when torch sees one). Precision is fp32 on CPU
and the model's documented GPU precision (fp16, or bf16 for qwen3-0.6b) on
CUDA. Inference runs with gradients disabled, fixed seeds and fixed batches,
so embeddings are deterministic for the same model and device.
"""

import os

from ivik.retrieval.models import model_spec

#: Batch size for document embedding and the maximum query batch.
BATCH_SIZE = 32


class EmbedError(RuntimeError):
    pass


class TorchModelEmbedder:
    """Lazily loaded transformers embedder with the registry's pooling rules."""

    def __init__(self, model_key, batch_size=BATCH_SIZE):
        self.spec = model_spec(model_key)
        self.key = self.spec.key
        self.dim = self.spec.dim
        self.batch_size = max(1, int(batch_size))
        self._torch = None
        self._model = None
        self._tokenizer = None
        self._device = None

    # -- loading ----------------------------------------------------------

    def resolve_device(self, torch):
        requested = (os.environ.get("IVIK_EMBED_DEVICE") or "auto").strip().lower()
        if requested not in ("cpu", "cuda", "auto"):
            raise EmbedError("IVIK_EMBED_DEVICE must be cpu, cuda or auto")
        if requested == "cuda" and not torch.cuda.is_available():
            raise EmbedError("IVIK_EMBED_DEVICE=cuda but CUDA is unavailable")
        if requested == "auto":
            return "cuda" if torch.cuda.is_available() else "cpu"
        return requested

    def files_dir(self):
        model_home = os.environ.get("IVIK_MODEL_DIR")
        if not model_home:
            raise EmbedError("IVIK_MODEL_DIR is not set")
        path = os.path.join(model_home, self.key, "files")
        if not os.path.isdir(path):
            raise EmbedError("model artifacts missing: %s" % self.key)
        return path

    def load(self):
        """Import torch/transformers and load the verified artifacts once."""
        if self._model is not None:
            return
        # Required by deterministic cuBLAS kernels; set before importing torch.
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
        try:
            import torch
            from transformers import AutoModel, AutoTokenizer
        except ImportError as exc:
            raise EmbedError("optional dependency missing: %s"
                             % (exc.name or "torch"))
        torch.use_deterministic_algorithms(True)
        torch.manual_seed(0)
        self._device = self.resolve_device(torch)
        dtype = torch.float32 if self._device == "cpu" else \
            (torch.bfloat16 if self.key == "qwen3-0.6b" else torch.float16)
        path = self.files_dir()
        tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
        if tokenizer.pad_token is None:
            tokenizer.pad_token = tokenizer.eos_token
        # Deterministic batches: always pad to a fixed side.
        tokenizer.padding_side = "right"
        model = AutoModel.from_pretrained(path, torch_dtype=dtype,
                                          local_files_only=True)
        model.to(self._device)
        model.eval()
        self._torch = torch
        self._tokenizer = tokenizer
        self._model = model

    # -- embedding --------------------------------------------------------

    def _pool(self, outputs, attention_mask):
        torch = self._torch
        hidden = outputs.last_hidden_state
        pooling = self.spec.pooling
        if pooling == "mean":
            mask = attention_mask.unsqueeze(-1).to(hidden.dtype)
            summed = (hidden * mask).sum(dim=1)
            counts = mask.sum(dim=1).clamp(min=1.0)
            vector = summed / counts
        elif pooling == "cls":
            vector = hidden[:, 0]
        elif pooling == "last-token":
            # Index of the final real token per row (right padding).
            lengths = attention_mask.sum(dim=1) - 1
            rows = torch.arange(hidden.shape[0], device=hidden.device)
            vector = hidden[rows, lengths]
        else:
            raise EmbedError("unsupported pooling: %s" % pooling)
        return torch.nn.functional.normalize(vector, p=2, dim=1)

    def _encode(self, texts):
        torch = self._torch
        vectors = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start:start + self.batch_size]
            encoded = self._tokenizer(batch, padding=True, truncation=True,
                                      max_length=self.spec.max_seq,
                                      return_tensors="pt").to(self._device)
            with torch.no_grad():
                outputs = self._model(**encoded)
            pooled = self._pool(outputs, encoded["attention_mask"])
            vectors.extend(pooled.float().cpu().tolist())
        return vectors

    def embed_many(self, texts):
        """L2-normalised vectors for a batch of document texts (no prefix)."""
        if not texts:
            return []
        self.load()
        return self._encode(list(texts))

    def embed(self, text):
        return self.embed_many([text])[0]

    def embed_query(self, text):
        """Query vector; the model's instruction prefix applies to queries only."""
        prefix = self.spec.query_prefix or ""
        return self.embed_many([prefix + text])[0]
