# Experiment 008: Reality. Design draft (not yet preregistered)

**Question.** Do IVIK's research discoveries add measurable value on an
independent, real-world retrieval workload? The workload is Hugging Face's
recall-eval.

**Status.** This draft is for review. Nothing in it is frozen. The
preregistration (`PREREGISTRATION.md`) will freeze it, with code hashes,
before any test question is run.

## 1. The benchmark (studied 2026-12-15)

**Source.** `huggingface/recall-eval` at revision `1ac8e08b` (2026-12-14),
Apache-2.0. Every downloaded file is listed with its sha256 in
`~/.local/share/ivik-research/008/src-sha256.txt`.

**Task.**
- **Corpus.** Each set lists coding-agent sessions (or chats) as messages.
- **Questions** are asked weeks later about a decision, an investigation
  result or a verdict (on the sharegpt sets: an opening, a follow-up or a
  correction).
- **What a tool returns.** It ingests the sessions and returns hits in
  ranked order. A hit lists the messages it shows.
- **Found.** A question is found when one of the first 8 hits shows one
  of its gold messages.

**Official scoring** (`score.py`, standard library only):
- **Measures.** hit@1, hit@5, found@8 and MRR, overall and by kind. The
  reply size is the median `chars` per question.
- **Strict input checks.** The scorer stops on a malformed hits file, a
  missing question, or a session that is not on the list.

**Sets.**

| set | questions | sessions | messages |
|---|---:|---:|---:|
| funes-memory | 240 (en) | 139 | 38,703 |
| sharegpt | 100 (en), the same 100 machine-translated (zh) | 2,000 | 6,738 |
| swe-chat | 100 (zh) | 635 | 104,646 |
| swe-chat | 36 (pt) | 153 | 39,414 |
| thomasmustier-pi-sessions | 100 (en) | 715 | 161,068 |

**How questions are written.** Each names its subject (a project, PR or
period). It carries none of the answer and shares no run of 4 words
(6 Han characters) with the first gold message. This deliberately
defeats verbatim lexical matching.

**Published baselines.**
- **Official BM25, and BM25 then `bge-reranker-v2-m3`.** found@8 is
  112/140 on funes-memory and 58/74 on pi-sessions. Four more
  rerankers are published too.
- **funes 1.14.0** (dacorvo/funes-recall-eval).
  - funes-memory: 196 found@8, or 159 when only the hit itself counts.
  - The hits are framed by surrounding turns. That framing adds 15–30
    points on the coding-agent sets.
- **Kijito** (KijitoAI/recall-eval-results): dense retrieval, 128 on
  funes-memory and 98 on sharegpt-en.
- **Mnemosyne:** best arm 115 on funes-memory.

### Limitations we must design around

1. **Not blind for funes.** The questions were written to test funes, and
   funes was tuned against them. Every question and gold answer is
   public. There is no held-out split.
2. **The gold set may be incomplete.** A message outside the gold set,
   or a session outside the list, may also answer. A tool that finds a
   valid but unlisted restatement scores a miss. This understates every
   system, especially systems that surface summaries.
3. **A hit may show any number of messages.** found@8 rewards showing more
   context, so it must be read together with reply size.
   - funes counts the turns it frames around a hit. Kijito counts only
     the message itself.
   - Comparisons are only fair at a matched context budget or with the
     hit-only count.
4. **Some sets are small.** pt has 36 questions and the others 100–240,
   with no paired tests published. A gap of a few questions is noise.
   funes' own runs moved by 2–4 questions when the same set was
   re-indexed.
5. **Retrieval only.** No answer is generated. Nothing here measures
   IVIK's epistemic contract (status, conflicts, supersession,
   verification). This benchmark can test only the retrieval-side
   discoveries.
6. **Languages.** sharegpt-zh is machine translation. swe-chat mixes
   Chinese and English inside sessions.

## 2. Split and leakage controls (fixed before any question text was read)

**The split.** It is in `split/split.json` (a copy of
`~/.local/share/ivik-research/008/split/split.json`); the sha256 and
the time it was fixed are in `split/commit.txt`.
- **thomasmustier-pi-sessions is held out whole** (100 questions): an
  unseen corpus and an unseen author.
- **Every other set is halved by a seeded hash of the question id**
  (seed 8008). sharegpt en and zh share their halves, so a question and
  its translation never cross the split.
- **Totals.** Dev: 288 questions. Test: 388.

**Leakage rules.**
- **Ingestion never sees a question.** Indexes, extraction and links are
  built from the session lists alone, once per set, and are shared by
  dev and test.
- **Never read.** Test questions' text, gold, `quote` and
  per-question results are not read before the preregistered run.
  Aggregate public baseline tables are the only exception.
- **No tuning on test.** Model choices, prompts, budgets and
  thresholds are frozen on dev.
- **`quote` is never used** by any arm.

## 3. Arms (architecture-neutral)

### Conventional controls
- **C0: BM25.** The official baseline's code path, reproduced.
- **C1: BM25 top-30, then bge-reranker-v2-m3.** Official.
- **C2: Dense.** A multilingual embedding model, chosen on dev from
  public options, CPU.
- **C3: Hybrid.** Reciprocal-rank fusion of C0 and C2.
- **C4: Hybrid, then reranker.** Expected to be the strongest
  conventional control.
- **A0: the IVIK Alpha's lexical retrieval, as is.** BM25 with stemming
  and one-hop links, in a private in-process store. It is never the
  running service.

### IVIK-derived factors

Each factor is added to the strongest conventional pipeline (and to C0),
one at a time and then together.

**K: Knowledge acquisition at ingest.**
- **What.** The 005G.2 idea moved to real traces. A local LLM reads each
  exchange (a user turn through the next user turn) and writes claims:
  decision, rejection, result, verdict or change.
- **Each claim carries:**
  - a subject resolved to the project, PR, file or component;
  - the time;
  - a modality: proposed, decided, rejected, reported or hedged;
  - provenance as message positions.
- **How claims are used.** They are indexed as additional retrieval
  units, and a hit on a claim shows its source messages.
- **Why it might help.** In 005G.2 the gain came from normalized,
  resolved presentation rather than coverage. Real questions are
  paraphrased away from the source, which is where normalized claims
  may match better.

**L: Connected retrieval.**
- **The links:**
  - exchange structure: an ask, the agent's report and the user's ruling
    on a proposal;
  - project or session identity;
  - shared identifiers across sessions: PR or issue numbers, file paths,
    commit hashes, command names.
- **How they are used.** Linked messages of the top candidates join the
  reranking pool. The pool is expanded; the display is unchanged.
- **Why.** In 005G.2, H6 gained +0.079. In 005E, connectivity helped
  only together with coverage of the question's words.

**E: Evidence completeness.**
- **What.** Each hit is delivered as its complete unit: the message plus
  the ask it answers and the ruling that follows. This is IVIK 007's H6
  lesson that a top-k set misses the deciding message.
- **Two measures.**
  - The official found@8, which credits everything shown.
  - A **budget-matched** score: hits are cut to the same character
    budget as the control. It separates finding more from showing more.

**T: Temporal scoping.**
- **What.** IVIK's `as_of`/`at` and recency findings. Explicit time
  phrases in a question ("in July 2026", "the September redesign")
  restrict or down-weight sessions by `sent_at`.
- **Where.** Only sets with timestamps. sharegpt has none.

Each factor is a hypothesis, not an assumption. A null or negative result
is a valid outcome.

## 4. Measures

- **Accuracy.** The official score.py: found@8 is primary, with hit@1,
  hit@5 and MRR. Both found@8 hit-only and found@8 as shown are reported
  where framing applies.
- **Context size.**
  - Reply chars: median and p90.
  - Budget-matched found@8, at a budget fixed per set as C1's median.
- **Ingestion cost.**
  - wall seconds and CPU seconds;
  - GPU seconds, LLM prompt and output tokens (K only);
  - index size on disk;
  - and per 1,000 messages.
- **Query latency.** p50 and p95 per question, warm, on this host.
- **Statistics.**
  - Paired per question: McNemar on found@8, and paired bootstrap for
    MRR and the difference with a 95% CI. Holm correction across the
    preregistered primary contrasts.
  - Results are reported per set and pooled over test.
  - A difference that is not significant is "not distinguished", never
    "equivalent".

## 5. Failure analysis (dev only)

**What.** Classify every dev question that the strongest control misses
or ranks below 5:
- the answer is in a neighbouring turn (ask, report or ruling);
- paraphrase or vocabulary gap;
- the answer is past the reranker's 512-token window in a long message;
- a namesake: many sessions on the same project or topic;
- time scope;
- the answer is only in tool output;
- a terse ruling ("yes, option 2") that needs its proposal;
- cross-lingual;
- gold restated elsewhere but not listed.

**Then.** Map these to the synthetic failure categories (alias,
coreference, indirect, correction, multi-hop, namesake, paraphrase,
recency, conflict) and report where real failures have no synthetic
counterpart, and the reverse.

## 6. Independence and resources

**Independence.**
- **Code:** `samples/experiment-008/`.
- **Data, indexes, runs:** `~/.local/share/ivik-research/008/`.
- **Python:** its own uv environment.
- **The alpha is untouched.** The ivik-alpha service, its venv and its
  store are not used or changed. A0 imports the alpha's retrieval
  module read-only into a private store.

**Compute.**
- **CPU only** for the controls (`CUDA_VISIBLE_DEVICES=` set).
- **Factor K needs an LLM.**
  - The only local option is the shared coder server: Qwen4-35B-A3B on
    :8082, which anvil can also use.
  - It needs approval. No paid API calls.
  - Estimated load, by exchange count: hours per set.

## 7. Phases

1. **Done (2026-12-15 and 16).**
   - Studied the benchmark and fixed the split.
   - Reproduced the official baseline: `runs/official-baseline/`, CPU,
     2 h 21 min.
     - BM25 and BM25 + bge-reranker-v2-m3 match every published number
       on all six sets.
     - BM25 indexes all sets in about 3 minutes. The reranker takes
       about 12 s per question on CPU, with a 4 GB peak resident set.
   - Copies kept in this directory: the split (`split/`), the source
     checksums (`provenance/`), and the hits, tables and log
     (`runs/official-baseline/`).
2. **Dev. Done (2026-12-16 to 18).**
   - Controls C0–C7 and A0; factors K, L, E and T; neighbour-window
     controls; funes 1.14.0 rescored. All on dev only.
   - K was extracted for all five dev corpora: 33.6 GPU-hours on the
     shared coder.
   - Findings: `DEV-FINDINGS.md`. Artifacts: `runs/dev/`.
   - The arms and analysis that went forward differ from §3 above: C5 and
     the Wp window were added as controls, and the budget curve became
     the primary measure. See the preregistration draft.
3. **Preregister.** Hypotheses, primary contrasts, frozen code hashes,
   and the test procedure. User approval comes before the test run.
   In force: `PREREGISTRATION.md` (frozen 2026-12-19).
4. **Test.** One run on 388 test questions, scored by the official
   score.py.
   Done 2026-12-19: freeze check passed, no deviations; artifacts in `runs/test/`.
5. **Write-up.** `RESULTS.md`: what generalizes, what does not, and how
   real failures differ from synthetic ones.
   Done 2026-12-19: H1, H2 and H3 supported after Holm.
