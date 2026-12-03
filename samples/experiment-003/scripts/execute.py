"""Execute Experiment 003: the ten preregistered paired runs, no retries.

For each world in seeds.json, in its preregistered order, runs
``ivik.py run-frontier --config <arm config> --seed <seed> --live`` with
IVIK_HOME set to the experiment's home. Appends a human log (execution.log)
and one JSON line per run (execution.jsonl). The credential is inherited from
the environment by run-frontier, which hands it only to the broker; it is
never written here, and the logs are checked for it before finishing.

Usage: execute.py EXPERIMENT_DIR IVIK_HOME
"""

import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[3]
CONFIGS = {'A': 'config-arm-a-passive.json', 'B': 'config-arm-b-active.json'}
CEILING_USD = 10.0


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def main(experiment, home):
    experiment, home = Path(experiment).resolve(), Path(home).resolve()
    plan = json.loads((experiment / 'seeds.json').read_text())
    preflight = json.loads((experiment / 'preflight.json').read_text())
    spent = preflight['cost_usd'] or 0.0
    log_path, jsonl_path = experiment / 'execution.log', experiment / 'execution.jsonl'
    if jsonl_path.exists():
        sys.exit('refusing to re-execute: %s exists' % jsonl_path)
    caps = {arm: json.loads((experiment / name).read_text())['settings']['max_cost_usd']
            for arm, name in CONFIGS.items()}
    with open(log_path, 'a', encoding='utf-8') as log, \
            open(jsonl_path, 'a', encoding='utf-8') as jsonl:
        def say(text):
            log.write(text + '\n')
            log.flush()
            print(text, flush=True)
        say('%s START experiment-003 ivik_home=%s preflight_usd=%.6f' % (now(), home, spent))
        for world in plan['worlds']:
            for arm in world['order']:
                if spent + caps[arm] > CEILING_USD:
                    say('%s SKIP world=%d arm=%s reason=ceiling spent=%.6f cap=%.2f'
                        % (now(), world['world'], arm, spent, caps[arm]))
                    jsonl.write(json.dumps({'world': world['world'], 'arm': arm,
                                            'seed': world['seed'], 'skipped': 'ceiling'}) + '\n')
                    continue
                argv = [sys.executable, 'ivik.py', 'run-frontier',
                        '--config', str(experiment / CONFIGS[arm]),
                        '--seed', str(world['seed']), '--live']
                say('%s RUN world=%d arm=%s seed=%d cmd=%s'
                    % (now(), world['world'], arm, world['seed'],
                       ' '.join(argv[1:]).replace(str(experiment), '$EXP')))
                started_at, started = now(), time.monotonic()
                done = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True,
                                      env=dict(os.environ, IVIK_HOME=str(home)))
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
                entry = {'world': world['world'], 'arm': arm, 'seed': world['seed'],
                         'run_id': run_id, 'exit_code': done.returncode,
                         'started_utc': started_at, 'wall_seconds': elapsed,
                         'cost_usd': cost, 'cumulative_usd': spent}
                jsonl.write(json.dumps(entry) + '\n')
                jsonl.flush()
                say('%s DONE world=%d arm=%s run=%s exit=%d wall=%.1fs cost=%s cumulative=%.6f'
                    % (now(), world['world'], arm, run_id, done.returncode, elapsed,
                       'n/a' if cost is None else '%.6f' % cost, spent))
        say('%s END spent_usd=%.6f' % (now(), spent))
    key = os.environ.get('IVIK_LLM_API_KEY')
    for path in (log_path, jsonl_path):
        if key and key in path.read_text():
            sys.exit('CREDENTIAL FOUND IN %s' % path)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
