"""Audit probes for the 005 explorers (scratch)."""
import sys, tempfile, os
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[4]))
from ivik.candidates.graph import GraphH1Candidate, GraphH2Candidate
from ivik.candidates.explore import AdjacencyH1Candidate, AdjacencyH2Candidate, GatedHashCandidate

def corpus(docs):
    d = tempfile.mkdtemp()
    for name, (title, year, lines) in docs.items():
        open(os.path.join(d, name), 'w').write('# %s\nYear: %d\n\n%s\n' % (title, year, '\n'.join(lines)))
    return d

def run(cls, d, q, as_of, depth=50):
    c = cls(); c.ingest(d, {}); hits = c.search(q, as_of, depth)
    return [h[3] for h in hits], c.last_trailer()

base = {
 'chr.md': ('Ann Lee', 0, ['Ann Lee is a pilot.', 'Ann Lee lives in Port Zed on the planet Kor.']),
 'x.md': ('Port Zed', 0, ['Port Zed is located on Kor.', 'Port Zed is controlled by the Red Guild.', 'Residents of Port Zed: Ann Lee.']),
 'y.md': ('Bay', 0, ['Bay is located on Kor.', 'Bay is controlled by the Red Guild.', 'Residents of Bay: none.']),
 'k.md': ('Kor', 0, ['The planet Kor orbits within the Vex system.']),
 'v.md': ('Vex system', 0, ['The planets of the Vex system are Kor.']),
 'r.md': ('Red Guild', 0, ['The Red Guild is a faction.']),
 'e1.md': ('Relocation of Ann Lee', 3, ['In year 3, Ann Lee moved from Port Zed to Bay.', 'From year 3, Ann Lee lives in Bay on the planet Kor.', 'Ann Lee no longer lives in Port Zed.']),
 'e2.md': ('Relocation of Ann Lee again', 6, ['In year 6, Ann Lee moved from Bay to Port Zed.', 'From year 6, Ann Lee lives in Port Zed on the planet Kor.', 'Ann Lee no longer lives in Bay.']),
}
d = corpus(base)
print('== 1. reactivation A->B->A (lives_in)')
for as_of in (0, 3, 6):
    c = GraphH1Candidate(); c.ingest(d, {}); lex, g = c._build(as_of)
    cur = sorted(e for e in g.current if e[0] == 'Ann Lee' and e[1] == 'lives_in')
    print(' as_of', as_of, 'current residence edges:', cur)

print('== 2. future-dated line inside an early document')
fut = dict(base); fut.pop('e1.md'); fut.pop('e2.md')
fut['chr.md'] = ('Ann Lee', 0, ['Ann Lee is a pilot.', 'Ann Lee lives in Port Zed on the planet Kor.', 'From year 9, Ann Lee lives in Bay on the planet Kor.'])
d2 = corpus(fut)
for cls in (GraphH1Candidate, AdjacencyH1Candidate):
    hits, tr = run(cls, d2, 'Where does Ann Lee live?', 3)
    print(' ', cls.name, 'returns future line:', any('year 9' in h for h in hits))
c = GraphH1Candidate(); c.ingest(d2, {}); lex, g = c._build(3)
print('  graph current at 3:', sorted(e for e in g.current if e[0]=='Ann Lee'))
print('  sources of (Bay located_on Kor) at as_of 3:', g.sources.get(('Bay','located_on','Kor')))

print('== 3. alias collisions')
al = dict(base); al.pop('e1.md'); al.pop('e2.md')
al['chr.md'] = ('Ann Lee', 0, ['Ann Lee is a pilot.', 'Ann Lee lives in Port Zed on the planet Kor.', 'Ann Lee is also known as Red.'])
al['b.md'] = ('Bo Ray', 0, ['Bo Ray is a miner.', 'Bo Ray lives in Bay on the planet Kor.', 'Bo Ray is also known as Red.'])
d3 = corpus(al)
c = GraphH1Candidate(); c.ingest(d3, {}); lex, g = c._build(0)
print('  alias Red ->', lex.aliases.get('Red'), '(two entities claim it; no ambiguity recorded)')
hits, tr = run(GraphH1Candidate, d3, 'Where does Red live?', 0)
print('  graph-h1 "Where does Red live?" ->', [h for h in hits if 'lives in' in h])
al2 = dict(al); al2['b.md'] = ('Bo Ray', 0, ['Bo Ray is a miner.', 'Bo Ray lives in Bay on the planet Kor.', 'Bo Ray is also known as Kor.'])
d4 = corpus(al2); c = GraphH1Candidate(); c.ingest(d4, {}); lex, g = c._build(0)
print('  alias equal to an entity name: mentions("Kor is arid") ->', lex.mentions('Kor is arid'))
nest = dict(base); nest.pop('e1.md'); nest.pop('e2.md'); nest['n.md'] = ('Port Zed North', 0, ['Port Zed North is located on Kor.'])
d5 = corpus(nest); c = GraphH1Candidate(); c.ingest(d5, {}); lex, g = c._build(0)
print('  nested names: mentions("Port Zed North is cold.") ->', lex.mentions('Port Zed North is cold.'))
