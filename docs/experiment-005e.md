# Experiment 005E — Pathfinder: protocols and operator instructions

**Status: nothing here has been executed.** The preregistration below is a
draft. See `samples/experiment-005/005e/README.md`.

005E asks whether local selection of connected evidence delivers more complete
and cheaper evidence packages than hop-ordered traversal. Hypotheses H1–H7 are
those of the mission statement; all are falsifiable and no outcome is required.
Component definitions are in the README ("Pathfinders").

## Fixed parameters and limits

- MMR weights (0.7/0.3), beam width 8, path expansions 256, BM25 k1/b and the
  `hop-bm25` mix are constants. Development "tuning" means choosing among
  components, on development worlds only.
- `run-retrieval` has no `--max-expansions` option; it uses 256. A path holds
  at most as many lines as the pool has hops.
- Selection stops are heuristics; none shows that a question is answerable.
- Graph pools rebuild their graph at every query. They are **not**
  materialized incremental indexes, and no materialized index exists.
- `minilm` needs artifacts: `python3 ivik.py fetch-model --model minilm`
  (and `torch`). Without them those candidates print `SKIPPED`; record that as
  a blocker, do not substitute another model.

Run everything from the repository root on the research machine (Weaver):

```bash
export IVIK_HOME="$PWD/.ivik_home" IVIK_EMBED_DEVICE=cpu
export OUT=samples/experiment-005/005e
mkdir -p $OUT/005e1 $OUT/005e2 $OUT/005e3 $OUT/005e4
python3 ivik.py fetch-model --model minilm
python3 ivik.py list-retrievers --components
```

## 005E.1 — Evidence composition tournament

### Development sweep (seeds 1–5)

Pools are shared across rankers and selectors, so differences between them are
ranking/selection effects. `+hop+top` reproduces the original hop ordering.

```bash
CONTROLS=sqlite-bm25,dense-hash,dense-minilm,dense-bge-small,adjacency-h2,graph-h2,hybrid-graph-hash-h1
GRID=$(for p in graph-h2 adjacency-h2 graph-id-h2 hybrid-graph-hash-h1; do
  for r in hop bm25 hash minilm hop-bm25; do
    for s in top mmr path adaptive; do echo "$p+$r+$s"; done; done; done | paste -sd, -)
python3 ivik.py run-retrieval --seeds 1,2,3,4,5 --candidates "$CONTROLS,$GRID" \
  --depths 1,3,5,8,16,32 --token-budgets 32,64,128,256,512 \
  | tee $OUT/005e1/development.log
cp "$(awk '/^REPORT /{print $2}' $OUT/005e1/development.log)" $OUT/005e1/development-report.json
```

(`dense-bge-small` needs `fetch-model --model bge-small`; otherwise it is
skipped.) Without `minilm` the grid takes roughly five minutes on one core.

### Candidate-selection rule

Applied to the development report only, before any evaluation world exists:

1. **Strongest deterministic path-selection architecture:** among `+path`
   candidates with ranker `hop`, `bm25` or `hop-bm25`, the highest multi-hop
   complete-path recall at depth 8.
2. **Strongest semantic or hybrid path-selection architecture:** the same
   among `+path` candidates with ranker `hash` or `minilm`, or pool
   `hybrid-graph-hash-h1`.
3. **Adaptive candidate:** the `+adaptive` candidate with the highest overall
   path recall at depth 8. It enters 005E.4 only if that is no more than 0.05
   below the candidate of rule 1 and its `BUDGET ... tokens=512` `mean_lines`
   is lower than that candidate's.
4. Ties: higher overall path recall at depth 8, then lower summed p50
   explore+rank+select latency, then no neural model, then name order.

Write the choice and the numbers behind it to `$OUT/005e1/selection.md`.

### Freeze, then at least 20 fresh worlds

`FINAL` is the controls, the three selected candidates, and for each selected
pool its `+hop+top`, `+bm25+top` and `+bm25+mmr` variants (no duplicates).

```bash
python3 ivik.py freeze-retrieval --out $OUT/005e1/config.json --candidates "$FINAL" \
  --depths 1,3,5,8,16,32 --token-budgets 32,64,128,256,512
git add $OUT/005e1 && git commit -m "005E.1: freeze and preregistration"
python3 ivik.py run-retrieval --config $OUT/005e1/config.json --fresh-worlds 20 \
  | tee $OUT/005e1/evaluation.log
cp "$(awk '/^REPORT /{print $2}' $OUT/005e1/evaluation.log)" $OUT/005e1/evaluation-report.json
```

### Outcomes

- **Primary:** multi-hop complete-path recall at depth 8.
- **Secondary:** overall path recall; multi-hop at other budgets; precision;
  duplicates (redundancy); minimum budget recovering complete evidence;
  oracle ceiling and observed–oracle gap with failure classes; latency and
  storage; behaviour on unanswerable questions.

From the report: `candidates.<c>.per_category` (per category),
`paired.comparisons` (paired world-cluster bootstrap 95% intervals),
`worlds[].candidates` (question rows, ranked lists, `pathfinder.failure`).
The `ORACLE` and `PATHFIND` log lines give the ceilings and stage latencies.
For answerable pathfinder questions the minimum recovering budget is the
smallest evaluated depth whose `pathfinder.failure` entry is null. Question
rows keep the ranked list of the largest depth only. The report does not measure memory; record peak
resident size with `/usr/bin/time -v` on single-candidate runs. No analysis
script beyond these outputs is provided yet.

## 005E.2 — Scaling tournament

Representatives, frozen from the 005E.1 selection: `sqlite-bm25`,
`dense-minilm`, `graph-h2`, `adjacency-h2` and the selected path candidates.
Depths and token budgets are the same at every size; at least 20 fresh worlds
per size. Mutations stay at 4.

```bash
REPS="sqlite-bm25,dense-minilm,graph-h2,adjacency-h2,<selected path candidates>"
for size in 5 10 20; do
  python3 ivik.py freeze-retrieval --out $OUT/005e2/config-size$size.json --size $size \
    --candidates "$REPS" --depths 1,3,5,8,16,32 --token-budgets 32,64,128,256,512
done
git add $OUT/005e2 && git commit -m "005E.2: freeze"
for size in 5 10 20; do
  /usr/bin/time -v python3 ivik.py run-retrieval --config $OUT/005e2/config-size$size.json \
    --fresh-worlds 20 > $OUT/005e2/size$size.log 2> $OUT/005e2/size$size.time
done
```

Stress conditions, reported separately and only if feasible:

```bash
for size in 50 100; do
  python3 ivik.py freeze-retrieval --out $OUT/005e2/stress-size$size.json --size $size \
    --candidates "$REPS" --depths 1,3,5,8,16,32 --token-budgets 32,64,128,256,512
  python3 ivik.py run-retrieval --config $OUT/005e2/stress-size$size.json \
    --fresh-worlds 5 > $OUT/005e2/stress-size$size.log
done
```

Large worlds may exceed the worker's 30 s reply timeout or 1 MiB message
limit. Report such a failure as a blocker; do not drop worlds silently.

Record from `worlds[].corpus_stats`: documents, lines, tokens, entities,
relationships, mean neighbourhood, density; from `COST`: ingestion, cold/warm
query latency, storage. Report retrieval quality and computational cost as
separate questions. **Relationship density** independent of size is not
covered: the generator has no density control, and `--mutations` is not one.
It needs a separately identified benchmark condition.

## 005E.3 — Knowledge lifecycle

Single-event check with fresh-rebuild verification:

```bash
for seed in 1 2 3 4 5; do for event in 1 2 3 4; do
  python3 ivik.py run-lifecycle --seed $seed --event $event \
    --candidates "graph-h2+hop+top,graph-h2+bm25+path,graph-id-h2+bm25+path,adjacency-h2+hash+mmr"
done; done | tee $OUT/005e3/single-event.log
```

Scenario study: the unchanged 005B harness accepts pathfinder names and, after
every step, compares the incremental worker with a fresh rebuild (`rebld`).

```bash
LC="graph-h2,adjacency-h2,graph-h2+bm25+path,graph-id-h2+hop+top,graph-id-h2+bm25+path,<other selected>"
SEEDS=$(python3 -c "import secrets; print(','.join(str(secrets.randbelow(2**31)) for _ in range(10)))")
echo "$SEEDS" > $OUT/005e3/seeds.txt
python3 samples/experiment-005/005b/scripts/lifecycle.py $OUT/005e3/evaluation "$SEEDS" "$LC"
python3 samples/experiment-005/005b/scripts/summarize.py $OUT/005e3/evaluation \
  > $OUT/005e3/summary.txt
```

| Scenario | 005B step(s) |
|---|---|
| Relationship reactivation (A→B→A) | `move-2` |
| Supersession and historical queries | `move-1`, `*-hist` probes |
| Explicit deletion | `delete-move-*` |
| Multiple supporting sources | `sources-add`, `sources-drop-*` |
| Hub-document deletion | `hub-delete` |
| Alias introduction | `alias` |
| Contradictory evidence | `contradiction` |
| Unrelated knowledge preservation | unrelated probes at every step |

Not covered by the harness:

- **Alias ambiguity:** two entities claiming one alias.
- **Additive relationships** between existing entities (e.g. a second
  `member of`).
- **Dated statements** inside an otherwise permitted document.

Check each with a small fixture corpus and
`search-corpus --trace`, once per candidate, with `--as-of` before and after
the date: a line `From year 3, Port Zed is controlled by the Blue Guild.` must
not appear (nor change the controller) at `--as-of 2`, and must supersede the
earlier controller at `--as-of 3`. (Corrected in the pre-freeze audit: an
earlier draft said it must supersede at `--as-of 2`, which contradicts its own
date and AC6.) Archive corpus, commands and
output. Report stale conclusions introduced by path ranking, and whether
source-independent identity keeps still-supported paths after `hub-delete`
(compare `graph-h2+...` with `graph-id-h2+...` under the same ranker and
selector). The harness's `@all` column is not an unlimited-pool measure for
`adaptive` candidates, which stop early.

## 005E.4 — Frontier tournament (paid; operator only)

Never run this automatically or from an implementation environment. Model
`claude-sonnet-4-6`, `--response-format json-schema`, strict atomic scoring,
identical settings in every arm. Report non-atomic answers separately without
rescoring.

| Arm | Candidate | Mode |
|---|---|---|
| Full corpus | `llm-corpus` | one-shot |
| MiniLM | `llm-dense-minilm` | one-shot |
| Original graph | `llm-graph-h2` | one-shot |
| Original adjacency | `llm-adjacency-h2` | one-shot |
| Accurate iterative FTS | `llm-sqlite-fts` | iterative, accurate |
| Deterministic path | `llm-<rule 1>` | one-shot |
| Semantic/hybrid path | `llm-<rule 2>` | one-shot |
| Adaptive (if rule 3 admits it) | `llm-<rule 3>` | one-shot |

Pathfinders are one-shot only: one frontier call per question.

### Budget estimate (under $10)

From 005C's measured cost per world (29 questions), at $3 / $15 per million
input/output tokens (confirm current prices first): full corpus ≈ $0.41, each
depth-8 one-shot arm ≈ $0.055 (six arms ≈ $0.33), iterative FTS ≈ $0.21; about
$0.95 per world. Seven worlds ≈ $6.65, preflight on one development world
≈ $0.95: **expected total ≈ $7.60**. The per-run caps below bound the spend at
7 × (0.90 + 0.30) + 1.20 = **$9.60**. A cap that is hit records
`budget_exceeded`, which counts as incorrect; report it.

### Freeze, preflight, execute

```bash
export IVIK_LLM_API_KEY=...        # never commit it
D=$OUT/005e4
ONE=llm-corpus,llm-dense-minilm,llm-graph-h2,llm-adjacency-h2,llm-<rule1>,llm-<rule2>,llm-<rule3>
common="--provider anthropic-messages --model claude-sonnet-4-6 --temperature 0 \
  --response-format json-schema --retrieval-depth 8 --max-output-tokens 256 \
  --input-price-per-mtok 3 --output-price-per-mtok 15"
python3 ivik.py freeze-frontier --out $D/config-one-shot.json $common \
  --candidates $ONE --max-cost-usd 0.90
python3 ivik.py freeze-frontier --out $D/config-iterative.json $common \
  --candidates llm-sqlite-fts --retrieval-mode iterative \
  --search-description accurate --max-tool-calls 3 --max-cost-usd 0.30

# Free pipeline check with the mock provider
python3 ivik.py run-frontier --seed 1 --response-format json-schema --candidates $ONE

# Paid preflight, development world
for c in one-shot iterative; do
  python3 ivik.py run-frontier --config $D/config-$c.json --seed 1 --live
done

# Commit configurations and preregistration, THEN draw seven matched worlds
git add $D && git commit -m "005E.4: freeze and preregistration"
python3 -c "import random; r=random.SystemRandom(); print('\n'.join(str(r.randrange(1, 2**61)) for _ in range(7)))" > $D/seeds.txt
for seed in $(cat $D/seeds.txt); do for c in one-shot iterative; do
  python3 ivik.py run-frontier --config $D/config-$c.json --seed $seed --live
done; done | tee $D/execution.log

# Offline verification
for run in $(awk '/^FRONTIER /{print $2}' $D/execution.log); do
  python3 ivik.py replay-frontier --run $run | tail -1
done
```

`--fresh-worlds` is not used because the two configurations must see the same
worlds; the runs are therefore labelled `role=development`, as in 005C. State
this deviation. Copy the `$IVIK_HOME/frontier/fr-*` directories into `$D/runs`
and check that no credential is in them.

Measure: factual accuracy, overall accuracy, multi-hop accuracy, abstention,
unsupported answers, complete-path recall, input/output tokens, frontier
calls, latency distributions and cost (all from `records.jsonl` and
`result.json`).

## Preregistration draft (not yet registered)

Complete the placeholders, commit before drawing any evaluation world, and do
not edit afterwards.

- **Candidates:** `<from the selection rule>`; configurations and sha256:
  `<...>`.
- **Worlds:** 005E.1: 20 fresh (size 5, mutations 4, 5 per category); 005E.2:
  20 per size 5/10/20; 005E.3: 10; 005E.4: 7.
- **Primary outcome (005E.1):** multi-hop complete-path recall at depth 8.
- **Primary comparisons**, paired by world, 95% bootstrap interval over
  worlds:
  1. H1: `graph-h2+bm25+top` − `graph-h2+hop+top`.
  2. H2: `graph-h2+bm25+path` − `graph-h2+bm25+top`.
  3. H3: `graph-h2+bm25+mmr` − `graph-h2+bm25+top`.
  4. H7: rule-1 candidate − `dense-minilm`.
- **Secondary:** H4 (adaptive versus fixed depth, accuracy and lines/tokens),
  H5 (change in connected-minus-dense difference from size 5 to 20), H6
  (`graph-id` versus `graph` after `hub-delete`), all other 005E.1 metrics.
- **005E.4 primary outcome:** overall correctness including abstention;
  comparisons: each new arm versus `llm-graph-h2` and versus `llm-corpus`.
- **Decision language:** an interval excluding zero is reported as a
  difference; otherwise "no difference detected", never "equivalent". No
  multiplicity correction; state this.
- **Exclusions:** none. Failures count as incorrect; reruns and deviations are
  documented with the original output.
- **Exploratory** analyses are labelled and kept apart from the above.

## Questions for the final analysis

How much unlimited-depth recall survives composition; paths versus individual
ranking; whether diversity recovers facts; adjacency versus typed graph under
equal selection; connectivity versus corpus size; hub deletion; distance to
the oracle; full-corpus accuracy at lower token cost; abstention under
adaptive packages; the simplest architecture on the accuracy–cost–latency
Pareto frontier.
