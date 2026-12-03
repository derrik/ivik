"""Version 3: known-entity, familiar-relation unanswerables. No padding."""

import random
from collections import Counter


def build_v3(world, per_category):
    from .generator import CATEGORIES, build_benchmark
    questions, answers, _ = build_benchmark(world, per_category, 2)
    pairs = [(q, a) for q, a in zip(questions, answers)
             if q['category'] != 'unanswerable']
    # Settlement leadership and system governance are not asserted by this
    # world's schema. These are plausible unknown facts, not unknown entities
    # or questions containing a telltale registration-code vocabulary token.
    pool = [('Who leads the settlement %s?' % s['name'], 'missing_local_leader')
            for s in world['settlements']]
    pool += [('Which faction controls the %s system?' % s['name'], 'missing_system_control')
             for s in world['systems']]
    pool += [('In which settlement does the leader of the %s system live?' % s['name'],
              'missing_compositional_hop') for s in world['systems']]
    rng = random.Random('%s|unanswerable-v3' % world['seed'])
    rng.shuffle(pool)
    for text, kind in pool[:per_category]:
        year = rng.choice(world['events'])['year']
        pairs.append(({'category': 'unanswerable', 'question': 'As of year %d: %s' % (year, text),
                       'as_of': year},
                      {'category': 'unanswerable', 'expected': 'unknown',
                       'true_answer': None, 'available': False, 'unanswerable_kind': kind}))
    questions, answers = [], []
    for n, (q, a) in enumerate(pairs, 1):
        questions.append(dict(q, id='q%03d' % n))
        answers.append(dict(a, id='q%03d' % n))
    counts = Counter(q['category'] for q in questions)
    return questions, answers, {
        'benchmark_version': 3, 'measurement_version': 2,
        'requested_per_category': per_category, 'requested_total': 6 * per_category,
        'actual_total': len(questions), 'unique_total': len(questions),
        'unique_per_category': {c: counts[c] for c in CATEGORIES},
        'answer_contract': 'atomic-v1', 'availability_validation': 'fact-path-v1',
    }
