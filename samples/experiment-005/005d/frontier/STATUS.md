# Chronicle frontier tournament status

**COMPLETE** (2026-12-05).

| Run | Stage | Calls | Billed | Replay |
|---|---|---|---|---|
| `cf-0003` | live preflight | 174/174 | $0.377916 | verified |
| `cf-0004` | live main | 2328/2328 | $7.780761 | verified |
| **Total** | | | **$8.158677 of $10.00** | |

- **Results:** `RESULTS-FRONTIER.md`.
- **Deviations:** `DEVIATIONS-FRONTIER.md`. F1 is an execution-blocking
  endpoint defect, fixed in `ivik/runner/chronicle.py` with a regression
  test.
- **Mock implementation tests:** `cf-0001` and `cf-0002`.

Commands, run from the repository root. Use the embeddings interpreter, because
the system `python3` lacks `tokenizers`; see F2.

```sh
export IVIK_HOME=~/.local/share/ivik/exp005d IVIK_MODEL_DIR=~/.local/share/ivik/models
PY=~/.local/share/ivik/embeddings-venv/bin/python
$PY ivik.py list-runs --chronicle
$PY ivik.py replay-frontier --chronicle cf-0004
$PY ivik.py export-results --chronicle cf-0004 --out samples/experiment-005/005d/frontier/results
$PY samples/experiment-005/005d/frontier/scripts/verify_live.py --home "$IVIK_HOME/chronicle" \
  --preflight cf-0003 --main cf-0004 --out samples/experiment-005/005d/frontier/results/independent
```

Re-running a live stage spends money against the same ledger; it is not
needed.
