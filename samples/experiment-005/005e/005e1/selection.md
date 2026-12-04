# 005E.1 candidate selection (development worlds only)

**Inputs.**
- Development report: `development/development-report.json` (`rt-0001`,
  role=development).
- Seeds 1–5: 145 answerable and 25 unanswerable questions.
- 87 candidates (7 controls and 80 pathfinders), none skipped.

**Code.** The sweep ran at commit `5885942b`: the `dcb5f527` implementation
plus the pre-freeze audit fixes (`../audit/AUDIT.md`).

**Procedure.** The rules of `docs/experiment-005e.md` were applied
mechanically by `scripts/select_candidates.py`. The full ranking is in
`development/selection.json`. No evaluation world existed at the time.

## Result

| Rule | Selected | Multi-hop path recall@8 | Overall @8 | Summed p50 explore+rank+select | BUDGET 512 mean lines |
|---|---|---|---|---|---|
| 1. Deterministic path | `graph-h2+hop+path` | 1.000 | 1.000 | 11.21 ms | 39.9 |
| 2. Semantic/hybrid path | `graph-h2+hash+path` | 1.000 | 1.000 | 11.59 ms | 39.9 |
| 3. Adaptive | `hybrid-graph-hash-h1+hop-bm25+adaptive` | 0.040 | 0.783 | 3.45 ms | 3.6 |

**Rule 3 is not admitted to 005E.4.** Its overall recall@8 is 0.217 below
rule 1's, which exceeds the 0.05 allowance. Its line count is lower (3.6
against 39.9), but both conditions are required.

## Ties, and what decided them

The depth-8 metric is at its ceiling for many path candidates on the
development worlds:
- **Rule 1.** 9 of 12 candidates have multi-hop 1.000 and overall 1.000:
  every graph-h2, graph-id-h2 and adjacency-h2 `+path` with ranker hop,
  bm25 or hop-bm25.
- **Rule 2.** 6 of 11 candidates tie.

Rule 4's next criterion, the summed p50 latency, therefore decided both
rules, by differences under 0.6 ms (11.21 / 11.50 / 11.54 … ms; 11.59 /
11.78 ms).

Latency is the only non-deterministic quantity in the report, so **a re-run
of the sweep could select a different member of the tied set**. The tied
candidates differ elsewhere: at depth 3, `graph-h2+bm25+path` reaches
multi-hop 1.000 where `graph-h2+hop+path` reaches 0.480. The rule was fixed
before the sweep and is applied as written. This is recorded as a weakness
of the rule: a depth-8 primary metric with no headroom.

`graph-h2+bm25+path` enters the evaluation anyway, as the H2 candidate.

Rule 3's choice was not a tie: 0.783 against 0.767 for the next candidates.

## The 005E.1 evaluation set (FINAL, 22 candidates)

The documented set is:
- the controls;
- the three selected candidates;
- for each selected pool, its `+hop+top`, `+bm25+top` and `+bm25+mmr`
  variants.

The following candidates are added because a preregistered comparison
needs them (none of them was chosen by looking at evaluation data):

| Added candidate | Needed for |
|---|---|
| `graph-h2+bm25+path` | H2 (`graph-h2+bm25+path` − `graph-h2+bm25+top`) |
| `adjacency-h2+hop+path`, `adjacency-h2+bm25+path` | Question 4: adjacency vs typed graph under identical ranking and selection |
| `graph-id-h2+hop+path` | Effect of source-independent identity on V3 under the rule-1 selection |
| `hybrid-graph-hash-h1+hop-bm25+top` | H4: the adaptive candidate against the same pool and ranker at fixed depth |
| `graph-h2+minilm+path` | H7 secondary: neural vs deterministic ranker inside path selection |

The full list:
- **Controls:** `sqlite-bm25`, `dense-hash`, `dense-minilm`,
  `dense-bge-small`, `adjacency-h2`, `graph-h2`, `hybrid-graph-hash-h1`.
- **Selected:** `graph-h2+hop+path`, `graph-h2+hash+path`,
  `hybrid-graph-hash-h1+hop-bm25+adaptive`.
- **Pool variants:** `graph-h2+hop+top`, `graph-h2+bm25+top`,
  `graph-h2+bm25+mmr`, `hybrid-graph-hash-h1+hop+top`,
  `hybrid-graph-hash-h1+bm25+top`, `hybrid-graph-hash-h1+bm25+mmr`.
- **Added:** `graph-h2+bm25+path`, `adjacency-h2+hop+path`,
  `adjacency-h2+bm25+path`, `graph-id-h2+hop+path`,
  `hybrid-graph-hash-h1+hop-bm25+top`, `graph-h2+minilm+path`.

## Development observations

These are exploratory and are **not** findings. They come from five
development worlds that were also used for selection.

- **Path selection is near ceiling.** Every graph or adjacency `+path`
  candidate reaches multi-hop recall 1.000 by depth 5 or 8, against 0.480
  for hop order (`graph-h2+hop+top`) at depth 8.
  - The lexical coverage term matches V3's templated question words
    ("controls", "lives") to the supporting lines' words. The result may
    therefore depend on the template benchmark (see 005D).
- **Adaptive selectors fail multi-hop questions.** Multi-hop recall@8 is
  ≤ 0.24 for every pool and ranker. The selector stops at the first line
  that adds no concept and no entity, which comes before the hop-2 line.
- **`hybrid-graph-hash-h1` cannot form connected paths.** Its pool has one
  hop, so its `+path` variants rank single lines by concept coverage.
- **The 256-path expansion cap binds rarely:**

  | Pool | Questions at the cap |
  |---|---|
  | graph-h2 | 2–7 of 145 |
  | adjacency-h2 | 14–17 of 145 |
