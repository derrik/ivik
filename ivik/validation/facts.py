"""Independent, explicit relationship proofs for the template corpus.

No generator/renderer imports. A mention of an entity is never a fact. Each
fact carries a document/line provenance and an effective year. Temporal edges
must match the canonical transition year, not merely the final entity name.
"""

import re
import json
from collections import defaultdict

from ivik.world import index, state_at
from .truth import UnparseableQuestion, _COMPILED, _YEAR_PREFIX, _named


def parse_question(text, as_of):
    match = _YEAR_PREFIX.fullmatch(text)
    body = match.group(2) if match else text
    if match and int(match.group(1)) != as_of:
        raise UnparseableQuestion("text year differs from as_of")
    extra = [
        (r"Who leads the settlement (.+)\?", "settlement_leader"),
        (r"Which faction controls the (.+) system\?", "system_control"),
        (r"In which settlement does the leader of the (.+) system live\?",
         "system_leader_residence"),
    ]
    for pattern, kind in extra:
        found = re.fullmatch(pattern, body)
        if found:
            return kind, found.group(1)
    for pattern, kind, needs_year in _COMPILED:
        found = pattern.fullmatch(body)
        if found:
            if needs_year and not match:
                raise UnparseableQuestion("missing as-of year")
            return kind, found.group(1)
    raise UnparseableQuestion("unrecognized question")


def derive_path(world, question):
    """Independent answer plus ordered canonical edges for every required hop.

    Missing relations return an explicit missing edge (object=None). Open-world
    ignorance is different from a known false proposition.
    """
    year = question['as_of']
    kind, name = parse_question(question['question'], year)
    state = state_at(world, year)
    ids = index(state)
    path = []

    def edge(record, predicate, key, entity=True):
        value = record[key]
        value = ids[value]['name'] if entity else value
        since = 0
        event_keys = {'leader': ('faction', 'leader_change'),
                      'residence': ('character', 'relocation'),
                      'control': ('settlement', 'control_change')}
        if predicate in event_keys:
            field, event_type = event_keys[predicate]
            for event in state['events']:
                if event['type'] == event_type and event[field] == record['id']:
                    since = event['year']
        path.append({'subject': record['name'], 'predicate': predicate,
                     'object': value, 'since': since})
        return ids[record[key]] if entity else value

    if kind in ('settlement_leader', 'system_control', 'system_leader_residence'):
        collection = 'settlements' if kind == 'settlement_leader' else 'systems'
        rec = _named(state, collection, name)
        predicate = 'control' if kind == 'system_control' else 'leader'
        # These properties do not exist in the canonical schema. Do not invent
        # a hidden value or infer it from a nearby faction/planet.
        path.append({'subject': rec['name'], 'predicate': predicate,
                     'object': None, 'since': None})
        if kind == 'system_leader_residence':
            path.append({'subject': None, 'predicate': 'residence',
                         'object': None, 'since': None})
        return 'unknown', False, path
    if kind == 'registration_code':
        rec = _named(state, 'characters', name)
        return 'unknown', False, [{'subject': rec['name'],
                                   'predicate': 'registration_code',
                                   'object': None, 'since': None}]
    mapping = {
        'leader': ('factions', 'leader', 'leader', True),
        'residence': ('characters', 'residence', 'residence', True),
        'control': ('settlements', 'control', 'controlled_by', True),
        'star': ('systems', 'star', 'star', False),
        'climate': ('planets', 'climate', 'climate', False),
        'occupation': ('characters', 'occupation', 'occupation', False),
        'system_of_planet': ('planets', 'system', 'system', True),
    }
    if kind in mapping:
        collection, pred, key, entity = mapping[kind]
        result = edge(_named(state, collection, name), pred, key, entity)
        return result['name'] if entity else result, True, path
    if kind == 'settlement_on_planet':
        planet = _named(state, 'planets', name)
        homes = [s for s in state['settlements'] if s['planet'] == planet['id']]
        if len(homes) != 1:
            raise UnparseableQuestion('reverse question has no unique answer')
        edge(homes[0], 'planet', 'planet')
        return homes[0]['name'], True, path
    if kind in ('multihop_system', 'multihop_faction'):
        home = edge(_named(state, 'characters', name), 'residence', 'residence')
        if kind == 'multihop_faction':
            result = edge(home, 'control', 'controlled_by')
        else:
            planet = edge(home, 'planet', 'planet')
            result = edge(planet, 'system', 'system')
        return result['name'], True, path
    raise UnparseableQuestion(kind)


def line_facts(text):
    """Parse positive assertions, including redundant forms, never mentions.

    Returns (subject, predicate, object). Unsupported prose fails closed.
    """
    text = re.sub(r'^From year \d+, ', '', text)
    patterns = [
        (r'The (.+) is led by (.+)\.', lambda m: [(m[1], 'leader', m[2])]),
        (r'the (.+) is led by (.+)\.', lambda m: [(m[1], 'leader', m[2])]),
        (r'The leader of the (.+) is (.+)\.', lambda m: [(m[1], 'leader', m[2])]),
        (r'(.+) is the leader of the (.+)\.', lambda m: [(m[2], 'leader', m[1])]),
        (r'(.+) lives in (.+) on the planet (.+)\.',
         lambda m: [(m[1], 'residence', m[2]), (m[2], 'planet', m[3])]),
        (r'(.+) is controlled by the (.+)\.', lambda m: [(m[1], 'control', m[2])]),
        (r'(.+) is located on (.+)\.', lambda m: [(m[1], 'planet', m[2])]),
        (r'(.+) is an? .+ on the planet (.+) in the (.+) system\.',
         lambda m: [(m[1], 'planet', m[2]), (m[2], 'system', m[3])]),
        (r'The planet (.+) orbits within the (.+) system\.',
         lambda m: [(m[1], 'system', m[2])]),
        (r'(.+) is an? (.+) planet in the (.+) system\.',
         lambda m: [(m[1], 'climate', m[2]), (m[1], 'system', m[3])]),
        (r'The climate of (.+) is (.+)\.', lambda m: [(m[1], 'climate', m[2])]),
        (r'(.+) is a star system orbiting an? (.+)\.', lambda m: [(m[1], 'star', m[2])]),
        (r'The star of the (.+) system is an? (.+)\.', lambda m: [(m[1], 'star', m[2])]),
        (r'(.+) is a member of the (.+)\.', lambda m: [(m[1], 'member', m[2])]),
        (r'In year \d+, (.+) replaced (.+) as leader of the (.+)\.',
         lambda m: [(m[3], 'leader', m[1])]),
        (r'In year \d+, (.+) moved from (.+) to (.+)\.',
         lambda m: [(m[1], 'residence', m[3])]),
        (r'In year \d+, control of (.+) passed from the (.+) to the (.+)\.',
         lambda m: [(m[1], 'control', m[3])]),
        (r'(.+) leads the settlement (.+)\.', lambda m: [(m[2], 'leader', m[1])]),
        (r'The (.+) system is controlled by the (.+)\.', lambda m: [(m[1], 'control', m[2])]),
        (r'The (.+) system is led by (.+)\.', lambda m: [(m[1], 'leader', m[2])]),
    ]
    # Specific system assertions must precede their generic counterparts.
    for pattern, convert in patterns[-2:] + patterns[:-2]:
        match = re.fullmatch(pattern, text)
        if match:
            return convert(match)
    lists = [
        (r'Residents of (.+): (.+)\.', 'residence', True),
        (r'Settlements on (.+): (.+)\.', 'planet', True),
        (r'The planets of the (.+) system are (.+)\.', 'system', True),
        (r'Settlements controlled by the (.+): (.+)\.', 'control', True),
        (r'Members of the (.+): (.+)\.', 'member', True),
    ]
    for pattern, pred, _ in lists:
        match = re.fullmatch(pattern, text)
        if match:
            values = re.split(r', | and ', match[2])
            return [(v, pred, match[1]) for v in values if v != 'none']
    # Restrict the generic occupation form to the canonical vocabulary.
    match = re.fullmatch(r'(.+) is an? (pilot|engineer|diplomat|merchant|scholar|soldier|physician|smuggler|archivist|navigator)\.', text)
    return [(match[1], 'occupation', match[2])] if match else []


class FactIndex:
    def __init__(self, documents):
        self.lines = {}
        self.facts = defaultdict(list)
        self.by_text = defaultdict(list)
        for name, text in sorted(documents.items()):
            match = re.search(r'^Year: (\d+)$', text, re.M)
            if not match:
                continue  # Undated evidence cannot establish temporal support.
            year = int(match[1])
            for number, line in enumerate(text.splitlines(), 1):
                ref = (name, number)
                self.lines[ref] = {'document': name, 'line': number,
                                   'year': year, 'text': line}
                self.by_text[line].append(ref)
                dated = re.match(r'^(?:From|In) year (\d+), ', line)
                if dated and int(dated[1]) != year:
                    continue  # inconsistent temporal provenance is not support
                for subject, predicate, value in line_facts(line):
                    # Immutable edges repeated in mutation documents retain
                    # validity from year zero; mutable edges use document time.
                    since = year if predicate in ('leader', 'residence', 'control') else 0
                    self.facts[(subject, predicate)].append((value, since, ref))

    def support(self, edge, as_of):
        entries = [(v, y, r) for v, y, r in self.facts.get((edge['subject'], edge['predicate']), [])
                   if self.lines[r]['year'] <= as_of and y <= as_of]
        if not entries:
            return set()
        latest = max(y for _, y, _ in entries)
        current = [(v, y, r) for v, y, r in entries if y == latest]
        if len({v for v, _, _ in current}) != 1:
            return set()  # contradictory simultaneous assertions
        return {r for v, y, r in current
                if (edge['object'] is None or v == edge['object'])
                and (edge['since'] is None or y == edge['since'])}

    def proof(self, path, as_of):
        return [[self.lines[r] for r in sorted(self.support(e, as_of))] for e in path]

    def retrieval_metrics(self, path, as_of, evidence, available):
        if evidence is None or not available:
            return dict(evidence_recall=None, evidence_precision=None, complete_path_recall=None)
        gold = [self.support(edge, as_of) for edge in path]
        retrieved = []
        seen = set()
        # Precision uses distinct retrieved citations, so repeating a useful
        # line cannot dilute the penalty for irrelevant or fabricated lines.
        for item in evidence:
            key = json.dumps(item, sort_keys=True)
            if key in seen:
                continue
            seen.add(key)
            if (isinstance(item, dict) and set(item) == {'document', 'line'}
                    and isinstance(item['document'], str)
                    and type(item['line']) is int and item['line'] > 0):
                ref = (item['document'], item['line'])
                retrieved.append({ref} if ref in self.lines else set())
            else:
                retrieved.append(set())
        covered = sum(any(refs & support for refs in retrieved) for support in gold)
        relevant = set().union(*gold) if gold else set()
        hits = sum(bool(refs & relevant) for refs in retrieved)
        return {'evidence_recall': covered / len(gold) if gold else None,
                'complete_path_recall': float(covered == len(gold)) if gold else None,
                'evidence_precision': hits / len(retrieved) if retrieved else None}


def validate_paths(world, questions, answers, documents):
    """Validate keys and all hops independently; save inspectable proofs."""
    index_ = FactIndex(documents)
    by_id = {a['id']: a for a in answers}
    issues, proofs = [], {}
    if len(by_id) != len(answers) or set(by_id) != {q['id'] for q in questions} or len({q['id'] for q in questions}) != len(questions):
        issues.append('ISSUE ids question/answer identifiers must be unique and aligned')
    seen = set()
    for q in questions:
        try:
            expected, available, path = derive_path(world, q)
        except (UnparseableQuestion, KeyError, TypeError, ValueError) as exc:
            issues.append('ISSUE unparseable %s %s' % (q['id'], exc))
            continue
        answer = by_id.get(q['id'], {})
        if answer.get('expected') != expected or answer.get('available') is not available:
            issues.append('ISSUE truth %s' % q['id'])
        if (q['category'] == 'unanswerable') != (not available):
            issues.append('ISSUE category %s' % q['id'])
        key = (q['category'], q['as_of'], tuple((e['subject'], e['predicate'], e['object']) for e in path))
        if key in seen:
            issues.append('ISSUE duplicate %s' % q['id'])
        seen.add(key)
        proof = index_.proof(path, q['as_of'])
        if available and not all(proof):
            issues.append('ISSUE unsupported %s missing relationship hops' % q['id'])
        missing = path[0] if path else None
        asserted = missing and any(index_.lines[r]['year'] <= q['as_of']
                    for _, _, r in index_.facts.get((missing['subject'], missing['predicate']), []))
        if not available and asserted:
            issues.append('ISSUE evidence-present %s missing relation is now asserted' % q['id'])
        proofs[q['id']] = {'expected': expected, 'available': available,
                           'path': path, 'support': proof}
    return issues, proofs
