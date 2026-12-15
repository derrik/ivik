# Alpha.1 step 5: fresh held-out suite (preregistration)

Status: **frozen, 2026-12-14, before any held-out answer was
generated.** The candidates were selected by the rule in
`../probes-heldout/ABLATE-PLAN.md` (see `../probes-heldout/ABLATE.md`).
The work is uncommitted, so the frozen code is identified by sha256
below. Only `suite.json` has been generated on the held-out seeds; no
reader has run on them.

Frozen (sha256):

```
a965ec320be36864508da508ebd46a7b9ce18f76c7e278dc928e34f10c2511fe  research/probes-alpha1/suite.json
758ace0371709fd675933d72200595a676f6d3c532f7133883db9d8d803a2dd3  research/scorer2.py (v2.2)
5bf160e26d31f57570abe29b70bb09d00b2ead713a0323353b40d85bcd0c3797  query.py (verification v2.1)
bb0314ef18029883a0bb98b4f3bc24fe18c7e4ca926e7eafe129c23feee2ad08  epistemic.py
8f8f909fb891ce4725944604e76069627f993a7734261a576e6becabd940058a  reader.py
6bb19489a348424c4a8481b53749de991928b95712c019349c7b7c162a0c0823  neural.py
62fb9ae5d62cab11966443f1fd10cb190957ed840f04e76db2a091722c9607df  store.py
ba55aa4903899d7676a795715d68bb398224b18b374779a40c2070b2acc80bd3  ledger.py
b52a3e6e7c6f80f410f6f199656ce840fccf8a6b0e18d36cfb1e46c6f6145fc6  research/ablate.py
71e222948705130b50aa69fd8f0b2375c8ca1600678a883815fbd6ab98983eb1  research/ablate_report.py
ccdc6eebfca1b07dbaa64512586fb071bef806d8aafd8b4e67e53bd31c209814  research/probes2.py
850af10929a8f598d548be242642f8ce0431d202047d29b835e576ce33319313  research/probes-heldout/LABELS.md
```

## Suite

- Seeds 7501–7505, `per_cell` 2, 19 cells: 190 items
  (`probes2.py generate --seeds 7501-7505 --per-cell 2`).
- The 11 original cells, on fresh people.
- 8 harder cells: `aba`, `namesake`, `neighbour`, `paraphrase`,
  `direct_u`, `correction_u`, `conflict_u`, `deleted_u` (see the
  `probes2.py` docstring).
- Gold comes from the generator's world model.
- The generator was checked on development seed 901 only.

## Conditions

All conditions get the same evidence, selection and question per item.

| condition | reader configuration | backends |
|---|---|---|
| `base` | Alpha.0 reader (as the step-4 run) | text, c2, untrained |
| `ledger_v+rules` (candidate 1) | value ledger plus terse rules in the live prompt | text, c2, untrained |
| `ledger_r` (candidate 2) | roles-only ledger in the live prompt | text, c2, untrained |

The run is `ablate.py --fresh-stores --arms base,ledger_v+rules,ledger_r
--backends text,c2,untrained`: 190 × 9 = 1,710 answers.

Greedy decoding, `max_new` 128, 4 threads, `as_of` 2026-12-01. The
service code as frozen above, including the Alpha.1 recency and rendering
fixes, applies to every condition.

## Measures

1. **Correct / wrong / abstained** per condition, backend and cell,
   scored by the frozen scorer v2.2, plus the strict conflict measure
   (`conflict_correct_unsurfaced`, `LABELS.md`).
2. **Paired comparisons** (exact McNemar, and a paired bootstrap of the
   difference over items):
   - candidate vs base, per backend (primary: c2; then text);
   - c2 vs untrained under the same configuration, to test whether the
     compiler adds anything once the configuration is in place.
3. **Verification v2.1 (frozen).** Flags on non-correct answers and on correct
   answers, per condition and backend.
4. **Scorer and verification validity.** 25% of all answers are
   hand-labelled, stratified by condition and backend, drawn with seed
   20261215 before the labelling. They are labelled blind to condition,
   backend and scorer label, under `LABELS.md`. Agreement is reported.
   If scorer agreement is below 95% for any (condition, backend), the
   comparisons for it are reported on the hand-labelled subset only.
5. **Deletion.** Leaks: a forbidden value mentioned in an answer to a
   `deleted` or `deleted_u` item.

## Decision rules (fixed now)

- **Significance.** A difference counts as an effect only when the
  McNemar p is below 0.05, and the bootstrap 95% interval excludes 0.
  Otherwise it is reported as not distinguished, and is not taken as
  equivalence.
- **Recommendation.** A candidate is recommended as the service default
  only if both hold:
  - c2 or text improves by that standard;
  - neither backend gets significantly worse.
- **Per-cell results** are descriptive (2 items per cell per world, 10
  per cell).
