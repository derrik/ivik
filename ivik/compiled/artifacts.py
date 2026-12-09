"""Per-arm compiled artifacts: compile once, reuse, invalidate, release.

Neural and prefix-cache representations are disposable: each is keyed by
``(method, documents, source SHA-256s)`` where each source SHA-256 is the
hash of a document's *current* bytes in the authoritative run store.  A
``neural`` artifact holds one document (modular knowledge states); a
``prefix-cache`` artifact holds the exact prefix of one ordered delivery
bundle, because an exact prefix cache is a cache of a specific token
sequence and cannot be assembled from independently cached documents.  An
artifact is compiled on first use and reused across questions; when a
document is revised mid-run its stale artifacts are released and marked
invalidated (so the next use compiles the new version); at the end of the
world every live artifact is released.  The manager tracks compile counts,
invalidations, compile milliseconds and the peak live artifact bytes of the
run.
"""


class ArtifactManager:
    """The artifact lifecycle of one compiling arm (prefix-cache/neural).

    ``artifacts`` is the shared report list; every compiled artifact is
    appended there as ``{seed, arm, document, source_sha256, artifact,
    artifact_sha256, bytes, compile_ms, invalidated}`` and may later be
    flagged ``invalidated``.
    """

    def __init__(self, arm, method, worker, artifacts):
        self.arm = arm
        self.method = method
        self.worker = worker
        self.artifacts = artifacts
        self.live = {}  # (method, document, source sha) -> entry
        self.compiles = 0
        self.invalidated = 0
        self.compile_ms = 0.0
        self.peak_bytes = 0

    def get(self, store_directory, seed, documents):
        """The live artifact for the ordered ``documents``' current bytes.

        Compiles on first use (keyed by the source hashes), reuses
        otherwise.
        """
        from . import store as store_io
        documents = list(documents)
        shas = [store_io.document_sha256(store_directory, name)
                for name in documents]
        key = (self.method, tuple(documents), tuple(shas))
        entry = self.live.get(key)
        if entry is not None:
            return entry
        texts = [(name, store_io.read_document(store_directory, name))
                 for name in documents]
        reply = self.worker.compile(self.method, texts)
        entry = {"seed": seed, "arm": self.arm, "documents": documents,
                 "source_sha256": shas, "artifact": reply["artifact"],
                 "artifact_sha256": reply["artifact_sha256"],
                 "bytes": reply["bytes"], "compile_ms": reply["compile_ms"],
                 "invalidated": False}
        self.artifacts.append(entry)
        self.live[key] = entry
        self.compiles += 1
        self.compile_ms += reply["compile_ms"]
        live = sum(item["bytes"] for item in self.live.values())
        self.peak_bytes = max(self.peak_bytes, live)
        return entry

    def invalidate(self, document):
        """Release every live artifact containing ``document`` after a
        revision.

        Each released artifact is released exactly once and marked
        invalidated; the next :meth:`get` compiles the new version.
        """
        for key in [key for key in self.live if document in key[1]]:
            entry = self.live.pop(key)
            entry["invalidated"] = True
            self.invalidated += 1
            self.worker.release(entry["artifact"])

    def release_all(self):
        """Release every live artifact (the end of one world)."""
        for key in sorted(self.live):
            entry = self.live.pop(key)
            self.worker.release(entry["artifact"])