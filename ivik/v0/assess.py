"""Scoped structured assessment command for IVIK V0."""

from dataclasses import dataclass
import json
from typing import Dict, List, Optional, Set, Tuple

from ivik.v0.errors import V0Error
from ivik.v0.store import ID_RE, SourceEntry, SourceStore, validate_timestamp

VALID_MODALITIES = ("assertion", "denial", "proposal", "hedge", "attribution")
UNCONFIRMED_MODALITIES = ("proposal", "hedge", "attribution")


@dataclass(frozen=True)
class StructuredRecord:
    """One caller-supplied structured record from a records file."""

    id: str
    subject: str
    relation: str
    value: str
    modality: str
    source: str
    revision: int
    supersedes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class RecordsBundle:
    """Validated records file contents."""

    scope_subjects: Tuple[str, ...]
    scope_relations: Tuple[str, ...]
    coverage_complete: bool
    coverage_missing: Tuple[str, ...]
    records: Tuple[StructuredRecord, ...]


@dataclass(frozen=True)
class RecordDecision:
    """Assessment outcome for a single relevant record."""

    record: StructuredRecord
    excluded_reason: Optional[str] = None


@dataclass(frozen=True)
class AssessmentResponse:
    """Structured output of the assess command."""

    status: str
    subject: str
    relation: str
    as_of: str
    value: str
    reason_line: Optional[str] = None
    decisions: Tuple[RecordDecision, ...] = ()

    def format_lines(self) -> List[str]:
        lines = [
            "ASSESSMENT status=%s subject=%s relation=%s as_of=%s value=%s"
            % (self.status, self.subject, self.relation, self.as_of, self.value)
        ]
        if self.reason_line is not None:
            lines.append(self.reason_line)
            return lines
        for decision in self.decisions:
            rec = decision.record
            if decision.excluded_reason is not None:
                lines.append(
                    "EXCLUDED %s reason=%s source=%s revision=%d"
                    % (rec.id, decision.excluded_reason, rec.source, rec.revision)
                )
            else:
                lines.append(
                    "SUPPORT %s modality=%s source=%s revision=%d value=%s"
                    % (rec.id, rec.modality, rec.source, rec.revision, rec.value)
                )
        return lines


def _require_str_list(obj: dict, key: str, context: str) -> Tuple[str, ...]:
    if key not in obj:
        raise V0Error(f"invalid records: missing {context}.{key}")
    val = obj[key]
    if not isinstance(val, list) or not all(isinstance(item, str) for item in val):
        raise V0Error(f"invalid records: {context}.{key} must be a list of strings")
    return tuple(val)


def load_records(records_path: str) -> RecordsBundle:
    """Load and validate a caller-supplied structured records JSON file."""
    try:
        with open(records_path, "rb") as handle:
            raw = handle.read()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        raise V0Error(f"cannot read file: {records_path}")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise V0Error(f"invalid records: {exc.msg}")

    if not isinstance(data, dict):
        raise V0Error("invalid records: root must be a JSON object")

    scope = data.get("scope")
    if not isinstance(scope, dict):
        raise V0Error("invalid records: scope must be an object")
    scope_subjects = _require_str_list(scope, "subjects", "scope")
    scope_relations = _require_str_list(scope, "relations", "scope")

    coverage = data.get("coverage")
    if not isinstance(coverage, dict):
        raise V0Error("invalid records: coverage must be an object")
    if "complete" not in coverage or not isinstance(coverage["complete"], bool):
        raise V0Error("invalid records: coverage.complete must be a boolean")
    coverage_complete = coverage["complete"]
    coverage_missing = _require_str_list(coverage, "missing", "coverage")

    raw_records = data.get("records")
    if not isinstance(raw_records, list):
        raise V0Error("invalid records: records must be a list")

    parsed_records: List[StructuredRecord] = []
    seen_ids: Set[str] = set()
    for idx, item in enumerate(raw_records):
        if not isinstance(item, dict):
            raise V0Error(f"invalid records: record {idx} must be an object")

        rec_id = item.get("id")
        if not isinstance(rec_id, str) or not rec_id.strip():
            raise V0Error(f"invalid records: record {idx} id must be a non-empty string")
        if rec_id in seen_ids:
            raise V0Error(f"invalid records: duplicate record id: {rec_id}")
        seen_ids.add(rec_id)

        subject = item.get("subject")
        if not isinstance(subject, str):
            raise V0Error(f"invalid records: record {rec_id} subject must be a string")

        relation = item.get("relation")
        if not isinstance(relation, str):
            raise V0Error(f"invalid records: record {rec_id} relation must be a string")

        value = item.get("value")
        if not isinstance(value, str):
            raise V0Error(f"invalid records: record {rec_id} value must be a string")

        modality = item.get("modality")
        if not isinstance(modality, str) or modality not in VALID_MODALITIES:
            raise V0Error(f"invalid records: record {rec_id} has invalid modality: {modality}")

        source = item.get("source")
        if not isinstance(source, str) or not ID_RE.match(source):
            raise V0Error(f"invalid records: record {rec_id} has invalid source id: {source}")

        revision = item.get("revision")
        if not isinstance(revision, int) or isinstance(revision, bool) or revision < 1:
            raise V0Error(f"invalid records: record {rec_id} revision must be an integer >= 1")

        supersedes: Tuple[str, ...] = ()
        if "supersedes" in item:
            raw_sup = item["supersedes"]
            if not isinstance(raw_sup, list) or not all(
                isinstance(s, str) and bool(s.strip()) for s in raw_sup
            ):
                raise V0Error(
                    f"invalid records: record {rec_id} supersedes must be a list of record ids"
                )
            supersedes = tuple(raw_sup)

        parsed_records.append(
            StructuredRecord(
                id=rec_id,
                subject=subject,
                relation=relation,
                value=value,
                modality=modality,
                source=source,
                revision=revision,
                supersedes=supersedes,
            )
        )

    return RecordsBundle(
        scope_subjects=scope_subjects,
        scope_relations=scope_relations,
        coverage_complete=coverage_complete,
        coverage_missing=coverage_missing,
        records=tuple(parsed_records),
    )


def _store_exclusion_reason(
    rec: StructuredRecord,
    sources: Dict[str, SourceEntry],
    as_of: Optional[str],
) -> Optional[str]:
    entry = sources.get(rec.source)
    if entry is None:
        return "missing-source"
    rev = entry.get_revision(rec.revision)
    if rev is None:
        return "missing-source"
    if entry.deleted:
        return "deleted-source"
    if as_of is not None and rev.observed > as_of:
        return "not-visible"
    visible = entry.visible_revision(as_of)
    if visible is not None and visible.revision > rev.revision:
        return "stale-revision"
    return None


def assess_records(
    store: SourceStore,
    records_path: str,
    *,
    subject: str,
    relation: str,
    as_of: Optional[str] = None,
) -> AssessmentResponse:
    """Assess one subject/relation from caller-supplied structured records."""
    if as_of is not None:
        validate_timestamp(as_of)
    as_of_label = as_of if as_of is not None else "latest"

    bundle = load_records(records_path)

    if subject not in bundle.scope_subjects or relation not in bundle.scope_relations:
        return AssessmentResponse(
            status="unassessed",
            subject=subject,
            relation=relation,
            as_of=as_of_label,
            value="-",
            reason_line="REASON outside-scope",
        )

    if not bundle.coverage_complete or len(bundle.coverage_missing) > 0:
        missing_str = ",".join(bundle.coverage_missing) if bundle.coverage_missing else "-"
        return AssessmentResponse(
            status="unassessed",
            subject=subject,
            relation=relation,
            as_of=as_of_label,
            value="-",
            reason_line=f"REASON coverage-incomplete missing={missing_str}",
        )

    sources = store.load_ledger()
    relevant = sorted(
        (rec for rec in bundle.records if rec.subject == subject and rec.relation == relation),
        key=lambda rec: rec.id,
    )

    preliminary_reasons: Dict[str, Optional[str]] = {}
    superseded_ids: Set[str] = set()
    for rec in relevant:
        reason = _store_exclusion_reason(rec, sources, as_of)
        preliminary_reasons[rec.id] = reason
        if reason is None:
            superseded_ids.update(rec.supersedes)

    decisions: List[RecordDecision] = []
    current: List[StructuredRecord] = []
    for rec in relevant:
        reason = preliminary_reasons[rec.id]
        if reason is None and rec.id in superseded_ids:
            reason = "superseded"
        decisions.append(RecordDecision(record=rec, excluded_reason=reason))
        if reason is None:
            current.append(rec)

    assertion_values = {rec.value for rec in current if rec.modality == "assertion"}
    denial_values = {rec.value for rec in current if rec.modality == "denial"}
    has_unconfirmed = any(rec.modality in UNCONFIRMED_MODALITIES for rec in current)

    if len(assertion_values) >= 2 or bool(assertion_values & denial_values):
        status = "conflict"
        value = "-"
    elif len(assertion_values) == 1:
        status = "supported"
        value = next(iter(assertion_values))
    elif has_unconfirmed:
        status = "unconfirmed"
        value = "-"
    else:
        status = "unknown"
        value = "-"

    return AssessmentResponse(
        status=status,
        subject=subject,
        relation=relation,
        as_of=as_of_label,
        value=value,
        decisions=tuple(decisions),
    )
