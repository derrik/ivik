"""Experiment 005A diagnostics over one run-retrieval report (offline).

Rebuilds each world of the report from its seed and computes, with the
frozen implementation run in-process (no worker sandbox; the simulator state
is read only to score):

1. reproducibility: in-process ranked lists (depth = the report's largest
   depth) equal the worker's ranked lists in report.json, for every
   standard-library retriever (neural ones need the model runtime and were
   checked by the development repeat);
2. unlimited exploration: complete-path recall and number of lines when the
   hop explorers return everything they reach (depth 100000), overall and per
   category; this separates "traversal reached the path" from "the reader
   received it within K";
3. redundancy at K in {8, 16} for every retriever (from report ranked lists):
   per answerable question, the share of returned lines that support a gold
   path edge already supported by an earlier returned line (redundant), that
   support a new edge (novel), or none (irrelevant);
4. unsupported traversal at K in {8, 16} for graph/hybrid-graph explorers:
   per question, edges that are current in the candidate's graph at as_of,
   have a returned hop>=1 line as provenance, and are false in the simulator
   at as_of;
5. extraction accuracy of the graph at every event year, per predicate
   (planet control separated: the template corpus never re-renders it).

Usage: diagnostics.py REPORT.json OUT.json
"""
import collections
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ivik.candidates import CANDIDATES  # noqa: E402
from ivik.retrieval.registry import EXPLORERS  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402
from ivik.world import generate_world, index, state_at  # noqa: E402

STDLIB = ('sqlite-fts', 'sqlite-bm25', 'dense-hash', 'hybrid-hash')
EXPLORER_NAMES = tuple(spec.name for spec in EXPLORERS)
HOP_EXPLORERS = tuple(n for n in EXPLORER_NAMES if n != 'gated-hash')
GRAPHS = tuple(n for n in EXPLORER_NAMES if n.startswith(('graph-', 'hybrid-graph-')))
PREDICATES = ('lives_in', 'member_of', 'controlled_by', 'located_on', 'in_system',
              'led_by', 'planet_controlled_by')


def truth_edges(raw, year):
    st = state_at(raw, year)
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


def relabel(edges, planets):
    return {(s, 'planet_controlled_by' if p == 'controlled_by' and s in planets else p, o)
            for s, p, o in edges}


def redundancy(facts, path, as_of, refs):
    gold = [facts.support(edge, as_of) for edge in path]
    covered = set()
    novel = redundant = irrelevant = 0
    for ref in refs:
        hit = [i for i, support in enumerate(gold) if ref in support]
        if not hit:
            irrelevant += 1
        elif any(i not in covered for i in hit):
            novel += 1
            covered.update(hit)
        else:
            redundant += 1
    n = len(refs)
    return None if n == 0 else (novel / n, redundant / n, irrelevant / n)


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def main(report_path, out_path):
    report = json.loads(Path(report_path).read_text())
    size, mutations, per_category = report['size'], report['mutations'], 5
    max_depth = max(report['depths'])
    rows = collections.defaultdict(dict)
    for row in report['questions']:
        rows[(row['seed'], row['candidate'])][row['question_id']] = row['ranked']
    names = report['candidate_names']
    repro = collections.Counter()
    unlimited = collections.defaultdict(lambda: collections.defaultdict(list))
    redund = collections.defaultdict(lambda: collections.defaultdict(list))
    unsupported = collections.defaultdict(lambda: collections.defaultdict(list))
    extraction = collections.Counter()
    for seed in report['seeds']:
        world = build_world(seed, size, mutations, per_category)
        raw = generate_world(seed, size, mutations)
        planets = {p['name'] for p in raw['planets']}
        corpus = tempfile.mkdtemp()
        for name, text in world['documents'].items():
            Path(corpus, name).write_text(text)
        facts, proofs, truth = world['facts'], world['proofs'], world['truth']
        truths = {}
        for name in names:
            ranked = rows.get((seed, name), {})
            for q in world['questions']:
                if not truth[q['id']]['available'] or q['id'] not in ranked:
                    continue
                refs = [(h['document'], h['line']) for h in ranked[q['id']]]
                for k in (8, 16):
                    r = redundancy(facts, proofs[q['id']]['path'], q['as_of'], refs[:k])
                    if r is not None:
                        redund[name][k].append(r)
        for name in tuple(STDLIB) + EXPLORER_NAMES:
            if name not in names:
                continue
            candidate = CANDIDATES[name]()
            candidate.ingest(corpus, {})
            graph_cache = {}
            for q in world['questions']:
                if getattr(candidate, 'ranked', False):  # as the worker does
                    hits = candidate.search(q['question'], q['as_of'], depth=max_depth)
                else:
                    hits = candidate.search(q['question'], q['as_of'])[:max_depth]
                mine = [(h[1], h[2]) for h in hits]
                theirs = [(h['document'], h['line']) for h in rows[(seed, name)][q['id']]]
                repro[name, mine == theirs] += 1
                available = truth[q['id']]['available']
                if name in HOP_EXPLORERS:
                    full = candidate.search(q['question'], q['as_of'], 100000)
                    refs = [{'document': h[1], 'line': h[2]} for h in full]
                    if available:
                        pr = facts.retrieval_metrics(proofs[q['id']]['path'], q['as_of'],
                                                     refs, True)['complete_path_recall']
                        for key in ('all', q['category']):
                            unlimited[name][key].append((pr, len(full)))
                    else:
                        unlimited[name]['unanswerable'].append((None, len(full)))
                if name in GRAPHS:
                    if q['as_of'] not in graph_cache:
                        _lexicon, graph = candidate._build(q['as_of'])
                        by_line = collections.defaultdict(set)
                        for edge in graph.current:
                            for src in graph.permitted_sources(edge, q['as_of']):
                                by_line[src].add(edge)
                        if q['as_of'] not in truths:
                            truths[q['as_of']] = truth_edges(raw, q['as_of'])
                        graph_cache[q['as_of']] = by_line
                    by_line = graph_cache[q['as_of']]
                    true_now = truths[q['as_of']]
                    for k in (8, 16):
                        edges = set()
                        for h in hits[:k]:
                            if h[4] >= 1.0:
                                edges |= by_line.get((h[1], h[2]), set())
                        false = relabel(edges, planets) - true_now
                        unsupported[name][k].append(len(false))
        graph = CANDIDATES['graph-h1']()
        graph.ingest(corpus, {})
        for year in sorted({0} | {e['year'] for e in raw['events']}):
            _lexicon, g = graph._build(year)
            current = relabel(g.current, planets)
            true_now = truth_edges(raw, year)
            for pred in PREDICATES:
                t = {e for e in true_now if e[1] == pred}
                c = {e for e in current if e[1] == pred}
                extraction[pred, 'correct'] += len(t & c)
                extraction[pred, 'missing'] += len(t - c)
                extraction[pred, 'incorrect'] += len(c - t)
    out = {
        'report': str(report_path), 'seeds': report['seeds'], 'role': report['role'],
        'reproducibility': {name: {'identical': repro[name, True],
                                   'different': repro[name, False]}
                            for name in sorted({n for n, _ in repro})},
        'unlimited_exploration': {
            name: {key: {'n': len(v),
                         'path_recall': mean([x[0] for x in v]),
                         'mean_lines': mean([x[1] for x in v]),
                         'median_lines': sorted(x[1] for x in v)[len(v) // 2]}
                   for key, v in sorted(cats.items())}
            for name, cats in unlimited.items()},
        'redundancy': {name: {str(k): {'n': len(v), 'novel': mean([x[0] for x in v]),
                                       'redundant': mean([x[1] for x in v]),
                                       'irrelevant': mean([x[2] for x in v])}
                              for k, v in ks.items()}
                       for name, ks in redund.items()},
        'unsupported_traversal': {name: {str(k): {
            'questions': len(v), 'mean_false_edges': mean(v),
            'questions_with_false_edge': sum(1 for x in v if x)}
            for k, v in ks.items()} for name, ks in unsupported.items()},
        'extraction': {pred: {k: extraction[pred, k] for k in ('correct', 'missing', 'incorrect')}
                       for pred in PREDICATES},
    }
    Path(out_path).write_text(json.dumps(out, indent=2, sort_keys=True) + '\n')
    bad = {n: v for n, v in out['reproducibility'].items() if v['different']}
    print('REPRO identical for all' if not bad else 'REPRO DIFFERENCES %s' % bad)
    for name in HOP_EXPLORERS:
        if name in out['unlimited_exploration']:
            m = out['unlimited_exploration'][name].get('multihop', {})
            a = out['unlimited_exploration'][name]['all']
            print('UNLIMITED %-22s path_all=%.3f path_multihop=%s median_lines=%d'
                  % (name, a['path_recall'], m.get('path_recall'), a['median_lines']))
    for name, v in out['unsupported_traversal'].items():
        print('UNSUPPORTED %-22s k=8 mean=%.3f questions=%d' % (
            name, v['8']['mean_false_edges'], v['8']['questions_with_false_edge']))
    print('EXTRACTION', json.dumps(out['extraction']))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
