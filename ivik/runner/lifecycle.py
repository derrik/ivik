"""Incremental knowledge-lifecycle experiment (``run-lifecycle``).

One mutation event of a seeded world is picked.  The candidate is ingested
**once** from a corpus holding every rendered document except the event's own
document (``<event id>.md``), then asked two questions about the entity the
event changes, using the benchmark generator's wording:

* *historical* — ``As of year Y-1:``, expected the value before the event;
* *current*    — ``As of year Y:``, expected the value after the event.

The pair is asked in three phases: ``before`` (the event document is missing),
``after-update`` (the document was added with ``add_document``) and
``after-delete`` (it was removed again with ``remove_document``).  Neither
update phase re-ingests the corpus, so what a candidate can still answer after
an incremental correction or deletion is a property of its memory and not of a
fresh full ingest.

An answer passes when ``N(expected)`` is a substring of ``N(answer)``.  Three
verdicts are derived per candidate:

Pathfinder candidates ('<pool>+<ranker>+<selector>') are accepted too. Their
incremental state is additionally compared, phase by phase, with a freshly
ingested worker on the same documents (the ``REBUILD`` line).

The seventeen explorer retrievers are accepted as candidates: their worker
ingests once and applies ``add_document``/``remove_document`` incrementally
(lexicon, adjacency and graph updated in place, never a full re-ingest).

``stale_before``  the ``before`` current answer holds the pre-event value and
                  not the post-event value (the index is stale, as expected);
``correction``    after the update both historical and current pass;
``deletion``      after the delete the current answer is back to the pre-event
                  value (the post-event value is gone) and historical passes.

Details go to ``$IVIK_HOME/lifecycle/lc-NNNN/result.json``; a lifecycle study
is not an experiment run, so it is never registered in ``registry.jsonl``.
"""

import hashlib
import json
import os
import re
import time

from ivik import registry
from ivik.candidate_specs import CANDIDATES, spec_for
from ivik.evaluation import is_correct
from ivik.render import corpus_hash, get_renderer, write_corpus
from ivik.retrieval.registry import parse_pathfinder
from ivik.world import dump_world, generate_world, index, state_at

DEFAULT_CANDIDATES = "none,grep,sqlite-fts"

#: The three measurement phases, in the order they are run and printed.
PHASES = ("before", "after-update", "after-delete")

#: Question wording, identical to the benchmark generator's correction probes.
QUESTION_TEMPLATES = {
    "leader": "As of year %d: Who leads the %s?",
    "residence": "As of year %d: In which settlement does %s live?",
    "control": "As of year %d: Which faction controls %s?",
}


#: Candidates that exist but cannot hold a mutable corpus (the oracle is the
#: validation reference and lives outside the candidate registry).
LIFECYCLE_UNSUPPORTED = ("llm", "oracle", "probe")


class LifecycleError(ValueError):
    pass


def parse_lifecycle_candidates(text):
    """Candidate names for a lifecycle run: only corpus-updating candidates."""
    names = [n.strip() for n in text.split(",") if n.strip()]
    if not names:
        raise LifecycleError("no candidates given")
    for name in names:
        if name in LIFECYCLE_UNSUPPORTED:
            # Known candidates that cannot hold a mutable corpus: the oracle
            # is not even a candidate class here, it lives in ivik.validation.
            raise LifecycleError("candidate does not support lifecycle: %s"
                                 % name)
        try:
            spec = spec_for(name)
        except KeyError:
            raise LifecycleError("unknown candidate: %s" % name) from None
        if not getattr(spec, "supports_lifecycle", False):
            raise LifecycleError("candidate does not support lifecycle: %s"
                                 % name)
    return names


def next_lifecycle_id(base):
    """``lc-0001``, ``lc-0002``... over ``<base>/lifecycle``."""
    root = os.path.join(base, "lifecycle")
    top = 0
    if os.path.isdir(root):
        for entry in os.listdir(root):
            match = re.fullmatch(r"lc-(\d{4,})", entry)
            if match:
                top = max(top, int(match.group(1)))
    return "lc-%04d" % (top + 1)


def lifecycle_dir(base, lifecycle_id):
    return os.path.join(base, "lifecycle", lifecycle_id)


def event_fact(event):
    """``(fact kind, changed entity id)`` for a world event."""
    if event["type"] == "leader_change":
        return "leader", event["faction"]
    if event["type"] == "relocation":
        return "residence", event["character"]
    if event["type"] == "control_change":
        return "control", event["settlement"]
    raise LifecycleError("unknown event type: %s" % event["type"])


def fact_value(world, year, kind, entity_id):
    """Value of the mutable fact as of ``year``.

    The state is reconstructed from the event log with ``state_at``, which is
    how the benchmark generator derives expected answers, so the pre- and
    post-event values agree with the benchmark.
    """
    ids = index(state_at(world, year))
    record = ids[entity_id]
    if kind == "leader":
        return ids[record["leader"]]["name"]
    if kind == "residence":
        return ids[record["residence"]]["name"]
    if kind == "control":
        return ids[record["controlled_by"]]["name"]
    raise LifecycleError("unknown fact kind: %s" % kind)


def question_text(kind, entity_name, year):
    try:
        return QUESTION_TEMPLATES[kind] % (year, entity_name)
    except KeyError:
        raise LifecycleError("unknown fact kind: %s" % kind) from None


def phase_probes(world, event, kind, entity_id, entity_name):
    """The two probes asked in every phase, each with its expected value.

    ``historical`` is asked as of ``Y-1`` (before the event) and ``current`` as
    of ``Y`` (after it); ``as_of`` filters the corpus exactly as a benchmark
    question's does.
    """
    year = event["year"]
    probes = []
    for label, asked in (("historical", max(0, year - 1)), ("current", year)):
        probes.append({
            "label": label,
            "question": {"id": label, "category": "correction",
                         "question": question_text(kind, entity_name, asked),
                         "as_of": asked},
            "expected": fact_value(world, asked, kind, entity_id),
        })
    return probes


def ask(cand, probe, ingest_error):
    """One graded probe answer; a candidate failure never stops the study."""
    answer, error = "", None
    began = time.perf_counter()
    if ingest_error:
        error = ingest_error
    else:
        try:
            answer = cand.answer(dict(probe["question"]))
            if not isinstance(answer, str):
                answer = str(answer)
        except Exception as exc:  # candidate failure must not stop the study
            answer, error = "", "%s: %s" % (type(exc).__name__, exc)
    latency = (time.perf_counter() - began) * 1000.0
    expected = probe["expected"]
    return {
        "question": probe["question"]["question"],
        "as_of": probe["question"]["as_of"],
        "expected": expected,
        "answer": answer,
        "pass": error is None and is_correct(expected, answer),
        "latency_ms": latency,
        "error": error,
        "evidence": cand.last_evidence() if cand.instrumented else None,
    }


class RebuildCheck:
    """Compare an incrementally updated pathfinder with fresh rebuilds.

    Called once per phase: the hits of every probe from the incremental worker
    must equal those of a new worker that ingests exactly the phase's
    documents. A failed incremental search counts as a mismatch.
    """

    def __init__(self, name, probes, directory):
        self.name = name
        self.probes = probes
        self.directory = directory
        self.match = True

    def __call__(self, cand, phase, visible, failed):
        from .process import CandidateProcess, WorkerError
        if failed:
            self.match = False
            return
        corpus_dir = os.path.join(self.directory, phase)
        write_corpus(visible, corpus_dir)
        with CandidateProcess(self.name) as fresh:
            fresh.ingest(corpus_dir, {})
            for probe in self.probes:
                question = probe["question"]
                expected = fresh.search(question["question"], question["as_of"])
                try:
                    actual = cand.search(question["question"], question["as_of"])
                except (WorkerError, OSError):
                    self.match = False
                    continue
                if actual != expected:
                    self.match = False


def evaluate_candidate(cand, probes, corpus_dir, documents, doc_name, config,
                       initial=None, rebuild=None):
    """Ingest once, then measure the three phases without re-ingesting."""
    phases = {}
    ingest_error = None
    incremental = 0
    visible = dict(initial or {})
    began = time.perf_counter()
    try:
        cand.ingest(corpus_dir, dict(config))
    except Exception as exc:
        ingest_error = "ingest failed: %s: %s" % (type(exc).__name__, exc)
    ingestion = time.perf_counter() - began
    for phase in PHASES:
        if phase != "before":
            # Incremental only: the corpus is never ingested again here.
            try:
                if phase == "after-update":
                    cand.add_document(doc_name, documents[doc_name])
                else:
                    cand.remove_document(doc_name)
            except Exception as exc:
                # A candidate that cannot update its index fails the rest of
                # its own study instead of crashing the whole run.
                ingest_error = "%s failed: %s: %s" % (
                    phase, type(exc).__name__, exc)
            incremental += 1
            if phase == "after-update":
                visible[doc_name] = documents[doc_name]
            else:
                visible.pop(doc_name, None)
        phases[phase] = {probe["label"]: ask(cand, probe, ingest_error)
                         for probe in probes}
        if rebuild is not None:
            rebuild(cand, phase, visible, ingest_error is not None)
    pre = probes[0]["expected"]
    post = probes[1]["expected"]
    storage = 0 if ingest_error else cand.storage_bytes()
    cand.close()  # release the index before the next candidate is measured

    def current_holds(phase, value):
        return is_correct(value, phases[phase]["current"]["answer"])

    def passed(phase, label):
        return phases[phase][label]["pass"]

    return {
        "name": cand.name, "version": cand.version, "model": cand.model,
        "role": cand.role, "competitive": cand.competitive,
        "instrumented": cand.instrumented,
        "ingestion_seconds": ingestion,
        "storage_bytes": storage,
        "error": ingest_error,
        "phases": phases,
        "stale_before": current_holds("before", pre)
                        and not current_holds("before", post),
        "correction": passed("after-update", "historical")
                      and passed("after-update", "current"),
        "deletion": current_holds("after-delete", pre)
                    and not current_holds("after-delete", post)
                    and passed("after-delete", "historical"),
        "ingest": {"full": 1, "incremental": incremental},
    }


def run_lifecycle(seed, size, mutations, event_number, names, base=None,
                  environ=None, measurement_version=2):
    """Run the lifecycle study for one event; returns (id, record, path)."""
    environ = os.environ if environ is None else environ
    base = base or registry.home()
    # Bad world parameters are reported by the generator; only then is the
    # event number checked against the events that world actually has.
    world = generate_world(seed, size, mutations)
    events = world.get("events") or []
    if not 1 <= event_number <= len(events):
        raise LifecycleError("event out of range")
    event = events[event_number - 1]
    kind, entity_id = event_fact(event)
    entity_name = index(world)[entity_id]["name"]
    year = event["year"]

    lifecycle_id = next_lifecycle_id(base)
    directory = lifecycle_dir(base, lifecycle_id)
    os.makedirs(directory)

    documents = get_renderer("template").render(world)
    doc_name = "%s.md" % event["id"]
    if doc_name not in documents:
        raise LifecycleError("event document not found: %s" % doc_name)
    # The candidate starts out blind of the event: every document but its own.
    initial = {name: text for name, text in sorted(documents.items())
               if name != doc_name}
    if measurement_version == 2:
        from ivik.validation.truth import parse_document
        initial = {name: text for name, text in initial.items()
                   if parse_document(text)[0] < year}
    elif measurement_version != 1:
        raise LifecycleError('measurement version must be 1 or 2')
    corpus_dir = os.path.join(directory, "corpus")
    write_corpus(initial, corpus_dir)

    probes = phase_probes(world, event, kind, entity_id, entity_name)
    config = {"seed": seed, "size": size, "mutations": mutations,
              "lifecycle_id": lifecycle_id,
              "work_dir": os.path.join(directory, "work")}
    results = []
    for name in names:
        cls = spec_for(name)
        reason = cls.unavailable(environ)
        if reason:
            raise LifecycleError("candidate unavailable: %s: %s"
                                 % (name, reason))
        from .process import CandidateProcess, WorkerError
        rebuild = None
        if parse_pathfinder(name) is not None:
            rebuild = RebuildCheck(name, probes,
                                   os.path.join(directory, "rebuild", name))
        try:
            with CandidateProcess(name) as worker:
                if measurement_version == 2:
                    result = evaluate_strict_candidate(worker, world, probes, initial,
                                                       corpus_dir, documents, doc_name,
                                                       rebuild=rebuild)
                else:
                    result = evaluate_candidate(worker, probes, corpus_dir,
                                                documents, doc_name, config,
                                                initial=initial, rebuild=rebuild)
                result['security'] = dict(worker.security, established=True)
                if rebuild is not None:
                    result['rebuild'] = {'match': rebuild.match}
                results.append(result)
        except (WorkerError, OSError) as exc:
            raise LifecycleError('OS isolated lifecycle failed: %s' % exc) from exc

    record = {
        "lifecycle_id": lifecycle_id,
        "measurement_version": measurement_version,
        "seed": seed, "size": size, "mutations": mutations,
        "event": event_number, "event_id": event["id"],
        "year": year, "type": event["type"],
        "fact": kind, "entity": entity_name, "document": doc_name,
        "pre_value": probes[0]["expected"], "post_value": probes[1]["expected"],
        "phases": list(PHASES),
        "hashes": {"world": hashlib.sha256(dump_world(world)).hexdigest(),
                   "corpus": corpus_hash(initial)},
        "ingest": {"full": 1, "incremental": 2},
        "candidates": results,
    }
    path = os.path.join(directory, "result.json")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")
    return lifecycle_id, record, path


def evaluate_strict_candidate(cand, world, probes, initial, corpus_dir, documents, doc_name,
                              rebuild=None):
    """Keep one OS-isolated process through ingest, update and deletion.

    An unavailable current fact requires abstention. Historical probes retain
    their original truth. Canonical truth is recorded separately from what is
    answerable in the corpus at this phase.
    """
    from ivik.evaluation.strict import aggregate, score_answer
    from ivik.validation.facts import FactIndex, derive_path
    from .measurement import measure
    phases = {}
    visible = dict(initial)
    failure = None
    start = time.perf_counter()
    try:
        cand.ingest(corpus_dir, {})
    except Exception as exc:
        failure = 'ingest failed: %s' % exc
    ingestion = time.perf_counter() - start
    for phase in PHASES:
        if phase != 'before':
            try:
                if phase == 'after-update':
                    cand.add_document(doc_name, documents[doc_name])
                else:
                    cand.remove_document(doc_name)
            except Exception as exc:
                failure = '%s failed: %s' % (phase, exc)
            if phase == 'after-update':
                visible[doc_name] = documents[doc_name]
            else:
                visible.pop(doc_name, None)
        facts = FactIndex(visible)
        phases[phase] = {}
        for probe in probes:
            q = probe['question']
            expected, _, path = derive_path(world, q)
            support = facts.proof(path, q['as_of'])
            available = all(support)
            truth = {'available': available, 'expected': expected if available else 'unknown'}
            raw, evidence, error = None, None, failure
            began = time.perf_counter()
            if not error:
                try:
                    raw = cand.answer(q)
                    evidence = cand.last_evidence_refs()
                except Exception as exc:
                    error = str(exc)
            record = measure(q, truth, {'path': path}, facts, raw, evidence, error)
            record.update({'pass': record['correct'], 'canonical_expected': expected,
                           'supporting_path': path, 'support': support,
                           'latency_ms': (time.perf_counter() - began) * 1000})
            phases[phase][probe['label']] = record
        if rebuild is not None:
            rebuild(cand, phase, visible, failure is not None)
    pre = probes[0]['expected']
    records = [r for phase in phases.values() for r in phase.values()]
    return {'name': cand.name, 'version': cand.version, 'model': cand.model,
            'role': cand.role, 'competitive': cand.competitive, 'instrumented': cand.instrumented,
            'phases': phases, 'ingestion_seconds': ingestion, 'error': failure,
            'failures': sum(r['error'] is not None for r in records),
            'storage_bytes': cand.storage_bytes() if not failure else 0,
            'stale_before': score_answer(pre, True, phases['before']['current']['answer']),
            'correction': all(r['correct'] for r in phases['after-update'].values()),
            'deletion': all(r['correct'] for r in phases['after-delete'].values()),
            'deletion_definition': 'abstain on unsupported current truth; retain historical answer',
            'ingest': {'full': 1, 'incremental': 2}, **aggregate(records)}


def lifecycle_lines(lifecycle_id, record, path):
    """Stdout of ``run-lifecycle``."""
    lines = ["LIFECYCLE %s event=%d year=%d type=%s"
             % (lifecycle_id, record["event"], record["year"], record["type"])]
    for cand in record["candidates"]:
        for phase in record["phases"]:
            results = cand["phases"][phase]
            lines.append("PHASE %s candidate=%s historical=%s current=%s"
                         % (phase, cand["name"],
                            "pass" if results["historical"]["pass"] else "fail",
                            "pass" if results["current"]["pass"] else "fail"))
        lines.append("CLASSIFY %s stale_before=%s correction=%s deletion=%s"
                     % (cand["name"],
                        "yes" if cand["stale_before"] else "no",
                        "pass" if cand["correction"] else "fail",
                        "pass" if cand["deletion"] else "fail"))
        lines.append("INGEST %s full=%d incremental=%d"
                     % (cand["name"], cand["ingest"]["full"],
                        cand["ingest"]["incremental"]))
        if "rebuild" in cand:
            lines.append("REBUILD %s match=%s"
                         % (cand["name"],
                            "yes" if cand["rebuild"]["match"] else "no"))
    lines.append("RESULT %s" % path)
    return lines
