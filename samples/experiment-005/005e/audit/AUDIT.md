# Experiment 005E — pre-freeze audit

**Scope.** The audit covers the Pathfinder implementation at `dcb5f527`:
- `ivik/pathfinder/*`;
- `ivik/candidates/identity.py`;
- `ivik/evaluation/oracle.py`;
- the `run-retrieval` and worker wiring.

It was done before the development sweep and before any freeze. The fixes
and their tests are committed together with this file.

**Status of the evidence.** Every probe in this file is a functional check
on a hand-written fixture (`fixtures.json`, `scripts/probes.py`). None is a
scientific measurement. The outputs are in `probes-before-fix.txt` (the
pre-audit tree) and `probes-after-fix.txt`.

## Summary

| # | Area | Finding | Action |
|---|---|---|---|
| 1 | Duplicate handling | The same sentence restated in a later document was dropped as a duplicate of the earlier one, which kept the stale copy | **fixed** |
| 2 | Temporal filtering | adjacency, explore-hash and hybrid pools contained lines dated after `as_of` inside earlier documents | **fixed** (pool rule) |
| 3 | Adaptive stopping | Lines never considered after a low-marginal-value stop were reported as budget rejections | **fixed** |
| 4 | Token-budget oracle | Only a line-count oracle existed | **added** |
| 5 | Latency attribution | `select_ms` summed all 11 selections of a question | per-selection latency **added**; `select` unchanged |
| 6 | Lifecycle documentation | Said a `From year 3` line must supersede at `--as-of 2` | **corrected** |
| 7 | Token budgets: controls vs pathfinders | The two budget semantics differ | documented; analysis caveat |
| 8 | Path selection | Path length is capped at the pool's hop count; h1 pools give one-line "paths" | documented (specified design) |
| 9 | Expansion limit | Enforced; cap 256 counts every generated path | binding rate measured in the development sweep |
| 10 | Source-independent identity | Works on fixtures (hub deletion, ambiguous alias) | none |
| 11 | Evaluator isolation | Answer keys never reach the worker; the oracle trusts the worker-reported pool | none (diagnostic only) |

**No effect on V3.** The fixes change no V3 output (`v3-output-identity.json`).
On development seeds 1–5, all 1,015 ranked lists and all 119
DEPTH/BUDGET/ORACLE lines are identical before and after the fixes, for
seven pathfinders covering every pool family and selector. V3 pools contain
no duplicate lines and no lines dated later than their document. The fixes
matter for the lifecycle study (005E.3) and for any later corpus that
restates facts.

## 1. Duplicate evidence

`ExplorerPool.explore` dropped any line whose token list equalled an earlier
pool line's. In an A→B→A history the year-3 restatement "Ann Lee lives in
Port Zed on the planet Kor." equals the year-1 line, so the pool kept the
year-1 copy and dropped the year-3 one. With "In year 2, Ann Lee moved from
Port Zed to Port Ash." also present, the package then supports the stale
conclusion (Port Ash). `FactIndex` counts only the latest assertion of a
mutable relation as support, so the path also became unrecoverable for the
oracle.

**Fix.** The duplicate key is now *(document year, token list)*. A sentence
restated in a later document is a later assertion, not redundancy.
Same-year duplicates are still dropped and counted (tests:
`tests/unit/test_pathfinder_audit.py::RestatementIsNotDuplicate`).

## 2. Lines dated after `as_of` inside permitted documents

The graph explorers already ignore a `From year Y, …` line before year Y.
The adjacency and explore-hash explorers, and the hash entry of the hybrid
explorer, return it at document level. The Experiment 005 audit recorded
this as a limitation of line retrievers and did not change those explorers.
The probes show it entering pathfinder pools: at `--as-of 2`, the line
"From year 3, Port Zed is controlled by the Blue Guild." was in the
adjacency, explore-hash and hybrid pools.

**Fix, in the pathfinder pool and not in the explorers** (which must stay
unchanged): a line whose own `From year Y, ` or `In year Y, ` prefix is after
`as_of` is dropped and counted in `future_dated` (trace, trailer, report
row). The hop-ordered controls are unchanged.

Superseded lines remain in the adjacency and hash pools: they are
legitimate historical evidence. Whether relevance ranking surfaces them
ahead of current evidence is measured in 005E.3.

## 3. Adaptive stopping and budget rejections

`Selection.rejected_budget` was `pool − selected`. For the adaptive
selector this counted every line after a low-marginal-value stop as a
budget rejection. On fixture P, `graph-h2+bm25+adaptive --depth 50` reported
`rejected_budget=5` although neither budget bound.

**Fix.** Budget rejections are now the lines skipped for the token budget
plus the lines left once the line budget was reached. Lines after an
adaptive stop are counted in a new `stopped_early` field (trace, trailer and
per-budget in report rows). `rejected_tokens` gives the token skips
separately. The same probe now reports `rejected_budget=0` and
`stopped_early=5`. For every selector, selected + rejected_budget +
stopped_early = pool.

The implementation test `test_budgets_and_trace` asserted the old identity
(selected + rejected_budget = pool) for all four selectors, including
adaptive. It now asserts the corrected partition. AC4 states the identity
only for `top`, and it still holds there.

**Design observation, not changed.** The adaptive selector stops at the
*first* ranked line that adds no concept and no entity; it does not skip
that line. On fixture P with bm25 it selects one line ("Ann Lee lives in
Port Zed …") and stops before the hop-2 control line. This is the specified
rule, and its effect is measured.

## 4. Token-budget oracle (added)

The existing oracle answers "could a complete supporting path be selected
from the pool within k lines?" Its token counterpart is now computed in the
controller:
- `oracle.minimum_hitting_tokens` gives the fewest whitespace words of a
  pool line set meeting every hop, by exact enumeration, like the line
  oracle.
- `token_feasible` and `token_failure_class` apply that minimum at a token
  budget.

The token cost of a line is its whitespace word count, the selectors'
measure, taken from the controller's own copy of the corpus.

`run-retrieval` prints, after the ORACLE lines, one line per token budget:

```
TOKEN-ORACLE <c> b=<b> observed=<x> oracle=<x> gap=<x> discovery=<n> traversal=<n> budget=<n> selection=<n>
```

Here `observed` equals the BUDGET `path_recall`. The report also gains:
- per candidate: `token_oracle`;
- per question row: `failure_tokens`, `oracle_minimum_lines`,
  `oracle_minimum_tokens` and `oracle_hops_in_pool`.

These are added outputs; existing lines and keys are unchanged.

## 5. Latency attribution

In `search_multi`, `latency_ms.select` covered all 11 selections (6 line
budgets and 5 token budgets) made from one exploration, so it is not the
cost of one selection. That field is kept, and
`latency_ms.select_by_selection` (`d8`, `b256`, …) now gives each one. The
analysis reports explore, rank and the `d8` selection separately.

Search-corpus `LATENCY` already times a single selection.

## 6. Documentation

`docs/experiment-005e.md` (005E.3) said a line "From year 3, Port Zed is
controlled by the Blue Guild." must supersede the earlier controller at
`--as-of 2`. That contradicts the line's own date and AC6. It now says the
line must not apply at `--as-of 2` and must supersede at `--as-of 3`.

## 7. Token budgets are not the same operation for controls and pathfinders

For non-pathfinder candidates, BUDGET b is the longest *contiguous prefix*
of the depth-32 ranked list that fits b words. It stops at the first line
that does not fit and can never exceed 32 lines. For pathfinders, BUDGET b
is a selection with T = b and no line limit, which *skips* a line that does
not fit and continues.

Two consequences:
- Pathfinders can use slightly more of a token budget than a control with
  the same ranking.
- At b = 512, roughly 50–60 V3 lines, controls are capped at 32 lines.

Even `graph-h2+hop+top` versus `graph-h2` differ at token budgets for this
reason, although their line orders are identical. **Token-budget contrasts
between a pathfinder and a non-pathfinder are therefore reported as
descriptive only.** Pathfinder-versus-pathfinder token contrasts share the
semantics.

## 8. Path selection

Reviewed against R4:
- **Paths are connected.** Each next line mentions an entity of the
  previous line.
- **Lines are distinct** (`i not in path`), so cyclic graphs terminate.
- **Paths start at a query entity.**
- **Both budgets are checked before a path is added,** and the fill phase
  uses the same budget object.
- **Original pool lines and refs are returned.**

Properties to keep in mind when reading results:
- **Path length.** At most the pool's hop count: graph-h2 and adjacency-h2
  allow two-line paths, which is enough for V3's two-hop questions. For
  `hybrid-graph-hash-h1` every "path" is a single line, so its `+path`
  variants are concept-coverage orderings, not connected paths.
- **Path order.** Ordered by covered query concepts first, then shorter
  length, then summed score. Coverage is lexical (exact token or 4-character
  prefix).
- **Temporal validity.** It comes from the pool. Consecutive lines are not
  checked against each other.

## 9. Expansion limit

`--max-expansions` (default 256) counts every generated path, including the
length-1 starts. Generation stops when the count is reached, and
extensions are generated beam path by beam path in rank order. When the
cap binds, the extensions of the lower beam paths are lost first.
`search_multi` now returns the number of generated paths (`paths` in the
report row). The binding rate on development worlds is reported in
`../005e1/selection.md`.

## 10. Source-independent identity (`graph-id-hN`)

Probe results:
- **Hub deletion** (Port Zed's own document absent; the faction's control
  list and the residence line remain):
  - `graph-h2+bm25+path` returns no control line.
  - `graph-id-h2+bm25+path` returns the residence line and "Settlements
    controlled by the Red Guild: Port Zed." (`IDENTITY … assertion_only=1`).
- **Ambiguous alias** (two entities claim "AL"): no hits and
  `ambiguous=["AL"]`. AL resolves to no entity.

Limitations:
- Identity comes only from the capitalised entity slots of the template
  relationship patterns, plus headings and aliases.
- Nothing merges two surface forms of one entity, except declared aliases.

## 11. Evaluator isolation

Verified:
- **The worker gets only the candidate package.** The worker copy contains
  `candidates/`, `pathfinder/` and, for model rankers, `retrieval/`, but not
  `evaluation/`, `validation/` or `benchmark/`.
- **`pathfinder/` imports nothing outside `ivik.candidates`.**
- **Only public inputs cross the boundary.** `search_multi` sends the query
  text, `as_of` and the budgets.
- **The oracle runs only in the controller,** after the worker has replied.

**Caveat.** The oracle uses the pool refs the worker reports. A dishonest
candidate could inflate its *own* oracle ceiling, but not its observed
recall, which the controller scores from the selected refs. The oracle is a
diagnostic and never decides a comparison.
