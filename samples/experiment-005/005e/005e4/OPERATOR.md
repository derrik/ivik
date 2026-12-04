# 005E.4 frontier tournament: status and operator commands

## Status: blocked (environmental). Not executed.

**Frozen and preregistered** (`../PREREGISTRATION.md`):
- `config-one-shot.json`, with six arms and a cap of $0.90 per world;
- `config-iterative.json`, with `llm-sqlite-fts` (accurate description) and
  a cap of $0.30 per world.

**What happened in the preflight** (`preflight/`, `budget.json`). The paid
preflight on development seed 1 ran on 2026-12-04:
- The full-corpus arm completed: 29 calls, $0.424902.
- From the 5th MiniLM call on, every call returned HTTP 400.
- A diagnostic run (`preflight/diagnostic-dense-minilm.log`, `fr-0004`)
  recorded the provider's message after the error-reporting change:
  `invalid_request_error: Your credit balance is too low to access the
  Anthropic API.`
- **Preflight spend: $0.431412.** Rejected calls are not billed.
- The harness charges each failed call its worst-case reservation, so the
  later preflight arms were recorded as `budget_exceeded`.

**Consequence.** No evaluation world has been drawn, and no 005E.4
measurement exists. Execution needs credit on the account. Restoring it is
the account owner's decision and was not attempted here.

## Commands, once credit is restored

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
