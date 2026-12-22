"""Free-text evidence retrieval command for IVIK V0."""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from ivik.v0.errors import V0Error
from ivik.v0.index import BM25Retriever, Retriever
from ivik.v0.store import (
    RevisionRecord,
    SourceEntry,
    SourceStore,
    validate_source_id,
    validate_timestamp,
)
from ivik.v0.text import extract_context, tokenize

DEFAULT_LIMIT = 5
MIN_LIMIT = 1
MAX_LIMIT = 50
DEFAULT_BUDGET = 2000
MIN_BUDGET = 100
MAX_BUDGET = 100000


@dataclass(frozen=True)
class EvidenceHit:
    """A delivered evidence hit with its context lines."""

    rank: int
    source_id: str
    revision: int
    observed: str
    hit_start: int
    hit_end: int
    context_start: int
    context_end: int
    score: float
    context_lines: List[Tuple[int, str]]


@dataclass(frozen=True)
class EvidenceResponse:
    """Structured output of the evidence command."""

    as_of: str
    sources: int
    segments: int
    matched: int
    hits: List[EvidenceHit]
    chars: int
    budget: int
    truncated: str

    def format_lines(self) -> List[str]:
        lines = [
            "EVIDENCE status=unassessed as_of=%s sources=%d segments=%d "
            "matched=%d hits=%d chars=%d budget=%d truncated=%s"
            % (
                self.as_of,
                self.sources,
                self.segments,
                self.matched,
                len(self.hits),
                self.chars,
                self.budget,
                self.truncated,
            )
        ]
        for hit in self.hits:
            lines.append(
                "HIT %d source=%s revision=%d observed=%s hit=%d-%d "
                "context=%d-%d score=%.4f"
                % (
                    hit.rank,
                    hit.source_id,
                    hit.revision,
                    hit.observed,
                    hit.hit_start,
                    hit.hit_end,
                    hit.context_start,
                    hit.context_end,
                    hit.score,
                )
            )
            for lineno, text in hit.context_lines:
                lines.append("  %d| %s" % (lineno, text))
        if self.matched == 0:
            lines.append(
                "NOMATCH sources=%d segments=%d absence not established"
                % (self.sources, self.segments)
            )
        return lines


def _resolve_scope(
    store: SourceStore,
    *,
    as_of: Optional[str] = None,
    source_id: Optional[str] = None,
) -> List[Tuple[SourceEntry, RevisionRecord]]:
    sources = store.load_ledger()
    if source_id is not None:
        entry = sources.get(source_id)
        if entry is None:
            raise V0Error(f"source not found: {source_id}", code="not_found")
        if entry.deleted:
            raise V0Error(f"source deleted: {source_id}", code="deleted")
        rev = entry.visible_revision(as_of)
        if rev is None:
            return []
        return [(entry, rev)]

    scope: List[Tuple[SourceEntry, RevisionRecord]] = []
    for sid in sorted(sources):
        entry = sources[sid]
        if entry.deleted:
            continue
        rev = entry.visible_revision(as_of)
        if rev is None:
            continue
        scope.append((entry, rev))
    return scope


def retrieve_evidence(
    store: SourceStore,
    query: str,
    *,
    limit: int = DEFAULT_LIMIT,
    budget: int = DEFAULT_BUDGET,
    as_of: Optional[str] = None,
    source_id: Optional[str] = None,
    retriever: Optional[Retriever] = None,
) -> EvidenceResponse:
    """Run free-text evidence retrieval over visible V0 source revisions."""
    if not (MIN_LIMIT <= limit <= MAX_LIMIT):
        raise V0Error(f"--limit must be between {MIN_LIMIT} and {MAX_LIMIT}")
    if not (MIN_BUDGET <= budget <= MAX_BUDGET):
        raise V0Error(f"--budget must be between {MIN_BUDGET} and {MAX_BUDGET}")
    if as_of is not None:
        validate_timestamp(as_of)
    if source_id is not None:
        validate_source_id(source_id)
    if not tokenize(query):
        raise V0Error("query has no searchable terms")

    with store.locked():
        scope = _resolve_scope(store, as_of=as_of, source_id=source_id)
        backend = retriever if retriever is not None else BM25Retriever()
        result = backend.search(store, scope, query)

        rev_lookup: Dict[Tuple[str, int], RevisionRecord] = {
            (entry.source_id, rev.revision): rev for entry, rev in scope
        }
        verified_texts: Dict[Tuple[str, int], str] = {}
        printed_contexts: Dict[str, List[Tuple[int, int]]] = {}
        selected_hits: List[EvidenceHit] = []
        total_chars = 0
        truncated = "no"

        for cand in result.candidates:
            existing_ranges = printed_contexts.get(cand.source_id, ())
            if any(
                ctx_start <= cand.start_line and cand.end_line <= ctx_end
                for ctx_start, ctx_end in existing_ranges
            ):
                continue

            if len(selected_hits) >= limit:
                truncated = "limit"
                break

            key = (cand.source_id, cand.revision)
            text = verified_texts.get(key)
            if text is None:
                rev = rev_lookup[key]
                text = store.read_revision_text(cand.source_id, rev)
                verified_texts[key] = text

            ctx_start, ctx_end, ctx_lines = extract_context(
                text,
                cand.kind,
                cand.start_line,
                cand.end_line,
                cand.turn_index,
            )
            ctx_chars = sum(len(line_text) for _, line_text in ctx_lines)
            if total_chars + ctx_chars > budget:
                truncated = "budget"
                break

            rank = len(selected_hits) + 1
            selected_hits.append(
                EvidenceHit(
                    rank=rank,
                    source_id=cand.source_id,
                    revision=cand.revision,
                    observed=cand.observed,
                    hit_start=cand.start_line,
                    hit_end=cand.end_line,
                    context_start=ctx_start,
                    context_end=ctx_end,
                    score=cand.score,
                    context_lines=ctx_lines,
                )
            )
            total_chars += ctx_chars
            printed_contexts.setdefault(cand.source_id, []).append((ctx_start, ctx_end))

        return EvidenceResponse(
            as_of=as_of if as_of is not None else "latest",
            sources=result.source_count,
            segments=result.segment_count,
            matched=len(result.candidates),
            hits=selected_hits,
            chars=total_chars,
            budget=budget,
            truncated=truncated,
        )
