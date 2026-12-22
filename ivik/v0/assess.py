"""Scoped structured assessment command for IVIK V0.

Supersession policy:
- Target existence: every ID in ``supersedes`` must reference an existing record
  in the same records bundle.
- No self-reference: a record cannot list its own ID in ``supersedes``.
- Scope key match: a superseding record and its target must share the same
  ``(subject, relation)`` key (cross-key supersession is rejected).
- Acyclicity: the ``supersedes`` graph must be a DAG (cycles of any length are
  rejected).
- Modality / authority: ``assertion`` and ``denial`` are authoritative
  modalities; ``proposal``, ``hedge``, and ``attribution`` are non-authoritative.
  Authoritative records may supersede any modality; non-authoritative records
  may only supersede non-authoritative records (a proposal/hedge/attribution
  cannot suppress an assertion or denial).
- Temporal validity: an eligible superseding record's source revision must be
  observed at or after its target's source revision (``observed >= target.observed``)
  and, within the same source, cannot have a lower revision number than its target.
- Fail closed: any violation of these rules raises ``V0Error("invalid records: ...")``
  (exit 2) so invalid or ambiguous supersession relationships never manufacture
  a ``supported`` value or establish absence (``unknown``).

Source integrity and verification order:
- Before coverage evaluation or status determination, every relevant record that
  is not ``missing-source``, ``deleted-source``, or ``not-visible`` has its cited
  revision bytes verified (byte count, SHA-256, and UTF-8 decoding).
- For a ``stale-revision`` record, its own cited revision is verified first, and
  then the source's current visible revision at the requested snapshot is
  verified.
- ``deleted-source``, ``not-visible``, and ``missing-source`` records are not
  read from disk.
- Missing or altered revision bytes fail closed with
  ``V0Error("source corrupted: <id> revision <n>")`` (exit 2). Both this
  integrity error and temporal supersession errors take precedence over an
  ``unassessed`` result from the coverage check.

Coverage check and replacement-coverage rule:
- Caller-declared ``coverage.complete=true`` (with empty ``coverage.missing``)
  is necessary but not sufficient for a definitive status.
- A relevant record of any modality is a coverage gap when its exclusion reason
  is ``missing-source``, or when its reason is ``stale-revision`` and it lacks
  replacement coverage.
- A stale record ``X`` citing source ``Q`` has replacement coverage if and only
  if some relevant record ``Y`` cites ``Q`` at ``Q``'s current visible revision
  for the requested snapshot and reaches ``X`` via ``supersedes`` links along a
  path where every record cites ``Q`` and no link goes from a lower to a higher
  revision number.
- ``deleted-source``, ``not-visible``, and ``superseded`` exclusions are
  expected exclusions and are never coverage gaps, nor does supersession repair
  a ``missing-source`` gap.
- With one or more coverage gaps, ``assess`` returns ``status=unassessed`` with
  ``value=-``, a ``REASON coverage-invalid missing-source=<ids|-> stale-revision=<ids|->``
  line naming the sorted gap record IDs, and the ``SUPPORT``/``EXCLUDED`` line
  of every relevant record.
"""

from dataclasses import dataclass
import json
from typing import Dict, List, Optional, Set, Tuple

from ivik.v0.errors import V0Error
from ivik.v0.store import ID_RE, SourceEntry, SourceStore, validate_timestamp

VALID_MODALITIES = ("assertion", "denial", "proposal", "hedge", "attribution")
AUTHORITATIVE_MODALITIES = ("assertion", "denial")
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
    reason_code: Optional[str] = None
    coverage_missing: Tuple[str, ...] = ()
    missing_source_ids: Tuple[str, ...] = ()
    stale_revision_ids: Tuple[str, ...] = ()

    def format_lines(self) -> List[str]:
        lines = [
            "ASSESSMENT status=%s subject=%s relation=%s as_of=%s value=%s"
            % (self.status, self.subject, self.relation, self.as_of, self.value)
        ]
        if self.reason_line is not None:
            lines.append(self.reason_line)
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

    return parse_records(data)


def parse_records(data: object) -> RecordsBundle:
    """Validate an already-parsed structured records object."""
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

    _validate_supersession_graph(parsed_records)

    return RecordsBundle(
        scope_subjects=scope_subjects,
        scope_relations=scope_relations,
        coverage_complete=coverage_complete,
        coverage_missing=coverage_missing,
        records=tuple(parsed_records),
    )


def _validate_supersession_graph(records: List[StructuredRecord]) -> None:
    """Validate static supersession invariants across a records bundle."""
    by_id: Dict[str, StructuredRecord] = {rec.id: rec for rec in records}

    for rec in records:
        for target_id in rec.supersedes:
            if target_id == rec.id:
                raise V0Error(
                    f"invalid records: record {rec.id} cannot supersede itself"
                )
            target = by_id.get(target_id)
            if target is None:
                raise V0Error(
                    f"invalid records: record {rec.id} supersedes unknown record: {target_id}"
                )
            if target.subject != rec.subject or target.relation != rec.relation:
                raise V0Error(
                    f"invalid records: record {rec.id} cannot supersede cross-key record: {target_id}"
                )
            if (
                rec.modality in UNCONFIRMED_MODALITIES
                and target.modality in AUTHORITATIVE_MODALITIES
            ):
                raise V0Error(
                    f"invalid records: {rec.modality} record {rec.id} cannot supersede "
                    f"{target.modality} record {target_id}"
                )

    # Detect directed cycles of any length using 3-color DFS (0=unvisited, 1=visiting, 2=visited).
    state: Dict[str, int] = {rec.id: 0 for rec in records}

    # Iterative, so a long supersession chain cannot exhaust the Python stack.
    for root in records:
        if state[root.id] != 0:
            continue
        state[root.id] = 1
        stack = [(root.id, iter(root.supersedes))]
        while stack:
            rec_id, targets = stack[-1]
            for target_id in targets:
                target_state = state[target_id]
                if target_state == 1:
                    raise V0Error(
                        f"invalid records: supersession cycle involving {target_id}"
                    )
                if target_state == 0:
                    state[target_id] = 1
                    stack.append((target_id, iter(by_id[target_id].supersedes)))
                    break
            else:
                state[rec_id] = 2
                stack.pop()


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


def _covered_stale_records(
    relevant: List[StructuredRecord],
    relevant_by_id: Dict[str, StructuredRecord],
    preliminary_reasons: Dict[str, Optional[str]],
    sources: Dict[str, SourceEntry],
    as_of: Optional[str],
) -> Set[str]:
    """Return IDs of stale-revision records that have replacement coverage."""
    covered: Set[str] = set()
    visited: Set[str] = set()
    stack: List[StructuredRecord] = []

    for rec in relevant:
        entry = sources.get(rec.source)
        if entry is None or entry.deleted:
            continue
        visible = entry.visible_revision(as_of)
        if visible is not None and rec.revision == visible.revision:
            stack.append(rec)
            visited.add(rec.id)

    while stack:
        cur = stack.pop()
        for target_id in cur.supersedes:
            target = relevant_by_id.get(target_id)
            if target is None:
                continue
            if target.source != cur.source or target.revision > cur.revision:
                continue
            if preliminary_reasons.get(target.id) == "stale-revision":
                covered.add(target.id)
            if target.id not in visited:
                visited.add(target.id)
                stack.append(target)

    return covered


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
    return assess_bundle(
        store,
        load_records(records_path),
        subject=subject,
        relation=relation,
        as_of=as_of,
    )


def assess_bundle(
    store: SourceStore,
    bundle: RecordsBundle,
    *,
    subject: str,
    relation: str,
    as_of: Optional[str] = None,
) -> AssessmentResponse:
    """Assess one subject/relation from an already-validated records bundle."""
    if as_of is not None:
        validate_timestamp(as_of)
    as_of_label = as_of if as_of is not None else "latest"

    if subject not in bundle.scope_subjects or relation not in bundle.scope_relations:
        return AssessmentResponse(
            status="unassessed",
            subject=subject,
            relation=relation,
            as_of=as_of_label,
            value="-",
            reason_line="REASON outside-scope",
            reason_code="outside-scope",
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
            reason_code="coverage-incomplete",
            coverage_missing=bundle.coverage_missing,
        )

    with store.locked():
        sources = store.load_ledger()
        relevant = sorted(
            (rec for rec in bundle.records if rec.subject == subject and rec.relation == relation),
            key=lambda rec: rec.id,
        )
        relevant_by_id: Dict[str, StructuredRecord] = {rec.id: rec for rec in relevant}
        verified_revisions: Set[Tuple[str, int]] = set()

        def verify_revision(source_id: str, rev) -> None:
            key = (source_id, rev.revision)
            if key not in verified_revisions:
                store.read_revision_text(source_id, rev)
                verified_revisions.add(key)

        preliminary_reasons: Dict[str, Optional[str]] = {}
        for rec in relevant:
            reason = _store_exclusion_reason(rec, sources, as_of)
            if reason is None:
                entry = sources[rec.source]
                rev = entry.get_revision(rec.revision)
                assert rev is not None
                verify_revision(rec.source, rev)
            elif reason == "stale-revision":
                entry = sources[rec.source]
                rev = entry.get_revision(rec.revision)
                assert rev is not None
                verify_revision(rec.source, rev)
                visible = entry.visible_revision(as_of)
                if visible is not None:
                    verify_revision(rec.source, visible)
            preliminary_reasons[rec.id] = reason

        superseded_ids: Set[str] = set()
        for rec in relevant:
            if preliminary_reasons[rec.id] is not None:
                continue
            rec_entry = sources[rec.source]
            rec_rev = rec_entry.get_revision(rec.revision)
            assert rec_rev is not None
            for target_id in rec.supersedes:
                target_rec = relevant_by_id[target_id]
                target_entry = sources.get(target_rec.source)
                target_rev = (
                    target_entry.get_revision(target_rec.revision)
                    if target_entry is not None
                    else None
                )
                if target_rev is not None:
                    if rec_rev.observed < target_rev.observed or (
                        rec.source == target_rec.source
                        and rec.revision < target_rec.revision
                    ):
                        raise V0Error(
                            f"invalid records: record {rec.id} observed {rec_rev.observed} "
                            f"cannot supersede later record {target_rec.id} observed {target_rev.observed}"
                        )
                superseded_ids.add(target_id)

        decisions: List[RecordDecision] = []
        current: List[StructuredRecord] = []
        for rec in relevant:
            reason = preliminary_reasons[rec.id]
            if reason is None and rec.id in superseded_ids:
                reason = "superseded"
            decisions.append(RecordDecision(record=rec, excluded_reason=reason))
            if reason is None:
                current.append(rec)

        covered_stale = _covered_stale_records(
            relevant, relevant_by_id, preliminary_reasons, sources, as_of
        )
        missing_source_ids = [
            d.record.id for d in decisions if d.excluded_reason == "missing-source"
        ]
        stale_revision_ids = [
            d.record.id
            for d in decisions
            if d.excluded_reason == "stale-revision" and d.record.id not in covered_stale
        ]
        if missing_source_ids or stale_revision_ids:
            missing_str = ",".join(missing_source_ids) if missing_source_ids else "-"
            stale_str = ",".join(stale_revision_ids) if stale_revision_ids else "-"
            return AssessmentResponse(
                status="unassessed",
                subject=subject,
                relation=relation,
                as_of=as_of_label,
                value="-",
                reason_line=(
                    f"REASON coverage-invalid missing-source={missing_str} "
                    f"stale-revision={stale_str}"
                ),
                decisions=tuple(decisions),
                reason_code="coverage-invalid",
                missing_source_ids=tuple(missing_source_ids),
                stale_revision_ids=tuple(stale_revision_ids),
            )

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
