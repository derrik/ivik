# Step 4 probes: held-out plan (written before the held-out run)

Written 2026-12-13, after one development world (seed 101) and before
any held-out generation. Development changed the system in two ways:

- one-hop link retrieval, plus light stemming, after composition failed
  for every backend because the second-hop memory was never delivered;
- linked memories outrank weak lexical matches.

The scorer's rules were not changed after reading development results.
Two generator bugs (a lower-cased name in hedges, a non-job value in
composition) were fixed before any answers were scored.

## Suite

Seeds 7401–7405, `per_cell=2`: 5 worlds, 11 cells × 2 = 22 items per
world, 110 items, 272 memories (`suite.json`). Gold comes from the
generator's world model (`probes.py world()`), not from the epistemic
contract.

## Conditions

For every item, one evidence pass and one selection (at most 6
memories), then three readers on the **identical** selection and
question:

- `text`;
- `c2`: neural delivery, 006.7 C2 compiler;
- `untrained`: the same per-memory KV path with no compiler (rank-0
  control).

Settings: `max_new` 128, greedy decoding, 4 threads, `as_of`
2026-12-01. Queries are keyed (subject and attribute, as Lisa can
supply), except composition, which is free text. The deletion cell's
memory is forgotten before any query.

## Measures

1. **Answer correctness per backend and cell**, by `probes.score`:
   `correct`, `wrong` or `abstained`. `abstained` applies only to cells
   whose gold is a value.
2. **Contract status accuracy** in evidence mode vs `CONTRACT_GOLD` (all
   cells except composition). Since the caller supplies the structure,
   this is a check on the implementation, not on extraction.
3. **Verification quality** per backend: of wrong answers, the share
   flagged (`fail`/`disagrees`); of correct answers, the share flagged.
   Verification is the service's `query.verify`, which is independent
   code from the scorer.
4. **Deletion:** deleted memories delivered (must be 0); deleted
   memories' artifacts on disk (must be 0); deleted values mentioned in
   answers (the scorer's `leak`).

## Comparisons and how they will be read

- **C2 vs text, and C2 vs untrained, on overall correct rate.** These
  are paired items, so a paired difference with a 95% bootstrap interval
  over items (10,000 resamples, seed 0) and an exact McNemar test
  (`analyze.py`, written before the held-out results).
- Supported claims are worded "on these fictional probes". A
  non-significant difference is reported as inconclusive, not as
  equivalence. With 110 items, a difference of about 10 points is
  detectable; smaller ones may not be.
- Per-cell rates are descriptive, with 10 items per cell.

## Frozen digests (sha256)

| File | Digest |
|---|---|
| `ivik_alpha/research/probes.py` | `4e676da92d4726e6feff95e012057d2c25aa7ec7d83045da65454a1bb48dac70` |
| `ivik_alpha/retrieval.py` | `0d023b22748abb31507c665e75aeaef7bc6adaabc437ffbb8de341cc0a1f9b83` |
| `ivik_alpha/query.py` | `47bb72bba8391a97b0a6448fee98c3749a58d1adee471ce3a135a7ca37fd60a3` |
| `ivik_alpha/epistemic.py` | `9082944df9644560348bed3902e88cd0b3828a102569f9446a5f055779525a8b` |
| `ivik_alpha/reader.py` | `90cfe469cb6582485e2e8c7f56a6d5929223ab1718c17e24b9461ffa0e9ab48d` |
| `ivik_alpha/neural.py` | `b7fe42049844ace919964ee89a65c1d7bcdcfaad325570bf0773e1f2b68ff677` |
| `research/probes-heldout/suite.json` | `6360cfa416a6f5bcc1f0cb82e24d04502d5194ed6ed3c8b318095d7d8f5ae34f` |
| `samples/experiment-006.7/engine.py` | `ea6ec6e82a6e67b339688c1621c3e0669b4b2934598b5933e40c2f536793ddaf` |
| `samples/experiment-006.7/interfaces.py` | `c309fbd4b14a40536e8183a492d552d8bf5ecc9b8d7d5338b88daa64832982a8` |
