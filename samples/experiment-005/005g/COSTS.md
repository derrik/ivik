# Experiment 005G — costs

## What has been spent

Nothing. Every archived run is deterministic and local, and makes no
network calls:
- 10 development worlds at T = 256;
- 10 development worlds at T = 64;
- 10 frozen held-out fresh worlds.

Each run took about 2 s of wall-clock time on one CPU core.

## Frontier extraction estimate (offline, no network)

The estimates come from `render-corpus --acquire --extractor frontier
--estimate` at the default prices of $3.00 per million input tokens and
$15.00 per million output tokens. It was run on one development corpus
(seed 1) and one held-out corpus:

```
ESTIMATE extractor=frontier documents=55 input_tokens=37232 estimated_usd=0.4417 worst_case_usd=2.0676 budget_usd=15.00 fits=yes
ESTIMATE extractor=frontier documents=55 input_tokens=37723 estimated_usd=0.4432 worst_case_usd=2.0730 budget_usd=15.00 fits=yes
```

Per world (55 documents):
- **Estimate.** About $0.44.
- **Worst-case reservation.** About $2.07: every prompt byte counted as a
  token, plus 2,048 output tokens per document.

| Plan | Worlds | Estimated | Worst case | Fits $15? |
|---|---|---|---|---|
| Held-out confirmation, recommended | 6 fresh held-out | $2.66 | $12.44 | yes |
| Held-out confirmation, maximum | 7 fresh held-out | $3.10 | $14.51 | yes |
| Dev and held-out, 10 each | 20 | $8.86 | $41.41 | **no**, worst case |

**Recommendation: 6 fresh held-out worlds.** The paid extractor
reserves the worst case before each call, and `--max-cost-usd` stops the
run before the budget is exceeded. With 6 worlds the worst case still
leaves about $2.50 of headroom inside the $15 authorization. The
development worlds should use the free local model instead (see below).

**Status: awaiting authorization.** Paid calls run only with all three of
`--live`, `IVIK_LLM_API_KEY` and `--max-cost-usd`. They have not been run.
The operator commands are in `README.md`.

## Local extraction on Weaver (estimate)

`--extractor local-llm` sends the same prompts to the owner's llama-server
(`IVIK_LOCAL_LLM_URL`). A world has about 37,500 prompt tokens. At the
estimator's 400 output tokens per document it also needs about 22,000
generated tokens.

These are **assumptions, not measurements.** They match the
GPU-resident llama-server setup described in `../005e/README.md`:
- about 500 tokens/s prompt processing;
- about 20 tokens/s generation.

| Item | Time |
|---|---|
| Prompt processing per world | about 75 s |
| Generation per world | about 1,100 s |
| **Per world** | **about 20 min** |
| 10 development worlds | about 3.3 h |
| 10 development + 10 held-out worlds | about 6.5 h |

Electricity is the only marginal cost. Generation dominates, so
throughput should be measured first, on one world, before scheduling the
rest:

```bash
time python3 ivik.py render-corpus --acquire --extractor local-llm \
    --corpus <world>/study/public/v4/corpus --out /tmp/local-store
```

Then scale the estimates above by the measured time.

## Local deterministic costs (measured, this sandbox)

All figures are from the `COST` and `EXTRACT` lines:
- deterministic and deterministic-noid ingestion: about 0.5 ms per
  document;
- oracle store construction: about 0.11 ms per document;
- package assembly: 0.004–0.33 ms per question;
- amortized cost of every arm: under 0.6 ms per question.
