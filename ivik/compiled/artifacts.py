"""Per-arm compiled artifacts: compile once, reuse, invalidate, release.

Neural and prefix-cache representations are disposable: each is keyed by
``(method, document, source SHA-256)`` where the source SHA-256 is the hash
of the document's *current* bytes in the authoritative run store.  An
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

    def get(self, store_directory, seed, document):
        """The live artifact for ``document``'s current store bytes.

        Compiles on first use (keyed by the source hash), reuses otherwise.
        """
        from . import store as store_io
        sha = store_io.document_sha256(store_directory, document)
        key = (self.method, document, sha)
        entry = self.live.get(key)
        if entry is not None:
            return entry
        text = store_io.read_document(store_directory, document)
        reply = self.worker.compile(self.method, document, text)
        entry = {"seed": seed, "arm": self.arm, "document": document,
                 "source_sha256": sha, "artifact": reply["artifact"],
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
        """Release every live artifact of ``document`` after a revision.

        Each released artifact is released exactly once and marked
        invalidated; the next :meth:`get` compiles the new version.
        """
        for key in [key for key in self.live if key[1] == document]:
            entry = self.live.pop(key)
            entry["invalidated"] = True
            self.invalidated += 1
            self.worker.release(entry["artifact"])

    def release_all(self):
        """Release every live artifact (the end of one world)."""
        for key in sorted(self.live):
            entry = self.live.pop(key)
            self.worker.release(entry["artifact"])