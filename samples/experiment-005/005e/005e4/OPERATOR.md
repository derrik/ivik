# 005E.4 frontier tournament: status and operator commands

## Status: executed 2026-12-05 (see `REPORT.md`)

The first paid preflight (2026-12-04, `fr-0002`..`fr-0004`) found the
account's credit exhausted ($0.431412 spent). After credit was restored:
- a second preflight ran on development seed 1 (`fr-0005`, `fr-0006`,
  $0.476145; committed in `a2a3663f`);
- seven worlds were drawn (`seeds.json`);
- `execute.py` ran 14 runs (`fr-0007`..`fr-0020`).

**Total spend: $7.089858** of the $10 ceiling. All verification checks
pass (`verification.json`). The original blocked-status text is in git
history (`a0df9007`).

## Commands (as executed)

Run from the repository root on Weaver. Never commit the key.

```bash
. samples/experiment-005/005e/005e1/scripts/environment.sh   # IVIK_HOME, IVIK_MODEL_DIR, PY
export IVIK_LLM_API_KEY=...                                   # via the usual broker environment
D=$OUT/005e4

# 1. Re-check that the frozen configurations still match the code (no ivik/ change since 62948c1a)
python3 -c "import json,sys; sys.path.insert(0,'.'); from ivik.runner.measurement import source_hashes; \
print(all(json.load(open('$D/config-%s.json' % c))['source_hashes'] == source_hashes() for c in ('one-shot','iterative')))"

# 2. Optional second preflight on development seed 1 (about $0.70), archived beside the first
for c in one-shot iterative; do
  $PY ivik.py run-frontier --config $D/config-$c.json --seed 1 --live | tee $D/preflight/preflight2-$c.log
done
# Update budget.json spent_preflight_usd with the realised cost before step 3.

# 3. Draw the seven matched worlds (refuses to overwrite seeds.json)
python3 $D/scripts/draw_seeds.py $D 7

# 4. Execute: 7 worlds x 2 configurations, order shuffled per world; refuses a
#    run whose cap would cross the $10 ceiling (preflight included)
PY=$PY python3 $D/scripts/execute.py $D $IVIK_HOME

# 5. Verify offline, analyse, archive
python3 $D/scripts/archive.py $D $IVIK_HOME
$PY $D/scripts/analyze.py $D $IVIK_HOME
python3 $D/scripts/archive.py $D $IVIK_HOME --manifest-only
```

**Budget bound.**
- The caps bound execution at 7 × ($0.90 + $0.30) = $8.40.
- With the realised preflight of $0.43, the total is at most $8.83. A
  second preflight would add about $0.70.
- **Expected cost:** about $0.97 per world (005C costs for these arm types:
  corpus $0.42, five one-shot arms at depth 8 about $0.06 each, iterative FTS
  about $0.21), so about $6.80 in total.

## Analysis kit

The scripts are adapted from 005C's executed and verified scripts:
- `draw_seeds.py`;
- `execute.py`;
- `archive.py`;
- `analyze.py`, with 005E.4 arms and the preregistered contrasts.

Only the arm lists, contrast labels, trace picks and budget key changed.
**`analyze.py` has not run on 005E.4 data**, because none exists. Check its
output against `replay-frontier` when it first runs.
