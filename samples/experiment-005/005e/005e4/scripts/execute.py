"""Execute Experiment 005E.4: N worlds x 2 frozen configurations, no retries.

For each world in seeds.json, in its recorded order, runs
``ivik.py run-frontier --config <config> --seed <seed> --live`` with the
embeddings venv interpreter (PY), IVIK_HOME=HOME, IVIK_MODEL_DIR from the
environment and IVIK_EMBED_DEVICE=cpu. Appends execution.log and
execution.jsonl. A run is refused if realized spend plus its cost cap would
exceed the $10 ceiling (the 005E.4 preflight spend, budget.json, included). Model manifests are hashed before
and after. The credential reaches only run-frontier's broker and is never
written; the logs are checked for it before finishing.

Usage: PY=VENV/bin/python execute.py EXPERIMENT_DIR IVIK_HOME
"""

import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[5]
CEILING_USD = 10.0
MODELS = ('minilm',)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def manifests():
    base = Path(os.environ['IVIK_MODEL_DIR'])
    return {key: hashlib.sha256((base / key / 'manifest.json').read_bytes()).hexdigest()
            for key in MODELS}


def main(experiment, home):
    experiment, home = Path(experiment).resolve(), Path(home).resolve()
    python = os.environ['PY']
    plan = json.loads((experiment / 'seeds.json').read_text())
    budget = json.loads((experiment / 'budget.json').read_text())
    spent = budget.get('spent_before_execution_usd', budget.get('spent_preflight_usd'))
    log_path, jsonl_path = experiment / 'execution.log', experiment / 'execution.jsonl'
    if jsonl_path.exists():
        sys.exit('refusing to re-execute: %s exists' % jsonl_path)
    caps = {name: json.loads((experiment / ('config-%s.json' % name)).read_text())
            ['settings']['max_cost_usd'] for name in ('one-shot', 'iterative')}
    env = dict(os.environ, IVIK_HOME=str(home), IVIK_EMBED_DEVICE='cpu')
    before = manifests()
    with open(log_path, 'a', encoding='utf-8') as log, \
            open(jsonl_path, 'a', encoding='utf-8') as jsonl:
        def say(text):
            log.write(text + '\n')
            log.flush()
            print(text, flush=True)
        say('%s START experiment-005e4 spent_before_usd=%.6f model_manifests=%s'
            % (now(), spent, json.dumps(before, sort_keys=True)))
        for world in plan['worlds']:
            for name in world['order']:
                entry = {'world': world['world'], 'config': name, 'seed': world['seed']}
                if spent + caps[name] > CEILING_USD:
                    say('%s SKIP world=%d config=%s reason=ceiling spent=%.6f cap=%.2f'
                        % (now(), world['world'], name, spent, caps[name]))
                    jsonl.write(json.dumps(dict(entry, skipped='ceiling')) + '\n')
                    continue
                argv = [python, 'ivik.py', 'run-frontier',
                        '--config', str(experiment / ('config-%s.json' % name)),
                        '--seed', str(world['seed']), '--live']
                say('%s RUN world=%d config=%s seed=%d'
                    % (now(), world['world'], name, world['seed']))
                started_at, started = now(), time.monotonic()
                done = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, env=env)
                elapsed = time.monotonic() - started
                for line in done.stdout.splitlines():
                    say('  | ' + line)
                for line in done.stderr.splitlines():
                    say('  ! ' + line)
                run_id = next((line.split()[1] for line in done.stdout.splitlines()
                               if line.startswith('FRONTIER ')), None)
                cost = None
                if run_id:
                    result = json.loads((home / 'frontier' / run_id / 'result.json').read_text())
                    cost = sum(c['cost_usd'] or 0.0 for c in result['candidates'])
                    spent += cost
                jsonl.write(json.dumps(dict(entry, run_id=run_id, exit_code=done.returncode,
                                            started_utc=started_at, wall_seconds=elapsed,
                                            cost_usd=cost, cumulative_usd=spent)) + '\n')
                jsonl.flush()
                say('%s DONE world=%d config=%s run=%s exit=%d wall=%.1fs cost=%s cumulative=%.6f'
                    % (now(), world['world'], name, run_id, done.returncode, elapsed,
                       'n/a' if cost is None else '%.6f' % cost, spent))
        after = manifests()
        say('%s END spent_usd=%.6f model_manifests_unchanged=%s'
            % (now(), spent, after == before))
    key = os.environ.get('IVIK_LLM_API_KEY')
    for path in (log_path, jsonl_path):
        if key and key in path.read_text():
            sys.exit('CREDENTIAL FOUND IN %s' % path)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
