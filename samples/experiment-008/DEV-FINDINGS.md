# Experiment 008: Reality. Dev findings (2026-12-16 to 18)

**Scope.** These are the 288 dev questions only:

| set | dev questions |
|---|---:|
| funes-memory | 120 |
| sharegpt-en | 50 |
| sharegpt-zh | 50 (the same questions as en, translated) |
| swe-chat-zh | 50 |
| swe-chat-pt | 18 |

**What has not been touched.**
- **The official baseline did process the test questions.** Reproducing
  it ran recall-eval's own `baseline.py` and `score.py` over the full
  benchmark, test questions included. Only its aggregate tables were
  compared with the published numbers, and its per-question hits are
  archived unread.
- **No test question was inspected or used for development:** no question
  text, gold answer or per-question outcome.
- **The held-out corpus** (thomasmustier-pi-sessions) has been sized and
  timed only. Its claims have not been read.

**These results are exploratory.**
- About 40 arms were compared on the same 288 questions. The arms carried
  forward were chosen because they did well here.
- So every dev effect below is an optimistic estimate (the winner's
  curse), and no dev p-value confirms anything.
- The test run decides, under `PREREGISTRATION.md`.

**Scoring.**
- Every number comes from recall-eval's own `score.py`. "Found" means one
  of the first 8 hits shows a gold message.
- **found@B** (budget-matched): read the reply's messages in order. A
  question counts when a gold message is reached before the running total
  of characters exceeds B. This removes the advantage of simply showing
  more.
- **Budget curve:** the per-question mean of found@B over B = 2k, 4k, 8k,
  16k and 32k characters.

## 1. Harness validity

- **The official baseline reproduces exactly.** It matched every
  published BM25 and BM25-plus-reranker number on all six sets
  (`runs/official-baseline/`).
- **The harness's BM25 matches the official hits:** identical on 288/288
  dev questions.
- **The harness's reranker arm (C1) matches the official reranker
  hits:** identical on 286/288. The other 2 hold the same hits with a tie
  ordered differently.
- **A0 is the alpha's scoring.** It ranks exactly as the alpha's own
  `retrieval.bm25` does (a test on 600 messages and 10 queries). It runs
  in a private index, and the alpha service and its store were not used.

## 2. Results

Budget curve and found counts, pooled over 288. Cold latency is the
median per question with every reranker score computed fresh, on 12 CPU
threads.

| arm | what | curve | found@8 | found@4k | found@8k | chars p50 | cold latency p50 |
|---|---|---:|---:|---:|---:|---:|---:|
| A0 | the alpha's lexical retrieval | .458 | 162 | 123 | 150 | 9.5k | 5 ms |
| C0 | official BM25 | .523 | 186 | 133 | 164 | 9.1k | 8 ms |
| C2 | dense (multilingual-e5-small) | — | 172 | 150 | 167 | 5.0k | 63 ms |
| C3 | hybrid (RRF of BM25 and dense) | — | 203 | 160 | 187 | 8.0k | 64 ms |
| C1 | BM25 top 30 → bge-reranker-v2-m3 (official) | .631 | 216 | 175 | 191 | 10.8k | 9.6 s |
| C4 | hybrid top 30 → reranker | .653 | 222 | 180 | 200 | 10.0k | 5.3 s* |
| **C5** | **C4 with a prose-only pool** (user and assistant text, no tool output) | **.699** | 235 | 193 | 216 | 9.6k | 9.7 s |
| C6 / C7 | C4 / C5 with MaxP passage reranking | — | 223 / 233 | 173 / 184 | 196 / 212 | — | 26 / 21 s |
| C5+W1 | each hit with the adjacent message on each side | — | 251 | 181 | 216 | 15.8k | 9.8 s |
| **C5+Wp** | **each hit with the nearest prose message before and the two after** (a conventional sentence window) | **.742** | 260 | 204 | 228 | 15.2k | 9.7 s |
| C5+E | each hit with its exchange: the ask, the agent's report and the next user turn (IVIK, from 007's H6) | .764 | 261 | 210 | 230 | 13.2k | 9.8 s |
| C5+Er | each hit with its exchange's report only | — | 251 | 203 | 225 | 11.8k | 9.8 s |
| C5+L1 | exchange links: the top 10 seeds pull their ask, report and ruling into the pool | .715 | 238 | 197 | 221 | 9.1k | 9.7 s |
| C5+L1E | L1 with E | .765 | 255 | 214 | 231 | 11.4k | 9.6 s |
| C5+L2 | seeding by PR number or file name | — | 235 | 193 | 215 | 9.6k | 9.8 s |
| C5+L3 | seeding by project name | — | 214 | 179 | 199 | 9.6k | 10.3 s |
| C5+T1 | month scoping | — | 235 | 192 | 215 | 9.6k | 9.8 s |
| C5+T2 | supersession: a near-duplicate draft is replaced by its last restatement | .681 | 228 | 188 | 209 | 9.8k | 9.8 s |
| C5+K1 | claims as a second candidate generator | — | 242 | 192 | 216 | 11.9k | 10.8 s |
| C5+K2 | claim-expanded reranking: messages prefixed with the claims that cite them | .731 | 249 | 199 | 222 | 10.5k | 10.9 s |
| C5+K3 | the claim store alone | .627 | 220 | 170 | 192 | 11.5k | 5.7 s |
| C5+K2E | K2 with E | .783 | 267 | 210 | 238 | 13.7k | 10.9 s |
| **C5+K2Wp** | **K2 with Wp** | **.776** | **269** | 207 | **239** | 14.9k | 10.9 s |
| X-funes | funes 1.14.0, its published hits rescored on our dev half | .716 | 254 | 199 | 220 | 13.8k | — |

\* C4's cold latency was recorded before cold accounting existed. It is
its wall latency with a partly warm cache, so it understates.

The full table, with every arm and per-set columns, is in
`runs/dev/table-all-dev.txt`. Per-arm summaries and hits are in
`runs/dev/hits.tar.gz`.

## 3. What dev says

Effects are stated on the budget curve with a cluster permutation test.
The sharegpt en and zh versions of a question form one cluster.

### Conventional retrieval

**Keeping tool output out of the candidate pool is the biggest
conventional gain.**
- C5 vs C4: +0.046, p=0.0006.
- On funes-memory, tool messages make up 32% of what a plain reranker
  shows but only 3% of gold.
- Every IVIK factor was measured on top of C5, so no factor gets credit
  for the prose filter.

**The rest:**
- Hybrid beats either retriever alone.
- A reranker on top adds the most.
- MaxP passage reranking did not help: −2 found, and about twice as slow.
  The very long gold messages are not fixed by scoring passages.

### Evidence completeness (E)

**Showing each hit with its context helps strongly** (H2 on dev: E vs C5,
+0.065, p<0.0001, all five sets in the same direction).

**Most of that gain is available without IVIK.**
- The plain neighbour window Wp gets +0.044 (p=0.001).
- E vs Wp: +0.022 on the curve (p=0.007). At found@8k it is +2
  (p=0.73), and at found@4k +6 (p=0.18).
- E's advantage over Wp is mostly at small budgets: E shows shorter,
  more relevant context (13.2k vs 15.2k median chars).
- The raw ±1 window (W1) is no better than no window at 8k, and worse at
  4k (−12, p=0.036). That window has to skip tool output.

**The real counterpart to 007's finding.** On dev, in 30 of C5's 38
funes misses a hit lands in the gold's session but not on the gold
message. Funes misses where the arm hit the gold's own exchange, by arm:

| arm | gold's exchange hit (misses) | showing a frame message of the gold |
|---|---:|---:|
| C5 | 14 | 8 |
| C5+K2Wp | 4 | 4 |

### Knowledge acquisition (K)

The extraction is described in `r8/acquire.py`:
- **Model and source.** A local Qwen4-35B-A3B reads each exchange, with
  no question.
- **Claims.** It writes self-contained claims of these kinds: decision,
  finding, outcome, change, answer.
- **Each claim** carries a status (stated, proposed, rejected, uncertain)
  and the message positions it rests on.

**Extraction quality.**
- **Pilot.** Among the dev questions sampled, a gold message was cited by
  a claim from its exchange for 19/20 funes questions, 10/10 for each
  sharegpt set, 19/20 swe-chat-zh and 12/12 swe-chat-pt.
- **Full run.** Parse errors were 10 of 16,877 windows, and truncations 10.
- **Content.** Claims are specific: decisions are spelled out in full
  words, and changes name the file and behaviour.

**K helps as an index into the evidence, not as a replacement for it.**
- **Claim-expanded reranking (K2).** It adds +0.033 alone (p=0.11), and
  +0.034 on top of Wp (H1 on dev: p=0.027; found@8k 228→239).
- **The claim store alone (K3) is significantly worse than raw
  messages:** −0.072 (p=0.007). This replicates 005G.2's "stores lose" on
  real traces.

**The gain depends on the corpus** (found@8k, K2Wp vs Wp):

| set | Wp | K2Wp | change |
|---|---:|---:|---:|
| funes-memory | 71 | 83 | +12 |
| swe-chat-zh | 43 | 45 | +2 |
| sharegpt-en / zh | 50 / 49 | 49 / 50 | at ceiling |
| swe-chat-pt | 15 | 12 | −3 (n=18) |

K pays off where the traces are long English coding-agent sessions with
decisions buried in long assistant turns. It does not help on short chats
or Portuguese sessions.

### Connected retrieval (L) and time (T)

- **Exchange links (L1).** +0.017 alone (p=0.15). Nothing on top of E:
  +0.001, p=0.94.
- **Identifier seeding (L2) and month scoping (T1)** change almost
  nothing. Time phrases occur in only 7 of 120 funes questions.
- **Project seeding (L3) hurts badly** (funes 82→63). Questions name
  projects that span most sessions, so the project prior pushes out
  better candidates.
- **Supersession (T2)** costs −0.018 (p=0.14). It replaces correct
  sharegpt gold that merely resembles a later message. recall-eval's gold
  rule ("the last one when the user ruled again") does reward
  supersession on coding traces, but the near-duplicate detector is too
  blunt.

### The IVIK Alpha's own retrieval (A0)

- **It beats official BM25 on English:** funes 58 vs 50, thanks to its
  stop list and s-stemming.
- **It cannot match Chinese at all:** swe-chat-zh 9 vs 31. Its tokenizer
  is `[a-z0-9]+`.
- Pooled, it is significantly worse than BM25: −0.065, p=0.002.
- For the alpha, this is a concrete gap, not a research question.

### Against the best published system

Funes 1.14.0's hits were rescored on our dev half.
- **The strongest conventional arm (C5+Wp)** is not distinguished from
  funes: +0.026, p=0.19.
- **C5+K2Wp is ahead:** +0.060 (p=0.004), found@8k 220→239.
- **Caveats:**
  - funes was developed against these very questions.
  - Our arms were selected on this same dev half.
  - So this is a reference point, not a fair contest.

## 4. Real failures vs synthetic ones

Misses were classified on funes-memory and swe-chat-zh, with the C1 and
C5 controls; `r8/failures.py` writes `analysis/failures-*.json`.

| real failure | how often (dev) | synthetic counterpart |
|---|---|---|
| The ask is retrieved, not the agent's report or the user's ruling in the same exchange | most C5 misses land in the gold's session (30/38 funes) | neighbour / coreference |
| A terse ruling ("Ship Option 1, wait") means nothing without its proposal | 11/38 funes misses | indirect / coreference |
| An earlier draft is retrieved while the gold is the final restatement | 6/49 funes misses had a near-duplicate of gold in the hits | supersession / correction |
| Gold is a very long message (36/120 funes gold over 2,000 chars) | 11/38 funes misses | none (synthetic memories are short) |
| Tool-output noise floods candidates | 32% of hits vs 3% of gold | none |
| Cross-lingual (question zh, gold en or mixed) | 2/7 swe-chat-zh misses | none |
| The gold list is incomplete: a valid restatement is not listed | seen while reading misses; not countable | none (synthetic gold is complete) |
| Time scoping | 7/120 questions carry a time phrase | recency: far more common in synthetic |

Namesake, conflict and false-premise questions, central to IVIK's
synthetic worlds, do not occur in recall-eval. The benchmark cannot test
IVIK's epistemic contract (status, conflicts, verification), only
retrieval.

## 5. Cost and amortization

Measured on weaver: Ryzen 9800X3D CPU, and the shared RTX 4070 Ti SUPER
running llama.cpp.

| set | messages | dense index (CPU, 12 threads) | extraction windows | tokens in / out | GPU hours | claims |
|---|---:|---:|---:|---:|---:|---:|
| funes-memory | 38,703 | 12 min | 2,251 | 6.68M / 1.55M | 7.4 | 13,480 |
| sharegpt-en | 6,738 | 2 min | 3,370 | 2.59M / 0.68M | 3.0 | 5,438 |
| sharegpt-zh | 6,738 | 2 min | 3,348 + 22 shared | 2.47M / 0.64M | 2.8 | 5,364 |
| swe-chat-zh | 104,646 | 26 min | 6,187 | 15.86M / 3.00M | 14.5 | 27,301 |
| swe-chat-pt | 39,414 | 10 min | 1,721 | 6.07M / 1.24M | 5.9 | 10,742 |
| **dev total** | 196,239 | 52 min | 16,877 | 33.7M / 7.1M | **33.6** | 62,325 |
| thomasmustier (held out, projected) | 161,068 | ~45 min | 6,874 | — | ~19.5 | — |

**Speed.** About 74 tok/s decode and about 1,200 tok/s prefill,
uncontended. Output tokens dominate the time.

**Interference.**
- The coder was never needed by another client during extraction:
  `yielded_s` was 0.
- Running CPU arms at 4 threads alongside it cost about 8% decode speed.

**Query-time cost of K.**
- About +1 s cold per question, because the reranker reads longer,
  claim-prefixed texts.
- The claim index adds 10–21 MB per set, built in under 4 minutes.

**Amortization.**
- **funes-memory.** 7.4 GPU-hours buys about +10 points of found@8k (+12
  per 120 questions) on every later query. At 74 tok/s that is about 0.7
  GPU-seconds per message ingested.
- **Where it doesn't pay off.** On sharegpt and swe-chat-pt it buys
  nothing measurable, so the cost would be wasted.
- **Incremental use.** Extraction is per exchange and cached, so a live
  store pays only for new exchanges. About 13 s of GPU per exchange on
  funes-like traces (26,515 s over 1,983 exchanges): at 20 exchanges a
  day, about 4.5 GPU-minutes a day.
- **Model size.** A smaller extraction model was not tried. The cost
  could likely be cut, but that is untested.

## 6. Consequences

**For the alpha (no change made; these are candidates):**
- A CJK-aware tokenizer.
- Filtering tool output from the candidate pool.
- Exchange-framed results: show the ask and the report with a hit.
- Claim-expanded indexing for coding-agent traces.

**For the test run:** see `PREREGISTRATION.draft.md`.
- The primary contrasts are K at a matched budget, evidence completeness,
  and exchange framing vs conventional neighbour framing at matched
  character budgets.
- The power for K is modest (about 55–75% at the dev effect, much less if
  the dev effect is inflated). A null on test would not show that K has
  no effect.
