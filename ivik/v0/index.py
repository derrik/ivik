"""Disposable BM25 retrieval index and retriever interface for IVIK V0."""

from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import tempfile
import time
from typing import Dict, List, Optional, Tuple

from ivik.v0.store import (
    RevisionRecord,
    SourceEntry,
    SourceStore,
    _ensure_private_dir,
    _fsync_dir,
)
from ivik.v0.text import segment_text, tokenize

INDEX_VERSION = 1
INDEX_FILENAME = "bm25.json"
BM25_K1 = 1.2
BM25_B = 0.75


@dataclass(frozen=True)
class RetrievalHit:
    """A single scored candidate segment from a retriever."""

    source_id: str
    revision: int
    observed: str
    kind: str
    start_line: int
    end_line: int
    turn_index: Optional[int]
    score: float


@dataclass(frozen=True)
class RetrievalResult:
    """Result returned by a Retriever over a given scope."""

    source_count: int
    segment_count: int
    candidates: List[RetrievalHit]


class Retriever(ABC):
    """Internal interface for V0 evidence retrieval backends."""

    @abstractmethod
    def search(
        self,
        store: SourceStore,
        scope: List[Tuple[SourceEntry, RevisionRecord]],
        query: str,
    ) -> RetrievalResult:
        """Search in-scope revisions for query and return ranked candidates."""


class BM25Retriever(Retriever):
    """Language-aware BM25 retriever backed by a disposable index under index/."""

    def __init__(self, k1: float = BM25_K1, b: float = BM25_B):
        self.k1 = k1
        self.b = b

    def _index_path(self, store: SourceStore) -> Path:
        return store.index_dir / INDEX_FILENAME

    def _load_index(self, store: SourceStore, expected_digest: str) -> Optional[dict]:
        path = self._index_path(store)
        try:
            if not path.is_file():
                return None
            raw = path.read_bytes().decode("utf-8")
            data = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict):
            return None
        if data.get("version") != INDEX_VERSION:
            return None
        if data.get("ledger_digest") != expected_digest:
            return None
        revisions = data.get("revisions")
        if not isinstance(revisions, dict):
            return None
        for key, seg_list in revisions.items():
            if not isinstance(key, str) or not isinstance(seg_list, list):
                return None
            for seg in seg_list:
                if (
                    not isinstance(seg, dict)
                    or not isinstance(seg.get("start_line"), int)
                    or not isinstance(seg.get("end_line"), int)
                    or not isinstance(seg.get("dl"), int)
                    or not isinstance(seg.get("tf"), dict)
                ):
                    return None
        return data

    def _save_index(self, store: SourceStore, data: dict) -> None:
        if not store.ledger_path.exists():
            return
        index_dir = store.index_dir
        target = self._index_path(store)
        tmp_path: Optional[str] = None
        try:
            if index_dir.exists() and not index_dir.is_dir():
                index_dir.unlink()
            _ensure_private_dir(index_dir)
            payload = json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")
            fd, tmp_path = tempfile.mkstemp(prefix=".tmp-", dir=str(index_dir))
            with os.fdopen(fd, "wb") as handle:
                os.fchmod(handle.fileno(), 0o600)
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, target)
            tmp_path = None
            _fsync_dir(index_dir)
        except OSError:
            if tmp_path is not None:
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass

    @staticmethod
    def _revision_key(source_id: str, revision: int) -> str:
        return f"{source_id}:{revision}"

    @staticmethod
    def _index_revision(store: SourceStore, entry: SourceEntry, rev: RevisionRecord) -> List[dict]:
        text = store.read_revision_text(entry.source_id, rev)
        segments = segment_text(text, entry.kind)
        indexed_segments: List[dict] = []
        for seg in segments:
            tokens = tokenize(seg.text)
            tf = dict(Counter(tokens))
            indexed_segments.append(
                {
                    "start_line": seg.start_line,
                    "end_line": seg.end_line,
                    "turn_index": seg.turn_index,
                    "dl": len(tokens),
                    "tf": tf,
                }
            )
        return indexed_segments

    def search(
        self,
        store: SourceStore,
        scope: List[Tuple[SourceEntry, RevisionRecord]],
        query: str,
    ) -> RetrievalResult:
        if not scope:
            return RetrievalResult(source_count=0, segment_count=0, candidates=[])

        query_terms = list(dict.fromkeys(tokenize(query)))
        digest = store.ledger_digest()
        index_data = self._load_index(store, digest)
        started = time.monotonic()
        dirty = False
        if index_data is None:
            index_data = {
                "version": INDEX_VERSION,
                "ledger_digest": digest,
                "revisions": {},
            }
            dirty = True

        revisions_map: Dict[str, List[dict]] = index_data["revisions"]

        # Gather in-scope indexed segments, populating missing revisions on demand.
        in_scope_segments: List[Tuple[SourceEntry, RevisionRecord, dict]] = []
        for entry, rev in scope:
            key = self._revision_key(entry.source_id, rev.revision)
            seg_list = revisions_map.get(key)
            if not isinstance(seg_list, list):
                seg_list = self._index_revision(store, entry, rev)
                revisions_map[key] = seg_list
                dirty = True
            for seg_entry in seg_list:
                in_scope_segments.append((entry, rev, seg_entry))

        if dirty:
            self._save_index(store, index_data)
            if store.on_index_build:
                store.on_index_build(time.monotonic() - started)

        n_segments = len(in_scope_segments)
        if n_segments == 0 or not query_terms:
            return RetrievalResult(
                source_count=len(scope),
                segment_count=n_segments,
                candidates=[],
            )

        total_dl = sum(seg["dl"] for _, _, seg in in_scope_segments)
        avgdl = total_dl / n_segments if n_segments > 0 else 0.0
        if avgdl <= 0.0:
            return RetrievalResult(
                source_count=len(scope),
                segment_count=n_segments,
                candidates=[],
            )

        # Compute document frequency (in-scope segments containing each query term).
        df_map: Dict[str, int] = {}
        for term in query_terms:
            df = 0
            for _, _, seg in in_scope_segments:
                if seg["tf"].get(term, 0) > 0:
                    df += 1
            if df > 0:
                df_map[term] = df

        if not df_map:
            return RetrievalResult(
                source_count=len(scope),
                segment_count=n_segments,
                candidates=[],
            )

        idf_map: Dict[str, float] = {
            term: math.log(1.0 + (n_segments - df + 0.5) / (df + 0.5))
            for term, df in df_map.items()
        }

        k1 = self.k1
        b = self.b
        candidates: List[RetrievalHit] = []
        for entry, rev, seg in in_scope_segments:
            tf_map = seg["tf"]
            dl = seg["dl"]
            score = 0.0
            for term in query_terms:
                tf = tf_map.get(term, 0)
                if tf <= 0:
                    continue
                idf = idf_map[term]
                denom = tf + k1 * (1.0 - b + b * (dl / avgdl))
                score += idf * (tf * (k1 + 1.0)) / denom
            if score > 0.0:
                candidates.append(
                    RetrievalHit(
                        source_id=entry.source_id,
                        revision=rev.revision,
                        observed=rev.observed,
                        kind=entry.kind,
                        start_line=int(seg["start_line"]),
                        end_line=int(seg["end_line"]),
                        turn_index=seg.get("turn_index"),
                        score=score,
                    )
                )

        candidates.sort(key=lambda h: (-h.score, h.source_id, h.start_line))
        return RetrievalResult(
            source_count=len(scope),
            segment_count=n_segments,
            candidates=candidates,
        )
