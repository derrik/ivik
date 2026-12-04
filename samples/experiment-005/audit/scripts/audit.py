"""Experiment 005 pre-freeze audit measurements (diagnostic, not results).

1. Reactivation frequency: relations returning to an earlier value
   (A -> B -> A) in generated worlds 1..1000 (size 5, mutations 4).
2. Extraction audit: graph current edges at every event year vs simulator
   state, worlds 1..60, per predicate, with planet control separated (the
   template corpus never re-renders planet control after an event).
3. Budget consumption: complete-path recall at K = 8, 16 and unlimited
   depth for every hop explorer, development seeds 1..5.
The simulator state is read here only to score the explorers; no candidate
sees it. Usage: audit.py OUT.json
"""
import collections
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from ivik.candidates import CANDIDATES  # noqa: E402
from ivik.retrieval.registry import EXPLORERS  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402
from ivik.world import generate_world, index, state_at  # noqa: E402

PREDICATES = ('lives_in', 'member_of', 'controlled_by', 'located_on', 'in_system', 'led_by')


def corpus_dir(world):
    corpus = tempfile.mkdtemp()
    for name, text in world['documents'].items():
        Path(corpus, name).write_text(text)
    return corpus


def reactivations(first, end):
    count, worlds = 0, []
    for seed in range(first, end):
        world = generate_world(seed, 5, 4)
        start = state_at(world, 0)
        history = collections.defaultdict(list)
        for c in start['characters']:
            history[('residence', c['id'])].append(c['residence'])
        for s in start['settlements']:
            history[('control', s['id'])].append(s['controlled_by'])
        for f in start['factions']:
            history[('leader', f['id'])].append(f['leader'])
        for e in world['events']:
            key, new = {'relocation': (('residence', e.get('character')), e.get('to_settlement')),
                        'control_change': (('control', e.get('settlement')), e.get('to_faction')),
                        'leader_change': (('leader', e.get('faction')), e.get('new_leader'))}[e['type']]
            if new in history[key]:
                count += 1
                worlds.append(seed)
            history[key].append(new)
    return {'worlds': end - first, 'events': count, 'affected_worlds': sorted(set(worlds))}


def truth_edges(world, year):
    st = state_at(world, year)
    ids = index(st)
    name = lambda i: ids[i]['name']  # noqa: E731
    edges = set()
    for c in st['characters']:
        edges.add((c['name'], 'lives_in', name(c['residence'])))
        edges.add((c['name'], 'member_of', name(c['faction'])))
    for s in st['settlements']:
        edges.add((s['name'], 'controlled_by', name(s['controlled_by'])))
        edges.add((s['name'], 'located_on', name(s['planet'])))
    for p in st['planets']:
        edges.add((p['name'], 'in_system', name(p['system'])))
        edges.add((p['name'], 'planet_controlled_by', name(p['controlled_by'])))
    for f in st['factions']:
        edges.add((f['name'], 'led_by', name(f['leader'])))
    return edges


def extraction(first, end):
    totals = collections.Counter()
    for seed in range(first, end):
        raw = generate_world(seed, 5, 4)
        world = build_world(seed, 5, 4, 5)
        graph_candidate = CANDIDATES['graph-h1']()
        graph_candidate.ingest(corpus_dir(world), {})
        planets = {p['name'] for p in raw['planets']}
        for year in sorted({0} | {e['year'] for e in raw['events']}):
            _lexicon, graph = graph_candidate._build(year)
            current = set()
            for s, p, o in graph.current:
                current.add((s, 'planet_controlled_by' if p == 'controlled_by' and s in planets else p, o))
            truth = truth_edges(raw, year)
            for pred in PREDICATES + ('planet_controlled_by',):
                t = {e for e in truth if e[1] == pred}
                c = {e for e in current if e[1] == pred}
                totals[pred, 'correct'] += len(t & c)
                totals[pred, 'missing'] += len(t - c)
                totals[pred, 'incorrect'] += len(c - t)
    return {pred: {k: totals[pred, k] for k in ('correct', 'missing', 'incorrect')}
            for pred in PREDICATES + ('planet_controlled_by',)}


def budget(seeds):
    acc = collections.defaultdict(lambda: collections.defaultdict(list))
    hop_explorers = [spec.name for spec in EXPLORERS if spec.name != 'gated-hash']
    for seed in seeds:
        world = build_world(seed, 5, 4, 5)
        corpus = corpus_dir(world)
        for name in hop_explorers:
            candidate = CANDIDATES[name]()
            candidate.ingest(corpus, {})
            for q in world['questions']:
                if not world['truth'][q['id']]['available']:
                    continue
                hits = candidate.search(q['question'], q['as_of'], 100000)
                refs = [{'document': h[1], 'line': h[2]} for h in hits]
                path = world['proofs'][q['id']]['path']
                recall = lambda k: world['facts'].retrieval_metrics(  # noqa: E731
                    path, q['as_of'], refs[:k], True)['complete_path_recall']
                row = (recall(8), recall(16), recall(len(refs)), len(refs))
                acc[name]['all'].append(row)
                acc[name][q['category']].append(row)
    out = {}
    for name in hop_explorers:
        out[name] = {}
        for key, rows in sorted(acc[name].items()):
            lines = sorted(r[3] for r in rows)
            out[name][key] = {'n': len(rows),
                              'path_recall_at_8': sum(r[0] for r in rows) / len(rows),
                              'path_recall_at_16': sum(r[1] for r in rows) / len(rows),
                              'path_recall_unlimited': sum(r[2] for r in rows) / len(rows),
                              'median_lines_unlimited': lines[len(lines) // 2],
                              'max_lines_unlimited': lines[-1]}
    return out


if __name__ == '__main__':
    result = {'reactivation': reactivations(1, 1001),
              'extraction_worlds_1_60': extraction(1, 61),
              'budget_dev_seeds_1_5': budget(range(1, 6))}
    Path(sys.argv[1]).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps(result['reactivation'])[:200])
    for pred, v in result['extraction_worlds_1_60'].items():
        print('EXTRACT', pred, v)
    for name, v in result['budget_dev_seeds_1_5'].items():
        m = v['multihop']
        print('BUDGET %-22s multihop @8=%.2f @16=%.2f unlimited=%.2f median_lines=%d'
              % (name, m['path_recall_at_8'], m['path_recall_at_16'], m['path_recall_unlimited'], m['median_lines_unlimited']))
