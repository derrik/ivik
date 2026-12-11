# 006.7 development log

## 2026-12-11

### Setup

Code was copied from 006.6 at `2065309a`, which includes the clean-header
fix in `interfaces.py`. State lives in `~/.local/share/ivik/exp0067/`.
The venv, model and pools are those of `exp0066`, used read-only.

### Changes to the copied code

- **`train.py`:** `pool` may list several pools, comma-separated.
- **`suite.py`:** donor widening, as described in PLAN.md. Checks passed:
  - widths ≤ 24 are byte-identical to 006.6, including counterfactuals;
  - at 48, all bundles have 48 documents, and the symbolic control
    equals the key on original and counterfactual bundles.
  - The check used dev 1-6, train 1 and 61, and held-out 1009. For
    held-out, only counts were printed.

### Selection rule

Written before any candidate is trained. It is copied from PLAN.md.

1. For each of C0, C1 and C2: dev worlds 1-4, widths 6, 24 and 48. Take
   the paired point contrasts with text for accuracy and CF follow: six
   numbers.
2. **Eligible:** accuracy contrast at 6 ≥ −0.02.
3. **Select** the eligible candidate with the highest minimum of its six
   contrasts.
   - Within 0.01, prefer C0, then C1, then C2.
   - If none is eligible, take the highest minimum, and disclose it.
