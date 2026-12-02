"""Command-line dispatcher for IVIK."""

import argparse
import hashlib
import json
import os
import sys


class CLIError(Exception):
    """User-facing error: printed as 'error: <msg>' with exit code 2."""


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


def _cmd_render_corpus(args):
    from ivik.render import RenderError, get_renderer, write_corpus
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


def _cmd_generate_benchmark(args):
    from ivik.benchmark import BenchmarkError, dump_json, generate_benchmark
    world = load_world(args.world)
    try:
        questions, answers = generate_benchmark(world, args.per_category)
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
    except OSError as exc:
        raise CLIError("cannot write benchmark: %s" % exc)
    return ["BENCHMARK %d %s" % (len(questions), hashlib.sha256(data).hexdigest())]


def _cmd_list_candidates(args):
    from ivik.candidates import LISTING
    return ["%s %s" % pair for pair in LISTING]


def _cmd_run_experiment(args):
    from ivik.runner import RunnerError, parse_candidates, run_experiment
    from ivik.benchmark import BenchmarkError
    from ivik.world import WorldError
    try:
        names = parse_candidates(args.candidates, args.include_oracle)
        run_id, results, path = run_experiment(
            args.seed, args.size, args.mutations, args.per_category, names,
            args.include_oracle)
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
    lines.append("RESULT %s" % path)
    return lines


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
    p.add_argument("--world", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--renderer", default="template")
    p.set_defaults(func=_cmd_render_corpus)

    p = sub.add_parser("generate-benchmark", help="generate questions and answers")
    p.add_argument("--world", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--per-category", type=int, default=5)
    p.set_defaults(func=_cmd_generate_benchmark)

    p = sub.add_parser("list-candidates", help="list candidates and roles")
    p.set_defaults(func=_cmd_list_candidates)

    p = sub.add_parser("run-experiment", help="run an experiment and record it")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--mutations", type=int, default=4)
    p.add_argument("--per-category", type=int, default=5)
    p.add_argument("--candidates", default="none,grep,sqlite-fts")
    p.add_argument("--include-oracle", action="store_true")
    p.set_defaults(func=_cmd_run_experiment)
    return parser


def main(argv=None):
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
        if not getattr(args, "func", None):
            raise CLIError("a command is required")
        lines = args.func(args)
    except CLIError as exc:
        sys.stderr.write("error: %s\n" % exc)
        return 2
    for line in lines:
        sys.stdout.write(line + "\n")
    return 0
