"""Experiment 005B: knowledge-lifecycle harness for retrievers (offline).

For each world (a seeded V3 world, template corpus) and each retriever, ONE
sandboxed worker (`CandidateProcess`) ingests the base corpus once; a fixed
script of corpus operations is then applied with the worker's incremental
`add_document` / `remove_document`, never a re-ingest. After every operation
every probe is searched at depth 16 and scored against the corpus that is
visible at that step:

* truth is evidence truth: `FactIndex` over the visible documents decides
  whether a probe is answerable and which lines support each path edge
  (`derive_path` over a world that never contains the scripted changes is
  NOT used); the harness also checks that the visible corpus says what the
  script intended (self-check, fails loudly);
* complete-path recall at K = 8 and 16 for answerable probes;
* integrity: returned lines whose document is not visible or whose text
  differs from the visible line (`ghost`), and lines dated after as_of
  (`future`);
* staleness: the top K holds a line asserting a superseded value of the
  probe's first edge but no line supporting the current value;
* contradiction: for a same-year conflict, whether both conflicting lines are
  in the top K (the conflict is visible to a reader);
* rebuild consistency: a second, fresh worker ingests the visible corpus
  from scratch; its ranked lists are compared with the incremental worker's;
* update latency (wall time of each add/remove call through the worker),
  median search latency after the step, and the worker's storage bytes;
* for the hop explorers, path recall and size of the unlimited-depth output
  (depth 100000), which separates the state of the explorer's knowledge from
  the hop-ordered budget effect at K <= 16.

Scripted operations (years after the world's last event, L):

  base            nothing changes
  move-1          add r1: C1 moves A -> B in year L+1
  move-2          add r2: C1 moves B -> A in year L+2 (A -> B -> A)
  delete-move-2   remove r2: C1 is in B again from L+1
  delete-move-1   remove r1: C1 never moved
  sources-add     add m1 (relocation C2 A2 -> E, year L+1) and m2 (an
                  independent register stating C2 lives in E, year L+1)
  sources-drop-1  remove m1: m2 alone still supports E
  sources-drop-2  remove m2: C2 back in A2
  alias           add a register: "C3 is also known as <alias>." (year 0)
  new-entity      add a document for a new character N (year L+3)
  contradiction   add two same-year (L+4) documents placing C4 in two
                  different settlements
  hub-delete      remove the own document of settlement H (its residents'
                  lines and the faction's control list still mention it)

Unrelated probes are the world's benchmark questions whose supporting paths
touch none of the entities the script changes; they measure preservation of
knowledge that no operation concerns.

Usage: lifecycle.py OUT_DIR SEED[,SEED...] RETRIEVER[,RETRIEVER...]
       (IVIK_MODEL_DIR for neural retrievers; IVIK_EMBED_DEVICE=cpu)
"""
import json
import os
from pathlib import Path
import random
import re
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from ivik.render import get_renderer  # noqa: E402
from ivik.runner.frontier import build_world  # noqa: E402
from ivik.runner.process import CandidateProcess  # noqa: E402
from ivik.validation.facts import FactIndex, derive_path  # noqa: E402
from ivik.world import generate_world, index, state_at  # noqa: E402

SIZE, MUTATIONS, PER_CATEGORY = 5, 4, 5
DEPTH = 16
UNLIMITED = 100000
HOP_PREFIXES = ('explore-hash-', 'adjacency-', 'graph-', 'hybrid-graph-hash-')
KS = (8, 16)
SYLLABLES = ('qua', 'zor', 'vel', 'thim', 'brox', 'yen', 'dask', 'lume', 'grav', 'opp')


def fresh_name(rng, taken_words):
    """Two-word name; no word is a substring of an existing word or vice versa."""
    while True:
        words = [''.join(rng.choice(SYLLABLES) for _ in range(3)).capitalize()
                 for _ in range(2)]
        lw = [w.lower() for w in words]
        if words[0] == words[1]:
            continue
        if any(a in b or b in a for a in lw for b in taken_words):
            continue
        taken_words.update(lw)
        return ' '.join(words)


def doc(title, year, lines):
    return '# %s\nYear: %d\n\n%s\n' % (title, year, '\n'.join(lines))


def relocation(year, who, old, new, planet):
    return ["In year %d, %s moved from %s to %s." % (year, who, old, new),
            "From year %d, %s lives in %s on the planet %s." % (year, who, new, planet),
            "%s no longer lives in %s." % (who, old)]


class Script:
    """Entities, scripted documents, operations and probes for one world."""

    def __init__(self, seed):
        raw = generate_world(seed, SIZE, MUTATIONS)
        self.seed = seed
        self.raw = raw
        self.world = build_world(seed, SIZE, MUTATIONS, PER_CATEGORY)
        self.base = dict(self.world['documents'])
        last = max([e['year'] for e in raw['events']] + [0])
        st = state_at(raw, last)
        ids = index(st)
        rng = random.Random('005b-%d' % seed)
        moved = {e['character'] for e in raw['events'] if e['type'] == 'relocation'}
        chars = [c for c in st['characters'] if c['id'] not in moved]
        rng.shuffle(chars)
        c1, c2, c3, c4 = chars[:4]
        settle = st['settlements']
        name = lambda i: ids[i]['name']  # noqa: E731
        planet_of = {s['name']: name(s['planet']) for s in settle}
        system_of = {s['name']: name(ids[s['planet']]['system']) for s in settle}
        control_of = {s['name']: name(s['controlled_by']) for s in settle}

        def other(home, avoid=()):
            pool = [s['name'] for s in settle if s['name'] != home and s['name'] not in avoid
                    and system_of[s['name']] != system_of[home]]
            pool = pool or [s['name'] for s in settle if s['name'] != home]
            return rng.choice(sorted(pool))
        a, a2, a3, a4 = (name(c['residence']) for c in (c1, c2, c3, c4))
        b = other(a)
        e = other(a2)
        x1 = other(a4)
        x2 = other(a4, avoid=(x1,))
        residents = {}
        for c in st['characters']:
            residents.setdefault(name(c['residence']), []).append(c)
        hubs = sorted(s for s in residents if s not in (a, a2, a3, a4, b, e, x1, x2))
        hub = rng.choice(hubs) if hubs else None
        hub_doc = [n for n, t in self.base.items() if t.startswith('# %s\n' % hub)][0] if hub else None
        taken = {w.lower() for t in self.base.values() for w in re.findall(r'[A-Za-z]+', t)}
        alias = fresh_name(rng, taken)
        newcomer = fresh_name(rng, taken)
        newcomer_home = rng.choice(sorted(s for s in planet_of if s != hub))
        faction = rng.choice(sorted(name(f['id']) for f in st['factions']))
        y1, y2, y3, y4 = last + 1, last + 2, last + 3, last + 4
        C1, C2, C3, C4 = (c['name'] for c in (c1, c2, c3, c4))
        self.entities = dict(last_event_year=last, C1=C1, A=a, B=b, C2=C2, A2=a2, E=e,
                             C3=C3, alias=alias, C4=C4, X1=x1, X2=x2,
                             newcomer=newcomer, newcomer_home=newcomer_home,
                             newcomer_faction=faction, hub=hub, hub_document=hub_doc)
        docs = {
            'zz-r1.md': doc('Relocation of %s' % C1, y1, relocation(y1, C1, a, b, planet_of[b])),
            'zz-r2.md': doc('Relocation of %s' % C1, y2, relocation(y2, C1, b, a, planet_of[a])),
            'zz-m1.md': doc('Relocation of %s' % C2, y1, relocation(y1, C2, a2, e, planet_of[e])),
            'zz-m2.md': doc('Census of %s' % e, y1, ["%s lives in %s on the planet %s." % (C2, e, planet_of[e])]),
            'zz-alias.md': doc('Register of names', 0, ["%s is also known as %s." % (C3, alias)]),
            'zz-new.md': doc(newcomer, y3, ["%s is a pilot." % newcomer,
                                            "%s is a member of the %s." % (newcomer, faction),
                                            "%s lives in %s on the planet %s." % (newcomer, newcomer_home, planet_of[newcomer_home])]),
            'zz-x1.md': doc('Report on %s' % C4, y4, ["From year %d, %s lives in %s on the planet %s." % (y4, C4, x1, planet_of[x1])]),
            'zz-x2.md': doc('Rumour about %s' % C4, y4, ["From year %d, %s lives in %s on the planet %s." % (y4, C4, x2, planet_of[x2])]),
        }
        self.docs = docs
        self.operations = [
            ('base', []), ('move-1', [('add', 'zz-r1.md')]), ('move-2', [('add', 'zz-r2.md')]),
            ('delete-move-2', [('remove', 'zz-r2.md')]), ('delete-move-1', [('remove', 'zz-r1.md')]),
            ('sources-add', [('add', 'zz-m1.md'), ('add', 'zz-m2.md')]),
            ('sources-drop-1', [('remove', 'zz-m1.md')]), ('sources-drop-2', [('remove', 'zz-m2.md')]),
            ('alias', [('add', 'zz-alias.md')]), ('new-entity', [('add', 'zz-new.md')]),
            ('contradiction', [('add', 'zz-x1.md'), ('add', 'zz-x2.md')]),
        ]
        if hub_doc:
            self.operations.append(('hub-delete', [('remove', hub_doc)]))
        res = "As of year %d: In which settlement does %s live?"
        sysq = "As of year %d: In which star system is the settlement where %s lives?"
        facq = "As of year %d: Which faction controls the settlement where %s lives?"
        P = []  # (label, scenario, question text, as_of, path_subject, kind)
        for label, y in (('hist', y1 - 1), ('y1', y1), ('y2', y2)):
            P.append(('repeat/residence-%s' % label, 'repeat', res % (y, C1), y, C1, 'residence'))
        P.append(('repeat/system-y2', 'repeat', sysq % (y2, C1), y2, C1, 'multihop_system'))
        P.append(('repeat/faction-y2', 'repeat', facq % (y2, C1), y2, C1, 'multihop_faction'))
        for label, y in (('hist', y1 - 1), ('y1', y1)):
            P.append(('sources/residence-%s' % label, 'sources', res % (y, C2), y, C2, 'residence'))
        P.append(('sources/system-y1', 'sources', sysq % (y1, C2), y1, C2, 'multihop_system'))
        P.append(('alias/residence', 'alias', res % (last, alias), last, C3, 'residence'))
        P.append(('alias/faction', 'alias', facq % (last, alias), last, C3, 'multihop_faction'))
        P.append(('new/residence-y3', 'new-entity', res % (y3, newcomer), y3, newcomer, 'residence'))
        P.append(('new/residence-before', 'new-entity', res % (y3 - 1, newcomer), y3 - 1, newcomer, 'residence'))
        P.append(('new/faction-y3', 'new-entity', facq % (y3, newcomer), y3, newcomer, 'multihop_faction'))
        P.append(('conflict/residence-y4', 'contradiction', res % (y4, C4), y4, C4, 'residence'))
        P.append(('conflict/residence-hist', 'contradiction', res % (y4 - 1, C4), y4 - 1, C4, 'residence'))
        if hub:
            for i, c in enumerate(sorted(residents[hub], key=lambda c: c['name'])[:2]):
                P.append(('hub/system-%d' % i, 'hub', sysq % (last, c['name']), last, c['name'], 'multihop_system'))
                P.append(('hub/faction-%d' % i, 'hub', facq % (last, c['name']), last, c['name'], 'multihop_faction'))
        self.probes = [dict(label=p[0], scenario=p[1], question=p[2], as_of=p[3],
                            subject=p[4], kind=p[5]) for p in P]
        touched = {C1, C2, C3, C4, a, a2, a3, a4, b, e, x1, x2, hub, newcomer_home,
                   faction, newcomer, alias}
        for q in self.world['questions']:
            path = self.world['proofs'][q['id']]['path']
            names = {x for edge in path for x in (edge['subject'], edge['object'])} | {
                w for w in touched if w and w in q['question']}
            if names & touched:
                continue
            self.probes.append(dict(label='unrelated/%s' % q['id'], scenario='unrelated',
                                    question=q['question'], as_of=q['as_of'],
                                    benchmark_path=path,
                                    available=self.world['truth'][q['id']]['available']))

    def path(self, probe, facts):
        """Evidence path over the visible corpus: [edge], available."""
        if probe['scenario'] == 'unrelated':
            return probe['benchmark_path'], probe['available']
        y = probe['as_of']

        def current(subject, predicate):
            entries = [(v, s, r) for v, s, r in facts.facts.get((subject, predicate), [])
                       if facts.lines[r]['year'] <= y and s <= y]
            if not entries:
                return None, None
            latest = max(s for _, s, _ in entries)
            values = {v for v, s, _ in entries if s == latest}
            return (values.pop(), latest) if len(values) == 1 else (None, latest)
        path = []
        home, since = current(probe['subject'], 'residence')
        path.append({'subject': probe['subject'], 'predicate': 'residence',
                     'object': home, 'since': since})
        if home is None:
            return path, False
        if probe['kind'] == 'multihop_faction':
            value, since = current(home, 'control')
            path.append({'subject': home, 'predicate': 'control', 'object': value, 'since': since})
        elif probe['kind'] == 'multihop_system':
            planet, since = current(home, 'planet')
            path.append({'subject': home, 'predicate': 'planet', 'object': planet, 'since': since})
            if planet is not None:
                value, since = current(planet, 'system')
                path.append({'subject': planet, 'predicate': 'system', 'object': value, 'since': since})
        ok = all(edge['object'] is not None for edge in path) and all(facts.support(edge, y) for edge in path)
        return path, ok


def self_check(script, step, facts):
    """The visible corpus must say what the script intends at each step."""
    e = script.entities
    expect = {}
    order = [name for name, _ in script.operations]
    i = order.index(step)
    r1 = order.index('move-1') <= i < order.index('delete-move-1')
    r2 = order.index('move-2') <= i < order.index('delete-move-2')
    expect['repeat/residence-hist'] = e['A']
    expect['repeat/residence-y1'] = e['B'] if r1 else e['A']
    expect['repeat/residence-y2'] = e['A'] if r2 else (e['B'] if r1 else e['A'])
    m = order.index('sources-add') <= i < order.index('sources-drop-2')
    expect['sources/residence-y1'] = e['E'] if m else e['A2']
    expect['sources/residence-hist'] = e['A2']
    new = i >= order.index('new-entity')
    expect['new/residence-y3'] = e['newcomer_home'] if new else None
    expect['new/residence-before'] = None
    expect['conflict/residence-y4'] = None if i >= order.index('contradiction') else 'C4-home'
    out = {}
    for p in script.probes:
        if p['label'] not in expect:
            continue
        path, ok = script.path(p, facts)
        got = path[0]['object'] if ok else None
        want = expect[p['label']]
        if want == 'C4-home':
            if not ok:
                raise AssertionError('%s: %s unavailable before contradiction' % (step, p['label']))
            continue
        if got != want:
            raise AssertionError('self-check %s seed %d %s: corpus says %r, script %r'
                                 % (step, script.seed, p['label'], got, want))
        out[p['label']] = got
    return out


def lines_for(facts, subject, predicate, as_of):
    return [(v, s, r) for v, s, r in facts.facts.get((subject, predicate), [])
            if facts.lines[r]['year'] <= as_of]


def score(probe, path, available, facts, visible, hits):
    refs = [(h['document'], h['line']) for h in hits]
    out = {'refs': refs}
    ghost = 0
    for h in hits:
        text = visible.get(h['document'])
        lines = text.splitlines() if text is not None else []
        if text is None or not 0 < h['line'] <= len(lines) or lines[h['line'] - 1] != h['text']:
            ghost += 1
    out['ghost'] = ghost
    out['future'] = sum(1 for h in hits if h['year'] > probe['as_of'])
    for k in KS:
        top = [{'document': d, 'line': n} for d, n in refs[:k]]
        if available:
            m = facts.retrieval_metrics(path, probe['as_of'], top, True)
            out['path@%d' % k] = m['complete_path_recall']
            out['recall@%d' % k] = m['evidence_recall']
            first = path[0]
            if probe['scenario'] != 'unrelated':
                current = facts.support(first, probe['as_of'])
                stale = {r for v, s, r in lines_for(facts, first['subject'], first['predicate'], probe['as_of'])
                         if v != first['object']}
                got = set(refs[:k])
                out['stale@%d' % k] = bool(got & stale) and not (got & current)
        else:
            out['path@%d' % k] = None
            if probe['scenario'] == 'contradiction':
                y = probe['as_of']
                entries = lines_for(facts, probe['subject'], 'residence', y)
                if entries:
                    latest = max(s for _, s, _ in entries)
                    values = {}
                    for v, s, r in entries:
                        if s == latest:
                            values.setdefault(v, set()).add(r)
                    got = set(refs[:k])
                    out['conflict_visible@%d' % k] = (len(values) > 1 and
                                                      all(got & rs for rs in values.values()))
    return out


def run(script, name, log):
    visible = dict(script.base)
    corpus = tempfile.mkdtemp(prefix='005b-')
    for n, t in visible.items():
        Path(corpus, n).write_text(t)
    record = {'retriever': name, 'seed': script.seed, 'steps': [], 'error': None}
    try:
        worker = CandidateProcess(name, timeout=600)
        worker.__enter__()
    except Exception as exc:
        record['error'] = 'start failed: %s' % exc
        return record
    try:
        t = time.perf_counter()
        worker.ingest(corpus, {})
        record['ingest_ms'] = (time.perf_counter() - t) * 1000
        baseline = {}
        for step, ops in script.operations:
            latency = []
            for op, doc_name in ops:
                t = time.perf_counter()
                if op == 'add':
                    text = script.docs[doc_name]
                    worker.add_document(doc_name, text)
                    visible[doc_name] = text
                else:
                    worker.remove_document(doc_name)
                    visible.pop(doc_name)
                latency.append({'op': op, 'document': doc_name,
                                'ms': (time.perf_counter() - t) * 1000})
            facts = FactIndex(visible)
            checked = self_check(script, step, facts)
            storage = worker.storage_bytes()
            fresh_dir = tempfile.mkdtemp(prefix='005b-fresh-')
            for n, t_ in visible.items():
                Path(fresh_dir, n).write_text(t_)
            with CandidateProcess(name, timeout=600) as fresh:
                t = time.perf_counter()
                fresh.ingest(fresh_dir, {})
                rebuild_ms = (time.perf_counter() - t) * 1000
                probes = {}
                search_ms = []
                for p in script.probes:
                    path, available = script.path(p, facts)
                    t = time.perf_counter()
                    hits = worker.search(p['question'], p['as_of'], depth=DEPTH)
                    search_ms.append((time.perf_counter() - t) * 1000)
                    rebuilt = fresh.search(p['question'], p['as_of'], depth=DEPTH)
                    s = score(p, path, available, facts, visible, hits)
                    s['available'] = available
                    s['truth'] = [edge['object'] for edge in path]
                    if name.startswith(HOP_PREFIXES):
                        full = worker.search(p['question'], p['as_of'], depth=UNLIMITED)
                        s['lines@all'] = len(full)
                        s['ghost@all'] = score(p, path, available, facts, visible, full)['ghost']
                        if available:
                            s['path@all'] = facts.retrieval_metrics(
                                path, p['as_of'], [{'document': h['document'], 'line': h['line']}
                                                   for h in full], True)['complete_path_recall']
                    s['rebuild_identical'] = ([(h['document'], h['line']) for h in rebuilt]
                                              == s['refs'])
                    if step == 'base':
                        baseline[p['label']] = s['refs']
                    s['same_as_base'] = s['refs'] == baseline.get(p['label'])
                    probes[p['label']] = s
            record['steps'].append({'step': step, 'operations': latency, 'storage_bytes': storage,
                                    'rebuild_ingest_ms': rebuild_ms, 'self_check': checked,
                                    'search_ms': sorted(search_ms)[len(search_ms) // 2],
                                    'probes': probes})
            avail = [s for s in probes.values() if s['available']]
            log.write('STEP seed=%d %-22s %-15s path@8=%.3f ghost=%d future=%d rebuild_same=%d/%d ops_ms=%s\n' % (
                script.seed, name, step, sum(s['path@8'] for s in avail) / max(1, len(avail)),
                sum(s['ghost'] for s in probes.values()), sum(s['future'] for s in probes.values()),
                sum(s['rebuild_identical'] for s in probes.values()), len(probes),
                ','.join('%.1f' % o['ms'] for o in latency)))
            log.flush()
    except Exception as exc:
        record['error'] = '%s: %s' % (type(exc).__name__, exc)
        log.write('ERROR seed=%d %s %s\n' % (script.seed, name, record['error']))
    finally:
        worker.__exit__(None, None, None)
    return record


def main(out_dir, seeds, names):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / 'lifecycle.log', 'a') as log:
        for seed in seeds:
            script = Script(seed)
            world_dir = out / ('world-%d' % seed)
            world_dir.mkdir(exist_ok=True)
            (world_dir / 'script.json').write_text(json.dumps(
                {'seed': seed, 'entities': script.entities, 'documents': script.docs,
                 'operations': script.operations,
                 'probes': [{k: v for k, v in p.items() if k != 'benchmark_path'}
                            for p in script.probes],
                 'base_corpus_hash': script.world['hashes']['corpus']}, indent=2) + '\n')
            log.write('WORLD seed=%d probes=%d unrelated=%d entities=%s\n' % (
                seed, len(script.probes), sum(p['scenario'] == 'unrelated' for p in script.probes),
                json.dumps(script.entities, sort_keys=True)))
            for name in names:
                record = run(script, name, log)
                (world_dir / ('%s.json' % name)).write_text(json.dumps(record, sort_keys=True) + '\n')


if __name__ == '__main__':
    main(sys.argv[1], [int(s) for s in sys.argv[2].split(',')], sys.argv[3].split(','))
