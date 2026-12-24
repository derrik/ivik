"""Command-line dispatcher for IVIK."""

import argparse
import hashlib
import json
import os
import re
import sys


class CLIError(Exception):
    """User-facing error: printed as 'error: <msg>' with exit code 2."""


# Marks a run-frontier option that was not given on the command line, so
# 'run-frontier --config' can tell which settings the caller tried to override.
_UNSET = object()


class OutcomeUnknownError(CLIError):
    """A request was sent but its result is not known: exit code 3."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise CLIError(message)


def _cmd_generate_world(args):
    from ivik.world import WorldError, dump_world, generate_world
    try:
        world = generate_world(args.seed, args.size, args.mutations)
    except WorldError as exc:
        raise CLIError(str(exc))
    data = dump_world(world)
    try:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "world.json"), "wb") as handle:
            handle.write(data)
    except OSError as exc:
        raise CLIError("cannot write world: %s" % exc)
    return ["WORLD %s" % hashlib.sha256(data).hexdigest()]


def load_world(world_dir):
    path = os.path.join(world_dir, "world.json")
    if not os.path.isfile(path):
        raise CLIError("world not found: %s" % path)
    try:
        with open(path, "rb") as handle:
            return json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise CLIError("cannot read world: %s" % exc)


_NARRATIVE_OPTIONS = ("annotations", "families", "doc_length", "variation",
                      "distractors", "ambiguity", "coreference", "history",
                      "conflicts")
_LEVEL_OPTIONS = ("variation", "distractors", "ambiguity", "coreference",
                  "history", "conflicts")


def _option(dest):
    return "--" + dest.replace("_", "-")


def _inside(path, parent):
    path, parent = os.path.realpath(path), os.path.realpath(parent)
    return path == parent or path.startswith(parent.rstrip(os.sep) + os.sep)


_LLM_OPTIONS = ("claims", "replay", "provider", "mock_script", "model",
                "max_attempts", "input_price_per_mtok",
                "output_price_per_mtok", "live", "audit_sample")


_ACQUIRE_FOREIGN = ("world", "renderer", "families", "doc_length", "claims",
                    "replay", "provider", "model", "max_attempts",
                    "audit_sample") + _LEVEL_OPTIONS


def _render_acquire(args):
    from ivik.knowledge import KnowledgeError
    from ivik.knowledge import llm_extract
    from ivik.knowledge.store import acquire
    for dest in _ACQUIRE_FOREIGN:
        if getattr(args, dest, None) not in (None, False):
            raise CLIError("option not allowed with --acquire: %s"
                           % _option(dest))
    extractor = args.extractor or "deterministic"
    if args.annotations is not None and extractor != "oracle":
        raise CLIError("option requires --extractor oracle: --annotations")
    source = None
    if args.estimate:
        if extractor != "frontier":
            raise CLIError("--estimate requires --extractor frontier")
        try:
            return llm_extract.estimate(args.corpus, args.input_price_per_mtok,
                                        args.output_price_per_mtok,
                                        args.max_cost_usd)
        except KnowledgeError as exc:
            raise CLIError(str(exc))
    if extractor in ("mock-llm", "local-llm", "frontier"):
        # Extractor preconditions are checked before the required arguments,
        # so a missing key, script or URL is reported even without --out.
        try:
            source = llm_extract.make_extractor(extractor, args)
        except llm_extract.LLMExtractError as exc:
            raise CLIError(str(exc))
    if extractor == "oracle" and args.annotations is None:
        # Checked before the required arguments, like the LLM extractors.
        raise CLIError("oracle extractor requires --annotations")
    try:
        if args.corpus is None or (args.out is None and not args.estimate):
            missing = [_option(d) for d in ("corpus", "out")
                       if getattr(args, d) is None
                       and not (d == "out" and args.estimate)]
            raise CLIError("the following arguments are required: %s"
                           % ", ".join(missing))
        if source is not None:
            path, info = acquire(args.corpus, args.out, extractor,
                                 extract=source.extract)
            return _acquire_lines(extractor, info, path,
                                  getattr(source, "malformed", 0),
                                  getattr(source, "unprovenanced", 0))
        if extractor == "oracle":
            from ivik.knowledge.evaluate import oracle_acquire
            path, info = oracle_acquire(args.corpus, args.annotations,
                                        args.out)
            return _acquire_lines(extractor, info, path)
        if extractor not in ("deterministic", "deterministic-noid"):
            raise CLIError("extractor not supported: %s" % extractor)
        path, info = acquire(args.corpus, args.out, extractor)
    except (KnowledgeError, OSError, llm_extract.LLMExtractError) as exc:
        raise CLIError(str(exc))
    finally:
        if source is not None:
            source.close()
    return _acquire_lines(extractor, info, path)


def _acquire_lines(extractor, info, path, malformed=0, unprovenanced=0):
    from ivik.knowledge.store import MODALITIES
    counts, update = info["modality"], info["update"]
    return ["ACQUIRE extractor=%s documents=%d claims=%d entities=%d" % (
                extractor, info["documents"], info["claims"], info["entities"]),
            "MODALITY " + " ".join("%s=%d" % (m, counts[m]) for m in MODALITIES),
            "IDENTITY merged_aliases=%d ambiguous=%d unresolved_pronouns=%d" % (
                info["merged"], info["ambiguous"], info["unresolved"]),
            "UPDATE added=%d changed=%d removed=%d unchanged=%d" % (
                update["added"], update["changed"], update["removed"],
                update["unchanged"]),
            "REJECTED malformed=%d unprovenanced=%d" % (malformed,
                                                        unprovenanced),
            "STORE %s" % path]


def _cmd_render_corpus(args):
    from ivik.render import RenderError, get_renderer, write_corpus
    if args.acquire:
        return _render_acquire(args)
    if args.extractor is not None or args.corpus is not None:
        raise CLIError("option requires --acquire: %s"
                       % ("--extractor" if args.extractor is not None
                          else "--corpus"))
    if args.estimate or args.max_cost_usd is not None:
        raise CLIError("option requires --acquire: %s"
                       % ("--estimate" if args.estimate else "--max-cost-usd"))
    if args.renderer is None:
        args.renderer = "template"
    if args.renderer == "llm":
        return _render_llm(args)
    missing = [_option(d) for d in ("world", "out") if getattr(args, d) is None]
    if missing:
        raise CLIError("the following arguments are required: %s"
                       % ", ".join(missing))
    for dest in _LLM_OPTIONS:
        if getattr(args, dest) not in (None, False):
            raise CLIError("option requires --renderer llm: %s" % _option(dest))
    if args.renderer != "narrative":
        for dest in _NARRATIVE_OPTIONS:
            if getattr(args, dest, None) is not None:
                raise CLIError("option requires --renderer narrative: %s"
                               % _option(dest))
    else:
        return _render_narrative(args)
    try:
        renderer = get_renderer(args.renderer)
    except RenderError as exc:
        raise CLIError(str(exc))
    world = load_world(args.world)
    try:
        documents = renderer.render(world)
    except (KeyError, TypeError, ValueError) as exc:
        raise CLIError("invalid world: %s" % exc)
    try:
        digest = write_corpus(documents, args.out)
    except OSError as exc:
        raise CLIError("cannot write corpus: %s" % exc)
    return ["CORPUS %d %s" % (len(documents), digest)]


def _render_llm(args):
    from ivik.narrative import llm_render
    provider = args.provider or "mock"
    if provider not in llm_render.PROVIDERS:
        raise CLIError("unknown provider: %s" % provider)
    # Checked before anything else, so that nothing is read or written.
    if provider != "mock" and not args.live:
        raise CLIError("live provider requires --live")
    if (args.claims is None) == (args.replay is None):
        raise CLIError("one of --claims or --replay is required")
    if args.world is not None:
        raise CLIError("--world is not used with --renderer llm")
    for dest in _NARRATIVE_OPTIONS:
        if getattr(args, dest) is not None:
            raise CLIError("option requires --renderer narrative: %s"
                           % _option(dest))
    if args.out is None:
        raise CLIError("the following arguments are required: --out")
    # Replaying an archive onto itself rewrites its own corpus.
    in_place = (args.replay is not None and
                os.path.realpath(args.replay) == os.path.realpath(args.out))
    if not in_place and os.path.exists(args.out) and (
            not os.path.isdir(args.out) or os.listdir(args.out)):
        raise CLIError("--out must be empty or absent")
    try:
        if args.replay is not None:
            return llm_render.replay(args.replay, args.out)
        return _render_llm_claims(args, provider, llm_render)
    except llm_render.LLMRenderError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write archive: %s" % exc)


def _render_llm_claims(args, provider, llm_render):
    max_attempts = 3 if args.max_attempts is None else args.max_attempts
    sample = 5 if args.audit_sample is None else args.audit_sample
    if max_attempts < 1:
        raise CLIError("--max-attempts must be a positive integer")
    if sample < 0:
        raise CLIError("--audit-sample must not be negative")
    prices = (args.input_price_per_mtok, args.output_price_per_mtok)
    if any(p is not None and not 0 <= p < float("inf") for p in prices):
        raise CLIError("prices must be non-negative numbers")
    if provider == "mock" and not args.mock_script:
        raise CLIError("mock provider requires --mock-script")
    data = llm_render.load_claims(args.claims)
    broker, attempts = None, []
    if provider == "mock":
        model = args.model or "mock-1"
        complete = llm_render.mock_complete(
            llm_render.load_mock_script(args.mock_script))
    else:
        from ivik.llm.client import Broker, BrokerError
        model = args.model or os.environ.get("IVIK_LLM_MODEL")
        key = os.environ.get("IVIK_LLM_API_KEY")
        if not model:
            raise CLIError("live provider requires --model or IVIK_LLM_MODEL")
        if not key:
            raise CLIError("live provider requires IVIK_LLM_API_KEY")
        try:
            broker = Broker(provider, api_key=key,
                            endpoint=os.environ.get("IVIK_LLM_URL") or None)
        except BrokerError as exc:
            raise CLIError(str(exc))
        complete = llm_render.live_complete(broker, model)
    try:
        admitted, outcomes = llm_render.render(
            data, complete, provider, model, max_attempts, prices, attempts)
    except Exception:
        # Paid attempts are kept even when a later call fails.
        if broker is not None and attempts:
            os.makedirs(args.out, exist_ok=True)
            with open(os.path.join(args.out, "attempts.jsonl"), "wb") as handle:
                handle.write(llm_render.attempts_bytes(attempts))
        raise
    finally:
        if broker is not None:
            broker.close()
    total = llm_render.totals(attempts, outcomes, prices)
    llm_render.write_archive(args.out, admitted, outcomes, attempts, total, sample)
    return llm_render.summary_lines(outcomes, total)


def _narrative_settings(args):
    """Validated NarrativeSettings from the narrative options."""
    from ivik.narrative import NarrativeSettings
    levels = {}
    for dest in _LEVEL_OPTIONS:
        value = getattr(args, dest)
        if value is None:
            levels[dest] = 1
        elif value in ("0", "1", "2"):
            levels[dest] = int(value)
        else:
            raise CLIError("%s must be 0, 1 or 2" % _option(dest))
    if args.families is not None and args.families not in ("dev", "heldout", "all"):
        raise CLIError("--families must be dev, heldout or all")
    if args.doc_length is not None and args.doc_length not in ("standard", "long"):
        raise CLIError("--doc-length must be standard or long")
    return NarrativeSettings(args.families or "dev",
                             args.doc_length or "standard", **levels)


def _render_narrative(args):
    from ivik.narrative import render_narrative, write_annotations
    from ivik.render import RenderError, write_corpus
    settings = _narrative_settings(args)
    if not args.annotations:
        raise CLIError("--annotations is required with --renderer narrative")
    if _inside(args.annotations, args.out):
        raise CLIError("--annotations must be outside --out")
    world = load_world(args.world)
    try:
        documents, annotations = render_narrative(world, settings)
    except RenderError as exc:
        raise CLIError(str(exc))
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise CLIError("invalid world: %s" % exc)
    try:
        digest = write_corpus(documents, args.out)
        write_annotations(annotations, args.annotations)
    except OSError as exc:
        raise CLIError("cannot write corpus: %s" % exc)
    return ["CORPUS %d %s" % (len(documents), digest),
            "ANNOTATIONS claims=%d evidence=%d entities=%d" % (
                len(annotations["claims.json"]), len(annotations["evidence.json"]),
                len(annotations["entities.json"]))]


# Options that only mean something with, or only without, --paired.
_PAIRED_ONLY = ("seed", "size", "mutations", "families", "doc_length",
                "publication") + _LEVEL_OPTIONS
_UNPAIRED_ONLY = ("world", "annotations", "corpus",
                  "question_style", "max_hops")


def _generate_paired(args):
    from ivik.benchmark import BenchmarkError
    from ivik.narrative.benchmark import BenchmarkV4Error
    from ivik.narrative.paired import PairedError, build_paired
    from ivik.narrative.study import build_study
    from ivik.render import RenderError
    from ivik.world import WorldError
    for dest in _UNPAIRED_ONLY:
        if getattr(args, dest) is not None:
            raise CLIError("option is not used with --paired: %s" % _option(dest))
    if args.benchmark_version != 1:  # the parser default
        raise CLIError("option is not used with --paired: --benchmark-version")
    missing = [_option(d) for d in ("seed", "out") if getattr(args, d) is None]
    if missing:
        raise CLIError("the following arguments are required: %s"
                       % ", ".join(missing))
    settings = _narrative_settings(args)
    # 005D audit: --publication matched builds the corrected study (matched
    # factorial plus delayed realism conditions); without it the original
    # five-condition layout is built unchanged.
    if args.publication not in (None, "matched"):
        raise CLIError("--publication must be matched (the original layout "
                       "is built without it)")
    builder = build_study if args.publication == "matched" else build_paired
    if os.path.exists(args.out) and (
            not os.path.isdir(args.out) or os.listdir(args.out)):
        raise CLIError("--out must be empty or absent")
    try:
        summaries, pairs = builder(
            args.out, args.seed, 5 if args.size is None else args.size,
            4 if args.mutations is None else args.mutations,
            args.per_category, settings)
    except (BenchmarkError, BenchmarkV4Error, PairedError, RenderError,
            WorldError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write study: %s" % exc)
    return ["CONDITION %(condition)s documents=%(documents)d "
            "questions=%(questions)d corpus=%(corpus)s benchmark=%(benchmark)s"
            % summary for summary in summaries] + ["PAIRS %d" % pairs]


def _cmd_generate_benchmark(args):
    from ivik.benchmark import BenchmarkError, build_benchmark, dump_json
    if args.paired:
        return _generate_paired(args)
    missing = [_option(d) for d in ("world", "out") if getattr(args, d) is None]
    if missing:
        raise CLIError("the following arguments are required: %s"
                       % ", ".join(missing))
    for dest in _PAIRED_ONLY:
        if getattr(args, dest) is not None:
            raise CLIError("option requires --paired: %s" % _option(dest))
    version = args.benchmark_version
    if version == 4 and (getattr(args, "annotations", None) is None) != (
            getattr(args, "corpus", None) is None):
        raise CLIError("--annotations and --corpus are required for benchmark version 4")
    if version == 4 and getattr(args, "annotations", None) is not None:
        return _generate_v4(args)
    world = load_world(args.world)
    if version not in (1, 2, 3):
        raise CLIError("benchmark version must be 1, 2 or 3")
    try:
        questions, answers, manifest = build_benchmark(
            world, args.per_category, version)
    except BenchmarkError as exc:
        raise CLIError(str(exc))
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise CLIError("invalid world: %s" % exc)
    data = dump_json(questions)
    try:
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "questions.json"), "wb") as handle:
            handle.write(data)
        with open(os.path.join(args.out, "answers.json"), "wb") as handle:
            handle.write(dump_json(answers))
        with open(os.path.join(args.out, "manifest.json"), "wb") as handle:
            handle.write(dump_json(manifest))
    except OSError as exc:
        raise CLIError("cannot write benchmark: %s" % exc)
    lines = ["BENCHMARK %d %s"
             % (len(questions), hashlib.sha256(data).hexdigest())]
    if version >= 2:
        lines.append("UNIQUE %d/%d" % (manifest["unique_total"],
                                       manifest["requested_total"]))
    return lines


def _generate_v4(args):
    from ivik.benchmark import dump_json
    from ivik.narrative.benchmark import BenchmarkV4Error, generate_v4
    style = args.question_style if args.question_style is not None else "natural"
    if style not in ("v3", "natural"):
        raise CLIError("--question-style must be v3 or natural")
    max_hops = 4
    if args.max_hops is not None:
        try:
            max_hops = int(args.max_hops)
        except ValueError:
            max_hops = 0
        if not 2 <= max_hops <= 5:
            raise CLIError("--max-hops must be between 2 and 5")
    world = load_world(args.world)
    try:
        questions, answers, manifest = generate_v4(
            world, args.annotations, args.corpus, args.per_category, style,
            max_hops)
    except BenchmarkV4Error as exc:
        raise CLIError(str(exc))
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise CLIError("invalid annotations: %s" % exc)
    data = dump_json(questions)
    try:
        os.makedirs(args.out, exist_ok=True)
        for name, payload in (("questions.json", data),
                              ("answers.json", dump_json(answers)),
                              ("manifest.json", dump_json(manifest))):
            with open(os.path.join(args.out, name), "wb") as handle:
                handle.write(payload)
    except OSError as exc:
        raise CLIError("cannot write benchmark: %s" % exc)
    return ["BENCHMARK %d %s" % (len(questions), hashlib.sha256(data).hexdigest()),
            "UNIQUE %d/%d" % (manifest["unique_total"], manifest["requested_total"])]


_VALIDATE_KNOWLEDGE_FOREIGN = ("world", "benchmark", "benchmark_version",
                               "chronicle", "protocol", "worlds")


def _cmd_validate_knowledge(args):
    """validate-benchmark --knowledge: score a store against gold (E1-E3)."""
    for dest in _VALIDATE_KNOWLEDGE_FOREIGN:
        if getattr(args, dest) not in (None, False):
            raise CLIError("option not allowed with --knowledge: %s"
                           % _option(dest))
    from ivik.knowledge import KnowledgeError
    from ivik.knowledge.evaluate import validate
    try:
        return validate(args.knowledge, args.annotations, args.corpus)
    except KnowledgeError as exc:
        raise CLIError(str(exc))


def _cmd_validate_benchmark(args):
    if getattr(args, "knowledge", None) is not None:
        return _cmd_validate_knowledge(args)
    if getattr(args, "chronicle", False):
        return _cmd_validate_chronicle(args)
    missing = [_option(dest) for dest in ("world", "benchmark", "corpus")
               if getattr(args, dest) is None]
    if missing:
        raise CLIError("the following arguments are required: %s"
                       % ", ".join(missing))
    from ivik.validation import validate_benchmark
    world = load_world(args.world)
    questions_path = os.path.join(args.benchmark, "questions.json")
    answers_path = os.path.join(args.benchmark, "answers.json")
    if not os.path.isfile(questions_path):
        raise CLIError("benchmark not found: %s" % questions_path)
    if not os.path.isfile(answers_path):
        raise CLIError("benchmark not found: %s" % answers_path)
    if not os.path.isdir(args.corpus):
        raise CLIError("corpus not found: %s" % args.corpus)
    try:
        with open(questions_path, "rb") as handle:
            questions = json.loads(handle.read().decode("utf-8"))
        with open(answers_path, "rb") as handle:
            answers = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise CLIError("cannot read benchmark: %s" % exc)
    documents = {}
    try:
        for name in sorted(os.listdir(args.corpus)):
            if name.endswith(".md"):
                with open(os.path.join(args.corpus, name), "rb") as handle:
                    documents[name] = handle.read().decode("utf-8")
    except OSError as exc:
        raise CLIError("cannot read corpus: %s" % exc)
    version = args.benchmark_version
    manifest_path = os.path.join(args.benchmark, 'manifest.json')
    if version is None and os.path.isfile(manifest_path):
        try:
            with open(manifest_path, encoding='utf-8') as handle:
                version = json.load(handle)['benchmark_version']
        except (OSError, ValueError, KeyError) as exc:
            raise CLIError('cannot read benchmark manifest: %s' % exc)
    if version == 4:
        if not args.annotations:
            raise CLIError('--annotations is required for benchmark version 4')
        from ivik.validation.narrative import (NarrativeValidationError,
                                               validate_v4_dirs)
        try:
            lines, ok = validate_v4_dirs(questions, answers, documents,
                                         args.annotations)
        except NarrativeValidationError as exc:
            raise CLIError(str(exc))
        return lines, 0 if ok else 1
    if version == 3:
        from ivik.validation.facts import validate_paths
        issues, proofs = validate_paths(world, questions, answers, documents)
        lines = ['VALIDATION fact-path-v1 checked=%d issues=%d' % (len(proofs), len(issues))]
        lines.extend(issues)
        lines.append('INVALID' if issues else 'VALID')
        return lines, 1 if issues else 0
    if version not in (None, 1, 2):
        raise CLIError('benchmark version must be 1, 2 or 3')
    lines, ok = validate_benchmark(world, questions, answers, list(documents.values()),
                                   args.per_category)
    return lines, 0 if ok else 1


def _cmd_validate_chronicle(args):
    """validate-benchmark --chronicle: audit the frozen frontier protocol."""
    from ivik.runner.chronicle import DEFAULT_PROTOCOL, audit, ChronicleError
    for dest in ("world", "benchmark", "corpus", "annotations"):
        if getattr(args, dest) is not None:
            raise CLIError("settings are fixed by --chronicle")
    protocol = args.protocol or DEFAULT_PROTOCOL
    if args.worlds is not None:
        seeds = _protocol_world_count(protocol)
        if not 1 <= args.worlds <= seeds:
            raise CLIError("--worlds must be between 1 and %d" % seeds)
    try:
        lines, code = audit(protocol, args.worlds)
    except ChronicleError as exc:
        raise CLIError(str(exc))
    return lines, code


def _protocol_world_count(protocol_path):
    import json as _json
    from ivik.runner.chronicle import protocol_seeds
    try:
        with open(protocol_path, encoding="utf-8") as handle:
            worlds = _json.load(handle)["worlds"]
    except Exception:
        return len(protocol_seeds(10))
    return max(1, len(worlds))


def _cmd_list_candidates(args):
    from ivik.candidate_specs import LISTING
    return ["%s %s" % pair for pair in LISTING]


def _cmd_list_retrievers(args):
    from ivik.retrieval import registry
    if getattr(args, "components", False):
        return (["POOL %s architecture=%s" % (spec.name, spec.architecture)
                 for spec in registry.POOLS]
                + ["RANKER %s model=%s" % pair for pair in registry.RANKERS]
                + ["SELECTOR %s" % name for name in registry.SELECTORS])
    specs = list(registry.RETRIEVERS)
    if getattr(args, "all", False):
        # --all additionally lists the seventeen explorer retrievers.
        specs = specs + list(registry.EXPLORERS)
    lines = []
    for spec in specs:
        reason = registry.unavailable_reason(spec.name, os.environ)
        head = "RETRIEVER %s architecture=%s model=%s" % (
            spec.name, spec.architecture, spec.model)
        if reason is None:
            lines.append(head + " status=available")
        else:
            lines.append(head + " status=unavailable: %s" % reason)
    return lines


def _cmd_list_models(args):
    from ivik.retrieval import models
    return models.listing(os.environ)


def _cmd_fetch_model(args):
    from ivik.retrieval import models
    try:
        line, _digest, _count = models.fetch_model(args.model, args.source,
                                                   os.environ)
    except models.ModelError as exc:
        raise CLIError(str(exc))
    return [line]


def _search_knowledge(args):
    from ivik.knowledge import KnowledgeError
    from ivik.knowledge.store import search
    for dest in ("corpus", "retriever", "query", "depth", "token_budget",
                 "max_expansions", "trace"):
        if getattr(args, dest) is not None:
            raise CLIError("option not allowed with --knowledge: %s"
                           % _option(dest))
    if args.entity is None:
        raise CLIError("the following arguments are required: --entity")
    via = None
    if args.via is not None:
        via = args.via.split(",")
    try:
        return search(args.knowledge, args.entity, args.as_of, via,
                      args.established_only)
    except KnowledgeError as exc:
        raise CLIError(str(exc))


def _cmd_search_corpus(args):
    from ivik.retrieval import registry
    if args.knowledge is not None:
        return _search_knowledge(args)
    for dest in ("entity", "via"):
        if getattr(args, dest) is not None:
            raise CLIError("option requires --knowledge: %s" % _option(dest))
    if args.established_only:
        raise CLIError("option requires --knowledge: --established-only")
    missing = [_option(d) for d in ("corpus", "retriever", "query", "as_of")
               if getattr(args, d) is None]
    if missing:
        raise CLIError("the following arguments are required: %s"
                       % ", ".join(missing))
    if args.depth is None:
        args.depth = 8
    from ivik.runner.process import CandidateProcess, WorkerError
    name = args.retriever
    if not registry.is_retriever(name):
        raise CLIError("unknown retriever: %s" % name)
    if args.depth < 1:
        raise CLIError("--depth must be at least 1")
    pathfinder = registry.parse_pathfinder(name) is not None
    options = (("--token-budget", args.token_budget),
               ("--max-expansions", args.max_expansions),
               ("--trace", args.trace))
    for option, value in options:
        if value is not None and not pathfinder:
            raise CLIError("option requires a pathfinder retriever: %s"
                           % option)
    for option, value in options[:2]:
        if value is not None and value < 1:
            raise CLIError("%s must be at least 1" % option)
    if not os.path.isdir(args.corpus):
        raise CLIError("corpus not found: %s" % args.corpus)
    reason = registry.unavailable_reason(name, os.environ)
    if reason:
        raise CLIError("retriever unavailable: %s: %s" % (name, reason))
    try:
        with CandidateProcess(name) as worker:
            worker.ingest(args.corpus, {})
            hits = worker.search(args.query, args.as_of, depth=args.depth,
                                 token_budget=args.token_budget,
                                 max_expansions=args.max_expansions,
                                 trace=args.trace is not None)
    except (WorkerError, OSError) as exc:
        raise CLIError("cannot search corpus: %s" % exc)
    lines = ["SEARCH %s hits=%d" % (name, len(hits))]
    for rank, hit in enumerate(hits, 1):
        score = hit.get("score")
        lines.append("HIT %d %s:%d score=%s %s" % (
            rank, hit["document"], hit["line"],
            "n/a" if score is None else "%.6f" % score, hit["text"]))
    if args.trace is not None:
        try:
            with open(args.trace, "w", encoding="utf-8") as handle:
                json.dump(worker.last_trace(), handle, indent=2,
                          sort_keys=True)
                handle.write("\n")
        except OSError as exc:
            raise CLIError("cannot write trace: %s" % exc)
    if pathfinder:
        lines.extend(_pathfinder_lines(name, worker.last_trailer()))
    else:
        lines.extend(_trailer_lines(name, worker.last_trailer()))
    return lines


def _pathfinder_lines(name, trailer):
    """PATHFIND / GRAPH / IDENTITY / LATENCY lines for search-corpus."""
    lines = ["PATHFIND %s pool=%d duplicates=%d selected=%d rejected_budget=%d"
             " paths=%d stop=%s sufficiency=%d/%d"
             % (name, trailer["pool"], trailer["duplicates"],
                trailer["selected"], trailer["rejected_budget"],
                trailer["paths"], trailer["stop"], trailer["covered"],
                trailer["concepts"])]
    graph = trailer.get("graph")
    if graph:
        lines.append(_graph_line(graph))
    identity = trailer.get("identity")
    if identity:
        lines.append("IDENTITY entities=%d heading=%d assertion_only=%d"
                     " ambiguous=%d"
                     % (identity["entities"], identity["heading"],
                        identity["assertion_only"], identity["ambiguous"]))
    latency = trailer["latency_ms"]
    lines.append("LATENCY %s explore_ms=%.3f rank_ms=%.3f select_ms=%.3f"
                 " total_ms=%.3f"
                 % (name, latency["explore"], latency["rank"],
                    latency["select"], latency["total"]))
    return lines


def _graph_line(graph):
    return "GRAPH entities=%d edges=%d current=%d conflicts=%d" % (
        graph["entities"], graph["edges"], graph["current"],
        graph["conflicts"])


def _trailer_lines(name, trailer):
    """Explorer trailer lines (GATE / EXPLORE / GRAPH) for search-corpus."""
    lines = []
    if not trailer:
        return lines
    if trailer.get("kind") == "gate":
        lines.append("GATE gated-hash query_entities=%d passed=%d verdict=%s"
                     % (trailer["query_entities"], trailer["passed"],
                        trailer["verdict"]))
    else:
        lines.append("EXPLORE %s hops=%d steps=%d entities=%d"
                     % (name, trailer["hops"], trailer["steps"],
                        trailer["entities"]))
    graph = trailer.get("graph")
    if graph:
        lines.append(_graph_line(graph))
    return lines


def _cmd_run_experiment(args):
    from ivik.runner import RunnerError, parse_candidates, run_experiment
    from ivik.benchmark import BenchmarkError
    from ivik.world import WorldError
    try:
        if args.benchmark_version not in (1, 2, 3):
            raise RunnerError("benchmark version must be 1, 2 or 3")
        names = parse_candidates(args.candidates, args.include_oracle)
        run_id, results, path = run_experiment(
            args.seed, args.size, args.mutations, args.per_category, names,
            args.include_oracle, benchmark_version=args.benchmark_version,
            dataset_role=args.dataset_role)
    except (RunnerError, WorldError, BenchmarkError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write run: %s" % exc)
    lines = ["RUN %s" % run_id]
    for r in results:
        if r["status"] == "skipped":
            lines.append("CANDIDATE %s skipped: %s" % (r["name"], r["reason"]))
        else:
            lines.append("CANDIDATE %s accuracy=%.3f failures=%d"
                         % (r["name"], r["accuracy"], r["failures"]))
            if 'metrics' in r:
                lines.append('METRICS %s %s' % (r['name'], ' '.join(
                    '%s=%s' % (key, 'n/a' if value is None else '%.3f' % value)
                    for key, value in r['metrics'].items())))
    for r in results:
        blocked = r.get("isolation_violations") or 0
        if blocked:
            lines.append("ISOLATION %s blocked=%d" % (r["name"], blocked))
    lines.append("RESULT %s" % path)
    return lines


def _cmd_run_lifecycle(args):
    from ivik.runner import (LifecycleError, lifecycle_lines,
                             parse_lifecycle_candidates, run_lifecycle)
    from ivik.world import WorldError
    try:
        names = parse_lifecycle_candidates(args.candidates)
        lifecycle_id, record, path = run_lifecycle(
            args.seed, args.size, args.mutations, args.event, names,
            measurement_version=args.measurement_version)
    except (LifecycleError, WorldError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write lifecycle study: %s" % exc)
    return lifecycle_lines(lifecycle_id, record, path)


def _cmd_diagnose_retrieval(args):
    from ivik.runner import DiagnoseError, RunnerError, run_diagnose
    from ivik.benchmark import BenchmarkError
    from ivik.world import WorldError
    try:
        _run_id, _record, lines = run_diagnose(
            args.seed, args.size, args.mutations, args.per_category,
            benchmark_version=args.benchmark_version)
    except (DiagnoseError, RunnerError, WorldError, BenchmarkError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write run: %s" % exc)
    return lines


def _cmd_run_multiseed(args):
    from ivik.runner import MultiseedError, RunnerError, run_multiseed
    from ivik.benchmark import BenchmarkError
    from ivik.world import WorldError
    try:
        _ms_id, _report, _path, lines = run_multiseed(
            args.seeds, args.size, args.mutations, args.per_category,
            args.candidates, benchmark_version=args.benchmark_version,
            dataset_role=args.dataset_role, fresh_worlds=args.fresh_worlds,
            repetitions=args.bootstrap_replicates)
    except (MultiseedError, RunnerError, WorldError, BenchmarkError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write multiseed study: %s" % exc)
    return lines


def _cmd_run_frontier(args):
    from ivik.runner.frontier import FrontierError, run_frontier
    from ivik.llm.client import BrokerError

    chronicle_only = ("protocol", "stage", "worlds", "arms", "estimate", "resume")
    chronicle = ("provider", "mock_script", "live", "max_calls", "max_cost_usd") + chronicle_only
    if args.chronicle:
        from ivik.runner import chronicle as runner

        for name, value in vars(args).items():
            if (name not in (*chronicle, "command", "func", "chronicle")
                    and value is not _UNSET and value is not None):
                raise CLIError("option not allowed with --chronicle: --" + name.replace("_", "-"))
        values = {name: getattr(args, name) for name in chronicle
                  if getattr(args, name) is not _UNSET}
        try:
            return runner.run_frontier(**values)
        except (runner.ChronicleError, FrontierError, BrokerError, OSError) as exc:
            raise CLIError(str(exc))
    for name in chronicle_only:
        if getattr(args, name) is not None:
            raise CLIError("unrecognized arguments: --" + name.replace("_", "-"))
    from ivik.benchmark import BenchmarkError
    from ivik.world import WorldError
    values = {k: v for k, v in vars(args).items()
              if k not in ('command', 'func', 'chronicle', *chronicle_only)}
    given = {name for name, value in values.items() if value is not _UNSET}
    values = {name: value for name, value in values.items() if value is not _UNSET}
    if values.get('fresh_worlds') is not None and values.get('config') is None:
        raise CLIError('--fresh-worlds requires --config')
    if values.get('config') is None and values.get('seed') is None:
        raise CLIError('one of --seed or --config is required')
    if values.get('config') is not None:
        if given - {'config', 'seed', 'fresh_worlds', 'mock_script', 'live'}:
            raise CLIError('settings are fixed by --config')
        if values.get('seed') is None and values.get('fresh_worlds') is None:
            raise CLIError('--config requires --seed or --fresh-worlds')
    try:
        return run_frontier(**values)
    except (FrontierError, WorldError, BenchmarkError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write frontier run: %s" % exc)


def _cmd_freeze_frontier(args):
    from ivik.runner.frontier import FrontierError, freeze_frontier
    try:
        return freeze_frontier(args.out, **{k: v for k, v in vars(args).items()
                                            if k not in ('command', 'func', 'out')})
    except FrontierError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write configuration: %s" % exc)


_COMPREHENSION_ONLY = ("families", "arms", "token_budget", "resume",
                       "freeze", "stop_after")
_COMPREHENSION_FOREIGN = ("study", "size", "mutations", "per_category",
                          "candidates", "depths", "token_budgets")


def _run_comprehension(args):
    """run-retrieval --comprehension: the 005G study (usage 4)."""
    from ivik.knowledge import KnowledgeError
    from ivik.runner.comprehension import ComprehensionError, run_comprehension
    for dest in _COMPREHENSION_FOREIGN:
        if getattr(args, dest) not in (None, _UNSET):
            raise CLIError("option not allowed with --comprehension: %s"
                           % _option(dest))
    replicates = args.bootstrap_replicates
    try:
        return run_comprehension(
            seeds=args.seeds, config=args.config,
            fresh_worlds=args.fresh_worlds, resume=args.resume,
            freeze_path=args.freeze, families=args.families, arms=args.arms,
            token_budget=args.token_budget,
            bootstrap_replicates=None if replicates is _UNSET else replicates,
            stop_after=args.stop_after)
    except (ComprehensionError, KnowledgeError) as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write comprehension run: %s" % exc)


def _cmd_run_acquisition(args):
    from ivik.acquisition import AcquisitionError
    from ivik.acquisition.study import run_acquisition
    from ivik.knowledge import KnowledgeError
    if args.stop_after is not None and args.stop_after < 1:
        raise CLIError("--stop-after must be at least 1")
    try:
        if args.estimate_paid:
            from ivik.acquisition.estimate import estimate_paid
            return estimate_paid(args.estimate_paid)
        return run_acquisition(
            seeds=args.seeds, config_path=args.config,
            fresh_worlds=args.fresh_worlds, resume=args.resume,
            freeze_path=args.freeze, families=args.families, arms=args.arms,
            token_budget=args.token_budget, reader=args.reader,
            replicates=args.bootstrap_replicates, stop_after=args.stop_after,
            live=args.live, max_cost_usd=args.max_cost_usd,
            replay=args.replay, worlds_of=args.worlds_of)
    except (AcquisitionError, KnowledgeError) as exc:
        raise CLIError(str(exc))


# run-retrieval options that may accompany --workloads.
_WORKLOAD_FLAGS = ("--workloads", "--seeds", "--config", "--fresh-worlds",
                   "--reader")
_WORKLOAD_FOREIGN = ("--neural-memory", "--profile", "--study", "--size",
                     "--mutations", "--per-category", "--candidates",
                     "--depths", "--token-budgets", "--bootstrap-replicates",
                     "--comprehension", "--families", "--arms",
                     "--token-budget", "--resume", "--freeze", "--stop-after")


def _workload_seeds(text):
    parts = [part.strip() for part in text.split(",")]
    if all(re.fullmatch(r"[0-9]{1,20}", part) for part in parts):
        seeds = [int(part) for part in parts]
        if (len(seeds) <= 5 and len(set(seeds)) == len(seeds)
                and max(seeds) <= 2147483647):
            return seeds
    raise CLIError("--seeds must contain 1 to 5 distinct integers in "
                   "0..2147483647")


# run-retrieval options that may accompany --application (006.3).
_APP_FLAGS = ("--application", "--seeds", "--config", "--fresh-worlds",
              "--reader")
_APP_FOREIGN = _WORKLOAD_FOREIGN + ("--workloads",)


def _run_application(args):
    """run-retrieval --application: validated before any state is written."""
    from ivik.application import ApplicationError
    for flag in args.app_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in _APP_FLAGS + _APP_FOREIGN
                   if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved in _APP_FOREIGN or (resolved == "--reader"
                                        and args.config is not None):
            raise CLIError("option not allowed with --application: %s"
                           % resolved)
    seeds = None if args.seeds is None else _workload_seeds(args.seeds)
    frozen = (args.config is not None, args.fresh_worlds is not None)
    if frozen != ((False, False) if seeds is not None else (True, True)):
        raise CLIError("choose --seeds or --config with --fresh-worlds")
    if seeds is None:
        if not re.fullmatch(r"[0-9a-f]{64}", args.config):
            raise CLIError("--config must be a SHA-256 digest")
        if not 1 <= args.fresh_worlds <= 10:
            raise CLIError("--fresh-worlds must be between 1 and 10")
        from ivik.application.config import load
        from ivik.application.study import fresh_seeds, run_frozen
        try:
            config, digest = load(args.config)
        except ApplicationError as exc:
            raise CLIError(str(exc))
        except OSError:
            raise CLIError("cannot access application state")
        try:
            return run_frozen(fresh_seeds(args.fresh_worlds),
                              config["reader"], digest)
        except ApplicationError as exc:
            raise CLIError(str(exc))
        except OSError:
            raise CLIError("cannot access application state")
    reader = "deterministic" if args.reader is None else args.reader
    if reader not in ("deterministic", "local"):
        raise CLIError("--reader must be deterministic or local")
    from ivik.application.study import run_development
    try:
        return run_development(seeds, reader)
    except ApplicationError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access application state")


def _run_workloads(args):
    """run-retrieval --workloads: everything is validated before any write."""
    from ivik import registry
    from ivik.workloads import WorkloadError
    for flag in args.workload_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in _WORKLOAD_FLAGS + _WORKLOAD_FOREIGN
                   if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved in _WORKLOAD_FOREIGN or (resolved == "--reader"
                                             and args.config is not None):
            raise CLIError("option not allowed with --workloads: %s"
                           % resolved)
    seeds = None if args.seeds is None else _workload_seeds(args.seeds)
    frozen = (args.config is not None, args.fresh_worlds is not None)
    if frozen != ((False, False) if seeds is not None else (True, True)):
        raise CLIError("choose --seeds or --config with --fresh-worlds")
    from ivik.workloads.config import load
    from ivik.workloads.study import (fresh_seeds, run_development, run_frozen)
    if seeds is None:
        if not 1 <= args.fresh_worlds <= 10:
            raise CLIError("--fresh-worlds must be between 1 and 10")
        if not re.fullmatch(r"[0-9a-f]{64}", args.config):
            raise CLIError("--config must be a SHA-256 digest")
        try:
            config, digest = load(args.config)
        except WorkloadError as exc:
            raise CLIError(str(exc))
        except OSError:
            raise CLIError("cannot access workload state")
        try:
            return run_frozen(fresh_seeds(args.fresh_worlds), config["reader"],
                              digest)
        except WorkloadError as exc:
            raise CLIError(str(exc))
        except OSError:
            raise CLIError("cannot access workload state")
    reader = "deterministic" if args.reader is None else args.reader
    if reader not in ("deterministic", "local"):
        raise CLIError("--reader must be deterministic or local")
    try:
        return run_development(seeds, reader)
    except WorkloadError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access workload state")


# run-retrieval options that may accompany --compiled (006.4).  --backend is
# allowed only in the --seeds development mode, never with --config.
_COMPILED_FLAGS = ("--compiled", "--seeds", "--config", "--fresh-worlds",
                   "--backend")
_COMPILED_FOREIGN = ("--workloads", "--application", "--reader",
                     "--neural-memory", "--profile", "--study", "--size",
                     "--mutations", "--per-category", "--candidates",
                     "--depths", "--token-budgets", "--bootstrap-replicates",
                     "--comprehension", "--families", "--arms",
                     "--token-budget", "--resume", "--freeze", "--stop-after")


def _run_compiled(args):
    """run-retrieval --compiled: argv validated before any state is written."""
    for flag in args.compiled_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in _COMPILED_FLAGS + _COMPILED_FOREIGN
                   if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved in _COMPILED_FOREIGN or (
                resolved == "--backend" and args.config is not None):
            raise CLIError("option not allowed with --compiled: %s" % resolved)
    backend = args.backend if args.backend is not None else "offline"
    frozen = (args.config is not None, args.fresh_worlds is not None)
    if frozen != ((False, False) if args.seeds is not None else (True, True)):
        raise CLIError("choose --seeds or --config with --fresh-worlds")
    if backend not in ("offline", "weaver"):
        raise CLIError("--backend must be offline or weaver")
    seeds = None if args.seeds is None else _workload_seeds(args.seeds)
    if args.config is not None and not re.fullmatch(r"[0-9a-f]{64}",
                                                    args.config):
        raise CLIError("--config must be a SHA-256 digest")
    from ivik.compiled import CompiledError
    from ivik.compiled.study import run_development, run_frozen
    try:
        if seeds is not None:
            return run_development(seeds, backend)
        return run_frozen(args.config, args.fresh_worlds)
    except CompiledError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access compiled state")


def _cmd_run_retrieval(args):
    if getattr(args, "compiled", False):
        if args.workloads or args.application:
            raise CLIError("choose only one of --workloads, --application "
                           "or --compiled")
        return _run_compiled(args)
    if args.backend is not None:
        raise CLIError("option requires --compiled: --backend")
    if getattr(args, "application", False) and args.workloads:
        raise CLIError("choose --workloads or --application")
    if getattr(args, "application", False):
        return _run_application(args)
    if args.workloads:
        return _run_workloads(args)
    if args.reader is not None:
        raise CLIError("option requires --workloads: --reader")
    del args.workloads, args.reader
    # The 006.4 flags never reach the legacy retrieval study.
    for name in ("compiled", "backend"):
        if hasattr(args, name):
            delattr(args, name)
    if hasattr(args, "application"):
        del args.application  # never reaches the legacy retrieval study
    if args.neural_memory:
        return _run_neural_memory(args)
    if args.profile is not None:
        raise CLIError("--profile requires --neural-memory")
    del args.neural_memory, args.profile
    from ivik.runner.retrieval import RetrievalError, run_retrieval
    if args.comprehension:
        return _run_comprehension(args)
    for dest in _COMPREHENSION_ONLY:
        if getattr(args, dest) is not None:
            raise CLIError("option requires --comprehension: %s"
                           % _option(dest))
    for dest in ("comprehension",) + _COMPREHENSION_ONLY:
        delattr(args, dest)
    values = {k: v for k, v in vars(args).items()
              if k not in ('command', 'func') and v is not _UNSET}
    given = {name for name, value in vars(args).items()
             if value is not _UNSET} - {'command', 'func'}
    if args.study is not None:
        return _run_study_retrieval(args)
    del values['study']
    given.discard('study')
    if values.get('fresh_worlds') is not None and values.get('config') is None:
        raise CLIError('--fresh-worlds requires --config')
    if values.get('config') is not None:
        if values.get('fresh_worlds') is None:
            raise CLIError('--config requires --fresh-worlds')
        if given - {'config', 'fresh_worlds', 'seeds'}:
            raise CLIError('settings are fixed by --config')
    elif values.get('seeds') is None:
        raise CLIError('one of --seeds or --config is required')
    try:
        _study_id, _report, _path, lines = run_retrieval(**values)
    except RetrievalError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write retrieval study: %s" % exc)
    return lines


def _run_neural_memory(args):
    from ivik.runner.neural_config import NeuralConfigError
    from ivik.runner.neural_memory import run_study

    forbidden = {"--study", "--size", "--mutations", "--per-category",
                 "--candidates", "--depths", "--token-budgets",
                 "--bootstrap-replicates", "--comprehension", "--families",
                 "--arms", "--token-budget", "--resume", "--freeze", "--stop-after"}
    selectors = {"--seeds", "--config", "--fresh-worlds", "--neural-memory", "--profile"}
    if args.config is not None and args.seeds is None:
        forbidden.add("--profile")
    for flag in args.neural_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in forbidden | selectors if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved in forbidden:
            raise CLIError("option not allowed with --neural-memory: %s" % resolved)
    try:
        return run_study(args.seeds, args.config, args.fresh_worlds, args.profile)
    except NeuralConfigError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access neural memory state")


def _run_study_retrieval(args):
    from ivik.runner.narrative import run_narrative
    from ivik.runner.retrieval import RetrievalError
    options = {}
    for dest, value in vars(args).items():
        if dest in ('command', 'func', 'study') or value in (None, _UNSET):
            continue
        if dest not in ('candidates', 'depths'):
            raise CLIError('settings are fixed by --study')
        options[dest] = value
    try:
        return run_narrative(args.study, **options)
    except RetrievalError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write retrieval study: %s" % exc)


# freeze-retrieval options that belong to the legacy --out invocation only;
# supplying one with --neural-memory is rejected in argv order.
_FREEZE_LEGACY_FLAGS = ("--out", "--size", "--mutations", "--per-category",
                        "--candidates", "--depths", "--token-budgets",
                        "--bootstrap-replicates")


def _argv_flags(argv=None):
    """The '--option' tokens given on the command line, in argv order."""
    flags = []
    for token in sys.argv[1:] if argv is None else argv:
        if token == "--":
            break
        if token.startswith("--"):
            flags.append(token.split("=", 1)[0])
    return flags


# freeze-retrieval --workloads: only --reader may accompany --workloads.
_FREEZE_WORKLOAD_FLAGS = ("--workloads", "--reader")


def _freeze_workloads(args):
    """freeze-retrieval --workloads [--reader]; returns the FROZEN line."""
    allowed = _FREEZE_WORKLOAD_FLAGS + _FREEZE_LEGACY_FLAGS + ("--neural-memory",
                                                              "--profile")
    for flag in args.workload_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in allowed if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved not in _FREEZE_WORKLOAD_FLAGS:
            raise CLIError("option not allowed with --workloads: %s" % resolved)
    reader = args.reader if args.reader is not None else "deterministic"
    if reader not in ("deterministic", "local"):
        raise CLIError("--reader must be deterministic or local")
    from ivik.workloads import WorkloadError
    from ivik.workloads.config import freeze
    try:
        path, digest = freeze(reader)
    except WorkloadError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access workload state")
    return ["FROZEN %s sha256=%s" % (path, digest)]


def _freeze_application(args):
    """freeze-retrieval --application: only --reader may accompany it."""
    from ivik.application import ApplicationError
    for flag in args.app_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in _APP_FLAGS + _APP_FOREIGN
                   if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved not in ("--application", "--reader"):
            raise CLIError("option not allowed with --application: %s"
                           % resolved)
    reader = args.reader if args.reader is not None else "deterministic"
    from ivik.application.config import freeze
    try:
        path, digest = freeze(reader)
    except ApplicationError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access application state")
    return ["FROZEN %s sha256=%s" % (path, digest)]


def _freeze_compiled(args):
    """freeze-retrieval --compiled [--backend]; writes the protocol config."""
    allowed = ("--compiled", "--backend")
    for flag in args.compiled_flags:
        # argparse permits unambiguous option abbreviations.
        options = [option for option in allowed + _COMPILED_FOREIGN +
                   _FREEZE_LEGACY_FLAGS
                   if option.startswith(flag)]
        resolved = flag if flag in options or len(options) != 1 else options[0]
        if resolved not in allowed:
            raise CLIError("option not allowed with --compiled: %s" % resolved)
    backend = args.backend if args.backend is not None else "offline"
    if backend not in ("offline", "weaver"):
        raise CLIError("--backend must be offline or weaver")
    from ivik.compiled import CompiledError
    from ivik.compiled.study import freeze_config
    try:
        path, digest = freeze_config(backend)
    except CompiledError as exc:
        raise CLIError(str(exc))
    except OSError:
        raise CLIError("cannot access compiled state")
    return ["FROZEN %s sha256=%s" % (path, digest)]


def _cmd_freeze_retrieval(args):
    if getattr(args, "compiled", False):
        if getattr(args, "application", False) or getattr(args, "workloads", False):
            raise CLIError("choose only one of --workloads, --application "
                           "or --compiled")
        return _freeze_compiled(args)
    if args.backend is not None:
        raise CLIError("option requires --compiled: --backend")
    if getattr(args, "application", False) and getattr(args, "workloads", False):
        raise CLIError("choose --workloads or --application")
    if getattr(args, "workloads", False):
        return _freeze_workloads(args)
    if getattr(args, "application", False):
        return _freeze_application(args)
    if getattr(args, "neural_memory", False):
        from ivik.runner.neural_config import NeuralConfigError, freeze
        for flag in args.neural_flags:
            if flag in _FREEZE_LEGACY_FLAGS:
                raise CLIError("option not allowed with --neural-memory: %s"
                               % flag)
        profile = args.profile if args.profile is not None else "cpu"
        if profile not in ("cpu", "weaver"):
            raise CLIError("--profile must be cpu or weaver")
        try:
            path, digest = freeze(profile)
        except NeuralConfigError as exc:
            raise CLIError(str(exc))
        except OSError:
            raise CLIError("cannot access neural memory state")
        return ["FROZEN %s sha256=%s" % (path, digest)]
    if args.profile is not None:
        raise CLIError("--profile requires --neural-memory")
    if args.out is None:
        raise CLIError("the following arguments are required: --out")
    from ivik.runner.retrieval import RetrievalError, freeze_retrieval
    try:
        return freeze_retrieval(args.out, **{k: v for k, v in vars(args).items()
                                             if k not in ('command', 'func', 'out',
                                                           'neural_memory', 'profile',
                                                           'workload_flags',
                                                           'workloads', 'reader',
                                                           'application',
                                                           'app_flags',
                                                           'compiled', 'backend',
                                                           'compiled_flags')})
    except RetrievalError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot write configuration: %s" % exc)


def _cmd_replay_frontier(args):
    if getattr(args, "chronicle", False):
        from ivik.runner.chronicle import ChronicleError
        from ivik.runner.chronicle_replay import replay_chronicle
        run = getattr(args, "chronicle_run", None)
        if not run:
            raise CLIError("a chronicle run id is required with --chronicle")
        try:
            return replay_chronicle(run)
        except ChronicleError as exc:
            raise CLIError(str(exc))
        except OSError as exc:
            raise CLIError("cannot read chronicle run: %s" % exc)
    if args.run is None:
        raise CLIError("the following arguments are required: --run")
    if getattr(args, "chronicle_run", None):
        raise CLIError("unrecognized arguments: %s" % args.chronicle_run)
    from ivik.runner.frontier import FrontierError, replay_frontier
    try:
        return replay_frontier(args.run)
    except FrontierError as exc:
        raise CLIError(str(exc))
    except OSError as exc:
        raise CLIError("cannot read frontier run: %s" % exc)


def _cmd_list_runs(args):
    if args.chronicle:
        from ivik.runner.chronicle import ChronicleError, list_runs
        try:
            return list_runs()
        except (ChronicleError, OSError) as exc:
            raise CLIError(str(exc))
    from ivik import registry
    base = registry.home()
    runs = registry.list_runs(base)
    lines = []
    for run in runs:
        cand_names = [c["name"] for c in run.get("candidates", []) if c.get("status") == "ok"]
        lines.append("%s seed=%d size=%d candidates=%s" % (
            run["run_id"], run["seed"], run["size"], ",".join(cand_names)))
    return lines


def _cmd_export_results(args):
    if args.chronicle is not None or args.chronicle_scaling:
        from ivik.runner.chronicle import ChronicleError
        from ivik.runner.chronicle_analysis import export_chronicle, export_scaling
        try:
            if args.chronicle is not None:
                if args.run is not None:
                    raise CLIError("--chronicle cannot be combined with --run")
                return export_chronicle(args.chronicle, args.out)
            return export_scaling(args.out)
        except (ChronicleError, OSError) as exc:
            raise CLIError(str(exc))

    from ivik import registry
    base = registry.home()
    runs = registry.list_runs(base)
    if args.run:
        runs = [r for r in runs if r["run_id"] == args.run]
        if not runs:
            raise CLIError("unknown run: %s" % args.run)
    if args.format == "json":
        import json
        output = json.dumps(runs, sort_keys=True)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(output)
            return []
        return [output]
    elif args.format == "csv":
        lines = ["run_id,candidate,competitive,accuracy,direct,paraphrase,reverse,multihop,correction,unanswerable,failures,ingestion_seconds,avg_query_latency_ms,storage_bytes,tokens"]
        revised = any(r.get('measurement_version') == 2 for r in runs)
        metric_names = ('evidence_recall', 'evidence_precision', 'factual_answer_accuracy', 'abstention_accuracy', 'answerability_accuracy', 'complete_path_recall')
        if revised:
            lines[0] += ',benchmark_version,measurement_version,dataset_role,' + ','.join(metric_names)
        for run in runs:
            for cand in run.get("candidates", []):
                if cand["status"] == "skipped":
                    continue
                row = [
                    run["run_id"],
                    cand["name"],
                    "true" if cand.get("competitive", False) else "false",
                    "%.6f" % cand["accuracy"] if cand["accuracy"] is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("direct", "") if cand["accuracy_by_category"].get("direct") is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("paraphrase", "") if cand["accuracy_by_category"].get("paraphrase") is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("reverse", "") if cand["accuracy_by_category"].get("reverse") is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("multihop", "") if cand["accuracy_by_category"].get("multihop") is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("correction", "") if cand["accuracy_by_category"].get("correction") is not None else "",
                    "%.6f" % cand["accuracy_by_category"].get("unanswerable", "") if cand["accuracy_by_category"].get("unanswerable") is not None else "",
                    str(cand["failures"]),
                    "%.6f" % cand["ingestion_seconds"],
                    "%.6f" % cand["avg_query_latency_ms"],
                    str(cand["storage_bytes"]),
                    str(cand["tokens"]) if cand["tokens"] is not None else "",
                ]
                if revised:
                    row.extend([str(run.get('benchmark_version', 1)), str(run.get('measurement_version', 1)), run.get('dataset_role', 'development')])
                    row.extend('' if cand.get('metrics', {}).get(m) is None else '%.6f' % cand['metrics'][m] for m in metric_names)
                lines.append(",".join(row))
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            return []
        return ["\n".join(lines)]
    else:
        raise CLIError("unknown format: %s" % args.format)


def _cmd_source_put(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        status, rec = store.put(
            args.id,
            args.file,
            kind=args.kind,
            author=args.author,
            observed=args.observed,
            effective=args.effective,
        )
    except V0Error as exc:
        raise CLIError(str(exc))
    if status == "UNCHANGED":
        return ["UNCHANGED %s revision=%d" % (rec.source_id, rec.revision)]
    return [
        "STORED %s revision=%d sha256=%s bytes=%d"
        % (rec.source_id, rec.revision, rec.sha256, rec.bytes)
    ]


def _cmd_source_show(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        entry, rev, text = store.show(
            args.id,
            revision=args.revision,
            as_of=args.as_of,
        )
    except V0Error as exc:
        raise CLIError(str(exc))
    effective = rev.effective if rev.effective is not None else "-"
    author = rev.author if rev.author is not None else "-"
    header = (
        "SOURCE %s kind=%s revision=%d of=%d observed=%s effective=%s "
        "author=%s sha256=%s bytes=%d"
        % (
            entry.source_id,
            entry.kind,
            rev.revision,
            entry.revision_count,
            rev.observed,
            effective,
            author,
            rev.sha256,
            rev.bytes,
        )
    )
    body = text[:-1] if text.endswith("\n") else text
    return [header, body]


def _cmd_source_list(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        entries = store.list_sources()
    except V0Error as exc:
        raise CLIError(str(exc))
    lines = []
    active = 0
    deleted = 0
    for entry in entries:
        if entry.deleted:
            deleted += 1
            status = "deleted"
        else:
            active += 1
            status = "active"
        lines.append(
            "%s kind=%s revisions=%d status=%s"
            % (entry.source_id, entry.kind, entry.revision_count, status)
        )
    lines.append("SOURCES active=%d deleted=%d" % (active, deleted))
    return lines


def _cmd_source_delete(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        revisions = store.delete(args.id, observed=args.observed)
    except V0Error as exc:
        raise CLIError(str(exc))
    return ["DELETED %s revisions=%d" % (args.id, revisions)]


def _cmd_source_check(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        report = store.check_integrity()
    except V0Error as exc:
        raise CLIError(str(exc))
    lines = [
        "CORRUPT %s revision=%d" % (source_id, rev_num)
        for source_id, rev_num in report.corrupt
    ]
    lines.extend("ORPHAN %s" % relpath for relpath in report.orphans)
    lines.extend(
        "RESIDUAL %s %s" % (source_id, detail)
        for source_id, detail in report.residuals
    )
    status = "ok" if report.ok else "corrupt"
    lines.append(
        "CHECK sources=%d revisions=%d deleted=%d status=%s"
        % (report.active_count, report.active_revisions, report.deleted_count, status)
    )
    return (lines, 0 if report.ok else 1)


def _cmd_evidence(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.evidence import retrieve_evidence
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        response = retrieve_evidence(
            store,
            args.query,
            limit=args.limit,
            budget=args.budget,
            as_of=args.as_of,
            source_id=args.source,
        )
    except V0Error as exc:
        raise CLIError(str(exc))
    return response.format_lines()


def _cmd_assess(args):
    from ivik.v0.assess import assess_records
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        response = assess_records(
            store,
            args.records,
            subject=args.subject,
            relation=args.relation,
            as_of=args.as_of,
        )
    except V0Error as exc:
        raise CLIError(str(exc))
    return response.format_lines()


def _cmd_backup(args):
    from ivik.v0.backup import backup_store
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        summary = backup_store(store, args.out)
    except V0Error as exc:
        raise CLIError(str(exc))
    return [
        "BACKUP sources=%d revisions=%d deleted=%d"
        % (summary.sources, summary.revisions, summary.deleted)
    ]


def _cmd_restore(args):
    from ivik.v0.backup import restore_store
    from ivik.v0.errors import V0Error
    from ivik.v0.store import SourceStore
    try:
        store = SourceStore()
        summary = restore_store(store, args.source)
    except V0Error as exc:
        raise CLIError(str(exc))
    return [
        "RESTORE sources=%d revisions=%d deleted=%d"
        % (summary.sources, summary.revisions, summary.deleted)
    ]


def _cmd_snapshot(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.ops import snapshot
    try:
        return [snapshot()]
    except (V0Error, OSError) as exc:
        raise CLIError(str(exc))


def _cmd_push_metrics(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.ops import push_metrics
    try:
        line, healthy = push_metrics()
    except V0Error as exc:
        raise CLIError(str(exc))
    return ([line], 0 if healthy else 1)


def _cmd_serve(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.service import serve
    try:
        serve()
    except V0Error as exc:
        raise CLIError(str(exc))
    return []


def _cmd_mcp(args):
    from ivik.v0.errors import V0Error
    from ivik.v0.mcp import run_mcp
    try:
        code = run_mcp()
    except V0Error as exc:
        raise CLIError(str(exc))
    return ([], code)


def _cmd_api(args):
    from ivik.v0.client import OutcomeUnknown, read_token, send_request
    from ivik.v0.errors import V0Error
    from ivik.v0.service import socket_path_from_env, token_path_from_env
    if not re.fullmatch(r"[A-Za-z]+", args.method):
        raise CLIError("invalid method: %s" % args.method)
    socket_path = socket_path_from_env()
    try:
        token = read_token(token_path_from_env())
        body = None
        if args.data is not None:
            body = args.data.encode("utf-8", "surrogateescape")
        elif args.data_file is not None:
            try:
                with open(args.data_file, "rb") as handle:
                    body = handle.read()
            except OSError:
                raise CLIError("cannot read file: %s" % args.data_file)
        status, text = send_request(socket_path, token, args.method, args.path, body)
    except V0Error as exc:
        raise CLIError(str(exc))
    except OutcomeUnknown:
        raise OutcomeUnknownError("outcome unknown: %s" % socket_path)
    return ([text], 0 if 200 <= status < 300 else 1)


def _parse_bench_int(raw, flag):
    if not re.fullmatch(r"-?[0-9]+", str(raw)):
        raise CLIError("invalid %s" % flag)
    return int(raw)


def _cmd_bench(args):
    from ivik.v0.bench import run_benchmark
    from ivik.v0.errors import V0Error
    sources = _parse_bench_int(args.sources, "--sources")
    clients = _parse_bench_int(args.clients, "--clients")
    requests = _parse_bench_int(args.requests, "--requests")
    try:
        run_benchmark(
            out_path=args.out,
            sources=sources,
            clients=clients,
            requests=requests,
        )
    except V0Error as exc:
        raise CLIError(str(exc))
    return [
        "BENCH sources=%d clients=%d requests=%d out=%s"
        % (sources, clients, requests, args.out)
    ]


def build_parser():
    parser = _Parser(prog="ivik.py", description="IVIK research laboratory")
    sub = parser.add_subparsers(dest="command", parser_class=_Parser)

    p = sub.add_parser("generate-world", help="generate a seeded world")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--out", required=True)
    p.set_defaults(func=_cmd_generate_world)

    p = sub.add_parser("render-corpus", help="render a world to Markdown")
    p.add_argument("--world")
    p.add_argument("--out")
    p.add_argument("--renderer")
    p.add_argument("--acquire", action="store_true")
    p.add_argument("--corpus")
    p.add_argument("--extractor")
    p.add_argument("--estimate", action="store_true")
    p.add_argument("--max-cost-usd", type=float)
    p.add_argument("--annotations")
    p.add_argument("--families")
    p.add_argument("--doc-length")
    for level in _LEVEL_OPTIONS:
        p.add_argument(_option(level))
    for name in ("--claims", "--replay", "--provider", "--mock-script", "--model"):
        p.add_argument(name)
    p.add_argument("--max-attempts", type=int)
    p.add_argument("--input-price-per-mtok", type=float)
    p.add_argument("--output-price-per-mtok", type=float)
    p.add_argument("--live", action="store_true")
    p.add_argument("--audit-sample", type=int)
    p.set_defaults(func=_cmd_render_corpus)

    p = sub.add_parser("generate-benchmark", help="generate questions and answers")
    p.add_argument("--world")
    p.add_argument("--out")
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--benchmark-version", type=int, default=1)
    p.add_argument("--paired", action="store_true",
                   help="build a paired representation study from --seed")
    for name in ("--seed", "--size", "--mutations"):
        p.add_argument(name, type=int)
    p.add_argument("--publication",
                   help="with --paired: 'matched' builds the corrected 005D "
                        "study (matched factorial + delayed realism)")
    p.add_argument("--families")
    p.add_argument("--doc-length")
    for level in _LEVEL_OPTIONS:
        p.add_argument(_option(level))
    p.add_argument("--annotations")
    p.add_argument("--corpus")
    p.add_argument("--question-style")
    p.add_argument("--max-hops")
    p.set_defaults(func=_cmd_generate_benchmark)

    p = sub.add_parser("validate-benchmark",
                       help="independently validate a benchmark")
    p.add_argument("--world")
    p.add_argument("--benchmark")
    p.add_argument("--corpus")
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument('--benchmark-version', type=int)
    p.add_argument("--annotations")
    p.add_argument("--knowledge",
                   help="score a knowledge store against gold annotations "
                        "(requires --annotations and --corpus)")
    p.add_argument("--chronicle", action="store_true",
                   help="audit the frozen Chronicle frontier protocol")
    p.add_argument("--protocol",
                   help="with --chronicle: the frozen protocol file")
    p.add_argument("--worlds", type=int,
                   help="with --chronicle: check the first N worlds (1..10)")
    p.set_defaults(func=_cmd_validate_benchmark)

    p = sub.add_parser("list-candidates", help="list candidates and roles")
    p.set_defaults(func=_cmd_list_candidates)

    p = sub.add_parser("list-retrievers",
                       help="list retrieval candidates and availability")
    p.add_argument("--all", action="store_true",
                   help="also list the explorer retrievers")
    p.add_argument("--components", action="store_true",
                   help="list pathfinder pools, rankers and selectors")
    p.set_defaults(func=_cmd_list_retrievers)

    p = sub.add_parser("list-models",
                       help="list embedding models and artifact status")
    p.set_defaults(func=_cmd_list_models)

    p = sub.add_parser("fetch-model",
                       help="copy or download model artifacts and record a "
                            "sha256 manifest")
    p.add_argument("--model", required=True)
    p.add_argument("--source", help="local directory holding the files "
                                    "(offline); omit to download from the "
                                    "pinned hub revision")
    p.set_defaults(func=_cmd_fetch_model)

    p = sub.add_parser("search-corpus",
                       help="run one retriever query over a corpus directory")
    p.add_argument("--corpus")
    p.add_argument("--retriever")
    p.add_argument("--query")
    p.add_argument("--as-of", type=int)
    p.add_argument("--depth", type=int)
    p.add_argument("--knowledge")
    p.add_argument("--entity")
    p.add_argument("--via")
    p.add_argument("--established-only", action="store_true")
    p.add_argument("--token-budget", type=int,
                   help="pathfinders: maximum words of selected evidence")
    p.add_argument("--max-expansions", type=int,
                   help="pathfinders: maximum candidate paths generated")
    p.add_argument("--trace", help="pathfinders: write the query record here")
    p.set_defaults(func=_cmd_search_corpus)

    p = sub.add_parser("run-experiment", help="run an experiment and record it")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--candidates", default="none,grep,sqlite-fts")
    p.add_argument("--include-oracle", action="store_true")
    p.add_argument("--benchmark-version", type=int, default=3)
    p.add_argument('--dataset-role', choices=['development', 'evaluation'], default='development')
    p.set_defaults(func=_cmd_run_experiment)

    p = sub.add_parser("run-lifecycle",
                       help="incremental update/delete study for one event")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--event", type=int, default=1)
    p.add_argument("--candidates", default="none,grep,sqlite-fts")
    p.add_argument('--measurement-version', type=int, choices=[1, 2], default=2)
    p.set_defaults(func=_cmd_run_lifecycle)

    p = sub.add_parser("diagnose-retrieval",
                       help="attribute grep/sqlite-fts failures to retrieval "
                            "vs extraction on one recorded run")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--benchmark-version", type=int, default=1)
    p.set_defaults(func=_cmd_diagnose_retrieval)

    p = sub.add_parser("run-multiseed",
                       help="repeat the experiment over at least 5 seeds")
    seeds = p.add_mutually_exclusive_group(required=True)
    seeds.add_argument('--seeds')
    seeds.add_argument('--fresh-worlds', type=int)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--candidates", default="none,grep,sqlite-fts")
    p.add_argument("--benchmark-version", type=int, default=3)
    p.add_argument('--dataset-role', choices=['development', 'evaluation'], default='development')
    p.add_argument('--bootstrap-replicates', type=int, default=5000)
    p.set_defaults(func=_cmd_run_multiseed)

    p = sub.add_parser("run-frontier",
                       help="end-to-end LLM evaluation on a V3 world")
    p.add_argument("--seed", type=int,
                   help="development world; with --config instead of --fresh-worlds")
    p.add_argument("--config",
                   help="a freeze-frontier file; only --seed, --fresh-worlds, "
                        "--mock-script and --live may accompany it")
    p.add_argument("--fresh-worlds", type=int,
                   help="with --config: 1..20 evaluation worlds from system entropy")
    for spec in (("--size", dict(type=int, default=5)),
                 ("--mutations", dict(type=int, default=4)),
                 ("--per-category", dict(type=int, default=5)),
                 ("--candidates", dict(default=None,
                                       help="default: llm-none,llm-corpus,"
                                            "llm-grep,llm-sqlite-fts (one-shot); "
                                            "llm-grep,llm-sqlite-fts (iterative)")),
                 ("--retrieval-mode", dict(choices=["one-shot", "iterative"],
                                           default="one-shot")),
                 ("--trials", dict(type=int, default=1)),
                 ("--provider", dict(default="mock",
                                     choices=["mock", "openai-chat",
                                              "anthropic-messages"])),
                 ("--model", dict()),
                 ("--temperature", dict(type=float)),
                 ("--max-output-tokens", dict(type=int, default=256)),
                 ("--timeout", dict(type=float, default=60.0)),
                 ("--max-context-chars", dict(type=int, default=200000)),
                 ("--max-tool-calls", dict(type=int, default=3)),
                 ("--max-calls", dict(type=int)),
                 ("--max-cost-usd", dict(type=float)),
                 ("--input-price-per-mtok", dict(type=float)),
                 ("--output-price-per-mtok", dict(type=float)),
                 ("--retrieval-depth", dict(type=int)),
                 ("--search-description", dict(choices=["literal", "accurate"])),
                 ("--response-format", dict(choices=["free", "json-schema"]))):
        kwargs = dict(spec[1])
        kwargs["default"] = _UNSET  # unset-ness is detectable for --config
        p.add_argument(*spec[:1], **kwargs)
    p.add_argument("--mock-script")
    p.add_argument("--live", action="store_true",
                   help="allow a live provider to be called")
    p.add_argument("--chronicle", action="store_true")
    p.add_argument("--protocol")
    p.add_argument("--stage", choices=["preflight", "main"])
    p.add_argument("--worlds", type=int)
    p.add_argument("--arms")
    p.add_argument("--estimate", action="store_true", default=None)
    p.add_argument("--resume")
    p.set_defaults(func=_cmd_run_frontier)

    p = sub.add_parser("freeze-frontier",
                       help="freeze run-frontier settings into a config file")
    p.add_argument("--out", required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--candidates", default=None)
    p.add_argument("--retrieval-mode", choices=["one-shot", "iterative"],
                   default="one-shot")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--provider", default="mock",
                   choices=["mock", "openai-chat", "anthropic-messages"])
    p.add_argument("--model")
    p.add_argument("--temperature", type=float)
    p.add_argument("--max-output-tokens", type=int, default=256)
    p.add_argument("--timeout", type=float, default=60.0)
    p.add_argument("--max-context-chars", type=int, default=200000)
    p.add_argument("--max-tool-calls", type=int, default=3)
    p.add_argument("--max-calls", type=int)
    p.add_argument("--max-cost-usd", type=float)
    p.add_argument("--input-price-per-mtok", type=float)
    p.add_argument("--output-price-per-mtok", type=float)
    p.add_argument("--retrieval-depth", type=int, default=8)
    p.add_argument("--search-description", choices=["literal", "accurate"],
                   default="literal")
    p.add_argument("--response-format", choices=["free", "json-schema"],
                   default="free",
                   help="json-schema: provider-side constrained decoding to the "
                        "answer contract (Experiment 005C)")
    p.set_defaults(func=_cmd_freeze_frontier)

    p = sub.add_parser("run-retrieval",
                       help="retrieval-only tournament over V3 worlds")
    p.add_argument("--workloads", action="store_true",
                   help="the 006.2 workload suite (--seeds, or --config with "
                        "--fresh-worlds)")
    p.add_argument("--application", action="store_true",
                   help="the 006.3 application suite (--seeds, or --config "
                        "with --fresh-worlds)")
    p.add_argument("--compiled", action="store_true",
                   help="the 006.4 compiled-knowledge suite (--seeds, or "
                        "--config with --fresh-worlds)")
    p.add_argument("--backend",
                   help="with --compiled: offline (default) or weaver")
    p.add_argument("--reader",
                   help="with --workloads or --application: deterministic "
                        "(default) or local")
    p.add_argument("--neural-memory", action="store_true",
                   help="run the 006 neural-memory comparison")
    p.add_argument("--profile", help="with --neural-memory: cpu (default) or weaver")
    p.add_argument("--study",
                   help="a generate-benchmark --paired directory; only "
                        "--candidates and --depths may accompany it")
    p.add_argument("--seeds",
                   help="comma separated distinct development seeds")
    p.add_argument("--config",
                   help="a freeze-retrieval file; requires --fresh-worlds")
    p.add_argument("--fresh-worlds", type=int,
                   help="with --config: 1..100 evaluation worlds from system entropy")
    for spec in (("--size", dict(type=int, default=5)),
                 ("--mutations", dict(type=int, default=4)),
                 ("--per-category", dict(type=int, default=5)),
                 ("--candidates", dict(default="sqlite-fts,sqlite-bm25,"
                                                "dense-hash,hybrid-hash")),
                 ("--depths", dict(default="1,3,5,8,16")),
                 ("--token-budgets", dict(default="32,64,128,256")),
                 ("--bootstrap-replicates", dict(type=int, default=5000))):
        kwargs = dict(spec[1])
        kwargs["default"] = _UNSET  # unset-ness is detectable for --config
        p.add_argument(*spec[:1], **kwargs)
    p.add_argument("--comprehension", action="store_true",
                   help="the 005G comprehension study (raw, normalized and "
                        "connected representations)")
    p.add_argument("--families", help="with --comprehension: dev or heldout")
    p.add_argument("--arms", help="with --comprehension: comma separated arms")
    p.add_argument("--token-budget", type=int,
                   help="with --comprehension: package budget (16..4096)")
    p.add_argument("--resume", help="with --comprehension: finish run cg-NNNN")
    p.add_argument("--freeze", help="with --comprehension: write a frozen config")
    p.add_argument("--stop-after", type=int,
                   help="with --comprehension: stop after N worlds")
    p.set_defaults(func=_cmd_run_retrieval)

    p = sub.add_parser("run-acquisition",
                       help="the 005G.2 LLM-assisted acquisition study")
    p.add_argument("--seeds", help="comma separated development seeds")
    p.add_argument("--config", help="a frozen file; requires --fresh-worlds")
    p.add_argument("--fresh-worlds", type=int,
                   help="with --config: 1..50 held-out worlds from system entropy")
    p.add_argument("--resume", help="finish run ga-NNNN")
    p.add_argument("--replay",
                   help="re-run ga-NNNN from the reply cache only (no live calls)")
    p.add_argument("--worlds-of",
                   help="with --config: reuse the held-out worlds of frozen run ga-NNNN")
    p.add_argument("--estimate-paid",
                   help="offline paid extraction/reading estimate from ga-NNNN")
    p.add_argument("--freeze", help="write a frozen configuration")
    p.add_argument("--families", help="with --freeze: dev or heldout")
    p.add_argument("--arms", help="comma separated arms")
    p.add_argument("--token-budget", type=int,
                   help="package budget in pinned Qwen3 tokens (16..4096)")
    p.add_argument("--reader", help="none, local or frontier (default local)")
    p.add_argument("--bootstrap-replicates", type=int)
    p.add_argument("--stop-after", type=int, help="stop after N worlds")
    p.add_argument("--live", action="store_true",
                   help="allow paid frontier calls (needs IVIK_LLM_API_KEY)")
    p.add_argument("--max-cost-usd", type=float,
                   help="stage cap for paid calls")
    p.set_defaults(func=_cmd_run_acquisition)

    p = sub.add_parser("freeze-retrieval",
                       help="freeze run-retrieval settings into a config file")
    # Required only for the legacy --out invocation; --neural-memory writes
    # its config under $IVIK_HOME instead (the command checks this itself so
    # the legacy argparse diagnostic is preserved).
    p.add_argument("--out")
    p.add_argument("--workloads", action="store_true",
                   help="freeze the 006.2 workload protocol under "
                        "$IVIK_HOME/beyond-facts/configs (takes no --out)")
    p.add_argument("--application", action="store_true",
                   help="freeze the 006.3 application protocol under "
                        "$IVIK_HOME/applied/configs (takes no --out)")
    p.add_argument("--compiled", action="store_true",
                   help="freeze the 006.4 compiled protocol under "
                        "$IVIK_HOME/compiled/configs (takes no --out)")
    p.add_argument("--backend",
                   help="with --compiled: offline (default) or weaver")
    p.add_argument("--reader",
                   help="with --workloads or --application: deterministic "
                        "(default) or local")
    p.add_argument("--neural-memory", action="store_true",
                   help="freeze the 006 neural-memory protocol config under "
                        "$IVIK_HOME/neural-memory/configs")
    p.add_argument("--profile", default=None,
                   help="with --neural-memory: cpu (default) or weaver")
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--candidates",
                   default="sqlite-fts,sqlite-bm25,dense-hash,hybrid-hash")
    p.add_argument("--depths", default="1,3,5,8,16")
    p.add_argument("--token-budgets", default="32,64,128,256")
    p.add_argument("--bootstrap-replicates", type=int, default=5000)
    p.set_defaults(func=_cmd_freeze_retrieval)

    p = sub.add_parser("replay-frontier",
                       help="offline re-scoring of a recorded frontier run")
    p.add_argument("--run")
    p.add_argument("--chronicle", action="store_true",
                   help="offline replay verification of a Chronicle run")
    p.add_argument("chronicle_run", nargs="?", metavar="RUN",
                   help="Chronicle run id (with --chronicle)")
    p.set_defaults(func=_cmd_replay_frontier)

    p = sub.add_parser("list-runs", help="list saved experiment runs")
    p.add_argument("--chronicle", action="store_true")
    p.set_defaults(func=_cmd_list_runs)

    p = sub.add_parser("export-results", help="export run results")
    p.add_argument("--format", choices=["json", "csv"], default="json")
    p.add_argument("--run")
    p.add_argument("--out")
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--chronicle", metavar="RUN")
    modes.add_argument("--chronicle-scaling", action="store_true")
    p.set_defaults(func=_cmd_export_results)

    p = sub.add_parser("source", help="manage versioned V0 sources")
    src_sub = p.add_subparsers(dest="source_action", parser_class=_Parser,
                               required=True)

    sp = src_sub.add_parser("put", help="store a source revision")
    sp.add_argument("id")
    sp.add_argument("--file", required=True)
    sp.add_argument("--kind", choices=["document", "conversation"])
    sp.add_argument("--author")
    sp.add_argument("--observed")
    sp.add_argument("--effective")
    sp.set_defaults(func=_cmd_source_put)

    sp = src_sub.add_parser("show", help="show a source revision")
    sp.add_argument("id")
    sel = sp.add_mutually_exclusive_group()
    sel.add_argument("--revision", type=int)
    sel.add_argument("--as-of")
    sp.set_defaults(func=_cmd_source_show)

    sp = src_sub.add_parser("list", help="list sources")
    sp.set_defaults(func=_cmd_source_list)

    sp = src_sub.add_parser("delete", help="erase a source")
    sp.add_argument("id")
    sp.add_argument("--observed")
    sp.set_defaults(func=_cmd_source_delete)

    sp = src_sub.add_parser("check", help="verify source integrity")
    sp.set_defaults(func=_cmd_source_check)

    p = sub.add_parser("evidence", help="retrieve evidence spans from V0 sources")
    p.add_argument("query")
    p.add_argument("--limit", type=int, default=5)
    p.add_argument("--budget", type=int, default=2000)
    p.add_argument("--as-of")
    p.add_argument("--source")
    p.set_defaults(func=_cmd_evidence)

    p = sub.add_parser("assess", help="assess a scoped subject/relation from structured records")
    p.add_argument("--records", required=True)
    p.add_argument("--subject", required=True)
    p.add_argument("--relation", required=True)
    p.add_argument("--as-of")
    p.set_defaults(func=_cmd_assess)

    p = sub.add_parser("serve", help="serve the V0 store as a local JSON API")
    p.set_defaults(func=_cmd_serve)

    p = sub.add_parser("mcp", help="serve the V0 API as an MCP server over stdio")
    p.set_defaults(func=_cmd_mcp)

    p = sub.add_parser("api", help="send one request to the local JSON API")
    p.add_argument("method", metavar="METHOD")
    p.add_argument("path", metavar="PATH")
    payload = p.add_mutually_exclusive_group()
    payload.add_argument("--data", metavar="JSON")
    payload.add_argument("--data-file", metavar="FILE")
    p.set_defaults(func=_cmd_api)

    p = sub.add_parser("backup", help="back up a healthy V0 store")
    p.add_argument("--out", required=True)
    p.set_defaults(func=_cmd_backup)

    p = sub.add_parser("restore", help="restore a V0 store from a backup")
    p.add_argument("--from", dest="source", required=True)
    p.set_defaults(func=_cmd_restore)

    p = sub.add_parser("snapshot", help="back up the V0 store into the backup folder and drop expired snapshots")
    p.set_defaults(func=_cmd_snapshot)

    p = sub.add_parser("push-metrics", help="send V0's metrics to the collector on this machine")
    p.set_defaults(func=_cmd_push_metrics)

    p = sub.add_parser("bench", help="run an isolated synthetic benchmark of the V0 service")
    p.add_argument("--out", required=True)
    p.add_argument("--sources", default="100")
    p.add_argument("--clients", default="4")
    p.add_argument("--requests", default="200")
    p.set_defaults(func=_cmd_bench)

    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if not getattr(args, "func", None):
            raise CLIError("a command is required")
        if getattr(args, "neural_memory", False):
            args.neural_flags = _argv_flags(argv)
        if getattr(args, "workloads", False):
            args.workload_flags = _argv_flags(argv)
        if getattr(args, "application", False):
            args.app_flags = _argv_flags(argv)
        if getattr(args, "compiled", False):
            args.compiled_flags = _argv_flags(argv)
        result = args.func(args)
        if isinstance(result, tuple):
            lines, code = result
        else:
            lines, code = result, 0
    except CLIError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 3 if isinstance(exc, OutcomeUnknownError) else 2
    for line in lines:
        sys.stdout.write(line + "\n")
    return code
