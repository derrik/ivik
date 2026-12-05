# Experiment 005D - The Chronicle: V4-narrative operator protocol

**Status: nothing here has been executed as a study.** V4-narrative results
are a separate track and are never pooled with V3 results.

## Design

| condition | corpus    | questions                     |
|-----------|-----------|-------------------------------|
| control   | template  | version 3                     |
| A         | template  | natural paraphrases           |
| B         | narrative | version 3 (as control)        |
| C         | narrative | natural paraphrases (as A)    |
| v4        | narrative | version 4, natural            |

`control`, `A`, `B` and `C` form a 2x2 factorial over one world per seed.
`private/mapping.json` pairs their question ids and is not to be edited.
Per candidate and depth, with `path_recall` per condition:

- `question = A - control`
- `extraction = B - control`
- `combined = C - control`
- `interaction = C - A - B + control`

`v4` is not part of the factorial and has per-category `CATEGORY` lines.
`none` and `partial` split the incomplete questions. Nothing attributes
failures to finer stages (entity resolution, traversal, reasoning).

## Protocol

Run from the repository root.

1. Fix seeds, settings, candidates and depths before looking at any result.
2. Build one study per seed into an empty directory and keep the output:

```bash
export IVIK_HOME="$PWD/.ivik_home"
python3 ivik.py generate-benchmark --paired --seed 1 --out studies/seed-1 \
  | tee studies/seed-1.build.log
```

3. Check reproducibility by rebuilding elsewhere; `CONDITION` lines must match.
4. Measure, without changing candidates between seeds:

```bash
python3 ivik.py run-retrieval --study studies/seed-1 \
  --candidates sqlite-fts,sqlite-bm25 --depths 1,3,5,8,16 \
  | tee studies/seed-1.run.log
```

5. Archive the study directory, both logs and `report.json`. Keep `private/`
   away from anything a candidate or model can read.

Use development seeds for any tuning and fresh seeds for evaluation. The
commands do not enforce this.

## Reading the numbers

- **Narrative publication dates limit B and C.** The version-3 questions keep
  their `as_of`, but the narrative corpus publishes some facts only in later
  documents. Those hops cannot be covered at any depth, because only
  documents with `Year <= as_of` count. In a development check (seeds 1-39,
  sizes 2-7, default narrative levels) this affected 138 of 929 answerable B
  questions (15%), and none in control, A or v4. `extraction`, `combined` and
  `interaction` therefore mix retrieval difficulty with information not yet
  published. Do not report them as pure extraction effects. C has the same
  questions' limit as B.
- `sqlite-fts` matches the literal query phrase, so full questions usually
  retrieve nothing; zero recall there is expected.
- A control or A hop is covered by any one template line asserting it; a B,
  C or v4 hop needs every line of one support group.
- Pathfinders are given each depth as their line budget, so their selection at
  `k` need not be a prefix of the one at a larger depth. The report's `ranked`
  list is the selection at the largest depth.
- Template documents are renamed `doc-NNNN.md` in a study (their usual names
  are entity ids), so the control corpus hash differs from `render-corpus`.
