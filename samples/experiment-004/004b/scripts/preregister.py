"""Draw Experiment 004B's five fresh world seeds and its run order.

Run after the three configurations are frozen. Seeds come from system
entropy; each world is built and independently validated offline so its
hashes are on record before any model sees it. The order of the three
configurations within each world is shuffled with random.Random(order_seed),
where order_seed is itself drawn from entropy and recorded.
Usage: preregister.py OUT.json
"""

import datetime
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from ivik.runner.frontier import build_world  # noqa: E402

CONFIGS = ('one-shot', 'iter-literal', 'iter-accurate')
WORLDS, SIZE, MUTATIONS, PER_CATEGORY = 5, 5, 4, 5


def main(out):
    entropy = random.SystemRandom()
    seeds = []
    while len(seeds) < WORLDS:
        seed = entropy.randrange(1, 2 ** 61)
        if seed not in seeds:
            seeds.append(seed)
    order_seed = entropy.randrange(1, 2 ** 61)
    shuffler = random.Random(order_seed)
    worlds = []
    for number, seed in enumerate(seeds, 1):
        world = build_world(seed, SIZE, MUTATIONS, PER_CATEGORY)  # raises if invalid
        order = list(CONFIGS)
        shuffler.shuffle(order)
        worlds.append({'world': number, 'seed': seed, 'hashes': world['hashes'],
                       'questions': len(world['questions']), 'order': order})
    plan = {'experiment': 'IVIK Experiment 004B - frontier tournament',
            'drawn_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'seed_source': 'random.SystemRandom().randrange(1, 2**61), distinct',
            'order_seed': order_seed,
            'order_method': 'random.Random(order_seed).shuffle per world, worlds in order',
            'world_settings': {'size': SIZE, 'mutations': MUTATIONS,
                               'per_category': PER_CATEGORY, 'benchmark_version': 3},
            'worlds': worlds}
    Path(out).write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
    for w in worlds:
        print('WORLD %d seed=%d questions=%d order=%s'
              % (w['world'], w['seed'], w['questions'], ','.join(w['order'])))


if __name__ == '__main__':
    out = Path(sys.argv[1])
    if out.exists():
        sys.exit('refusing to redraw: %s exists' % out)
    main(out)
