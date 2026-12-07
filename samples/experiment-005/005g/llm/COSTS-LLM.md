# 005G.2 costs: measured local costs and paid estimates

## Spent

**$11.47 in total, all authorized by the owner on 2026-12-07** (ledger:
`runs/paid-ledger.json`). The local study cost $0.

| Stage | Calls | Estimate | Actual |
|---|---|---|---|
| P0, dev world 4 frontier extraction | 55 | $0.73 | $0.641 |
| P1, 10 held-out worlds frontier extraction | 550 | $7.46 | $6.478 |
| P2, frontier reader, 3 arms × 10 worlds | 2,100 | $4.74 | $4.348 |
| **Total** | 2,705 | $12.93 | **$11.467** |

The estimator ran 12% high for extraction and 8% high for reading. No
call failed or was retried. The $15 ceiling was never approached. The
"Proposed paid plan" below is kept as written before authorization.

## Measured local costs (dev pilot 5 worlds; held-out 10 worlds)

| Item | Per world | Per call |
|---|---|---|
| Extraction, 55 documents (dev) | about 285 s; 83.6k prompt and 16.8k generated tokens | 5.2 s; 1,520 prompt and 306 output tokens |
| Extraction, 55 documents (held-out) | about 304 s; 83.4k prompt and 17.8k generated tokens | 5.5 s; 1,516 prompt and 323 output tokens |
| Reading, 70 questions × 10 arms | about 8 min | about 0.68 s (dev), 0.70 s (held-out); 12 to 13 output tokens |
| Deterministic extraction | about 25 ms | |
| BGE (CPU) | about 2 s to embed about 1,000 sentences | |

Extraction is paid once per document and then amortized. A world's 55
documents take about 300 s; spread over its 70 questions, that is about 4.3 s of
local GPU time per question. It falls toward zero as more questions reuse
the store. Incremental maintenance costs one call per added or changed
document (see the mutability result in `RESULTS-LLM.md`).

## Paid estimates (offline; `run-acquisition --estimate-paid ga-0003`, the held-out run)

**Model and prices.**
- Model: `claude-sonnet-4-6` at $3 per million input tokens and $15 per
  million output tokens. These are the 005D.F model and prices, confirmed
  on the current pricing page.
- Sonnet 5.5 costs $2 and $10, but its tokenizer produces about 30% more
  tokens. Net, it would be about 13% cheaper, but its reader results would
  not be comparable with 005D.F.

**Token model.** Calibrated on the 2,328 billed 005D.F calls, whose fit is
244 + bytes/3.94 tokens. The estimate uses:
- 3.5 bytes per token;
- a fixed overhead of 300 tokens per reader call and 600 per extraction
  call;
- the local model's measured output tokens × 1.3.

The 005D.F estimator was 18% low. This one deliberately rounds up.

| Paid component | Estimate per world | Guard's worst-case reservation per world |
|---|---|---|
| **Extraction**, 55 documents | **$0.75** | $4.43 |
| **Reading**, one store or raw arm, 70 questions | **$0.15 to $0.16** | $0.53 to $0.55 |
| Reading, `none`, `oracle-evidence` or an empty deterministic arm | $0.11 to $0.12 | $0.38 to $0.40 |
| Reading, all 10 local arms | $1.40 | $4.78 |

The dev pilot (`--estimate-paid ga-0001`) gave $0.73 per world for extraction and
$0.15 to $0.16 per arm for reading: the estimate is stable across families.

The worst case is what the guard reserves before each call: every prompt
byte counted as a token, plus the maximum output (4,096 tokens for
extraction, 256 for reading). Actual spend is far lower. The reservation
decides only when a stage stops near its cap.

## Proposed paid plan (as written before authorization; executed)

All paid arms run under their own frozen configuration on **the same 10
held-out worlds** as the local run (`--worlds-of`), so every comparison is
matched. Each stage has its own `--max-cost-usd`. The cumulative ledger
refuses any call that would take total spend past $15.

| Stage | What | Calls | Estimate | Stage cap |
|---|---|---|---|---|
| P0 preflight | Frontier extraction of one dev world (seed 4), to calibrate tokens and check structured output | 55 | $0.73 | $1.50 |
| P1 extraction | Frontier extraction of the 10 held-out worlds. Its stores are read by the **local** reader at no cost: `normalized-frontier` and `connected-frontier` arms | 550 | $7.46 | $9.00 |
| P2 answering | Frontier reader (Sonnet 4.6) on three arms: raw-bm25, raw-bge and connected-local-llm | 2,100 | $4.74 | $5.50 |
| **Total** | | 2,705 | **$12.93** | ceiling **$15.00** |

What each stage answers:
- **P1.** Does a frontier extractor beat the local one on held-out wording,
  and does that carry through to retrieval and answers? The design keeps
  the reader fixed.
- **P2.** Does the learned-store advantage survive a stronger reader, the
  005D.F reader? This keeps the extractor fixed. The held-out result makes
  this the sharper question: the store's answer gain came from presentation
  (accuracy given interpretable evidence 0.86 against 0.72 for raw BGE),
  with the local model as both extractor and reader.

The stage caps add up to $16.00, above the $15 ceiling. The cumulative
ledger enforces $15 whatever the caps say. If P1 runs long, P2 loses
calls; it never overspends.

Cheaper alternatives:
- **P1 only.** About $8.20 with the preflight. Answers the extraction
  question with the local reader.
- **P1 on 6 worlds plus P2 on 6 worlds.** About $8.00 with the preflight. Intervals will be
  wider.

**Status: executed** as planned, all three stages on all 10 worlds.
Results are in `RESULTS-LLM.md`.
