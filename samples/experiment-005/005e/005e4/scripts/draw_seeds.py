"""Draw Experiment 005E.4's worlds after the preregistration commit.

Seeds come from random.SystemRandom().randrange(1, 2**61), distinct; each
world is built and validated offline (build_world) and its hashes recorded.
The order of the two configurations within each world is shuffled with
random.Random(order_seed). Refuses to overwrite an existing seeds.json.

Usage: draw_seeds.py EXPERIMENT_DIR N
"""
import datetime
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))
from ivik.runner.frontier import build_world  # noqa: E402

CONFIGS = ['one-shot', 'iterative']


def main(experiment, n):
    out = Path(experiment) / 'seeds.json'
    if out.exists():
        sys.exit('refusing to overwrite %s' % out)
    system = random.SystemRandom()
    seeds = []
    while len(seeds) < n:
        seed = system.randrange(1, 2 ** 61)
        if seed not in seeds:
            seeds.append(seed)
    order_seed = system.randrange(1, 2 ** 61)
    rng = random.Random(order_seed)
    worlds = []
    for i, seed in enumerate(seeds, 1):
        world = build_world(seed, 5, 4, 5)
        order = list(CONFIGS)
        rng.shuffle(order)
        worlds.append({'world': i, 'seed': seed, 'hashes': world['hashes'],
                       'questions': len(world['questions']), 'order': order})
    plan = {'experiment': 'IVIK Experiment 005E.4 - frontier pathfinder tournament',
            'drawn_at_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
            'seed_source': 'random.SystemRandom().randrange(1, 2**61), distinct',
            'order_seed': order_seed,
            'order_method': 'random.Random(order_seed).shuffle per world, worlds in order',
            'world_settings': {'size': 5, 'mutations': 4, 'per_category': 5,
                               'benchmark_version': 3},
            'worlds': worlds}
    out.write_text(json.dumps(plan, indent=2) + '\n')
    for w in worlds:
        print('WORLD %d seed=%d questions=%d order=%s' % (w['world'], w['seed'], w['questions'],
                                                         ','.join(w['order'])))


if __name__ == '__main__':
    main(sys.argv[1], int(sys.argv[2]))
