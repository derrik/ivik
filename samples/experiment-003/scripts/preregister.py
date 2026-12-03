"""Draw Experiment 003's five world seeds and fix the paired run schedule.

Seeds come from system entropy (the same range run-frontier's --fresh-worlds
uses) and are drawn once, before any live evaluation. Each world is built and
independently validated here, offline, so its world/corpus/benchmark hashes
are on record before any model sees it. Execution order alternates between
arms across worlds. Usage: preregister.py OUT.json
"""

import datetime
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from ivik.runner.frontier import build_world  # noqa: E402

WORLDS, SIZE, MUTATIONS, PER_CATEGORY = 5, 5, 4, 5


def main(out):
    entropy = random.SystemRandom()
    seeds = []
    while len(seeds) < WORLDS:
        seed = entropy.randrange(1, 2 ** 61)
        if seed not in seeds:
            seeds.append(seed)
    worlds = []
    for number, seed in enumerate(seeds, 1):
        world = build_world(seed, SIZE, MUTATIONS, PER_CATEGORY)  # raises if invalid
        order = ['A', 'B'] if number % 2 else ['B', 'A']
        worlds.append({'world': number, 'seed': seed, 'hashes': world['hashes'],
                       'questions': len(world['questions']), 'order': order})
    plan = {'experiment': 'IVIK Experiment 003 - Active Recall',
            'drawn_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'seed_source': 'random.SystemRandom().randrange(1, 2**61), distinct',
            'world_settings': {'size': SIZE, 'mutations': MUTATIONS,
                               'per_category': PER_CATEGORY, 'benchmark_version': 3},
            'worlds': worlds}
    Path(out).write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    for w in worlds:
        print('WORLD %d seed=%d questions=%d order=%s' % (w['world'], w['seed'],
                                                          w['questions'], ''.join(w['order'])))


if __name__ == '__main__':
    out = Path(sys.argv[1])
    if out.exists():
        sys.exit('refusing to redraw: %s exists' % out)
    main(out)
