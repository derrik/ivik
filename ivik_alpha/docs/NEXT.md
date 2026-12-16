# IVIK Alpha: limitations and recommendations for the next iteration

Written at the end of step 4. The evidence is in [RESEARCH.md](RESEARCH.md)
(held-out fictional probes) and [PERFORMANCE.md](PERFORMANCE.md) (CPU
benchmark).

## Where the alpha stands

| Spec item | State |
|---|---|
| Persistent local service, `ivik-alpha` CLI, JSON output, idempotent lifecycle | Done; user systemd unit, enabled at boot |
| SQLite authoritative; stable ids, revisions, provenance | Done |
| Idempotent, deduplicated ingestion | Done (idempotency keys, content dedup → provenance merge) |
| Explicit deletion; no resurrection | Done. Hard delete, salted-hash tombstones, replay suppression, `block_future`. Deleted text is zeroed on disk (`secure_delete` plus WAL checkpoint, added in step 4) |
| Query modes: evidence, text, neural (006.7 C2), compare | Done. Neural is real C2 on CPU, and never falls back to text |
| Budgets: 4 threads, ≤ 16 GiB, 1 GiB artifact cache, ≤ 6 memories/query, no GPU | Done; measured in PERFORMANCE.md |
| Lisa contract (memory.add / query / delete), loopback, bearer token | Done; documented in API.md |
| OTEL telemetry without personal content or memory ids | Done; privacy sweep in tests |
| Separate, local, opt-in research instrumentation | Done (`ivik_alpha/research/`) |
| Demo on isolated fictional memories with real inference | Done (`ivik-alpha demo`) |
| 007 addendum: visibility, modality, supersession, conflict, premise; competing claims surfaced; selectable verification; no self-reported confidence | Done. Probes cover hedged, conflict, temporal, false premise, insufficient evidence and deletion |

## Limitations

### Answers
- **C2 is markedly less accurate than the text reader.** On the
  held-out probes it scored 53.6% correct vs 85.5%, a difference of
  −31.8 points with 95% CI [−41.8, −21.8].
  - **The loss is concentrated in status.** C2 scored 0/10 on
    conflict, 2/10 on hedged, 3/10 on recency and 6/10 on correction.
  - **After deletion, C2 confabulates.** On 7/10 deleted items it gave
    another person's value of the same kind.
  - **Its strength is speed:** about 6× faster time to first token.
  - **Recommendation:** treat neural mode as an experimental latency
    path, not a default. Evidence mode stays Lisa's default.
- **The reader is a 4B model on CPU.** Answers take about 5–12 s, so
  text mode suits background use, not interactive chat.
- **Abstention is detected from the answer's first sentence.** Both
  the probe scorer and the service's `parse_answer` read "…there is no
  information about a later move. Therefore, X" as an abstention. This
  mislabelled 8 correct text answers and flagged them `disagrees`.

### Verification gaps (found by the probes)
1. **Values are matched across subjects.** This causes 9 of 10 false
   flags. It also lets an answer about the wrong person pass when it
   cites a delivered memory.
2. **No check when the queried key has no memories** (status
   `unknown`). Confident confabulations pass.
3. **Hedged restatements are treated as assertions.**
4. **Composition (two-hop) answers are not checked.**

**Alpha.1 status.** Gaps 1–4 and first-sentence abstention are
addressed in verification v2 (`docs/API.md`, *Verification*). On the
archived answers v2 flags 122 of 131 non-correct answers (v1: 95) and
4 of 199 correct ones (v1: 22). It was developed on those same answers,
so the fresh held-out suite is the real test
(`research/probes-heldout/VERIFY-REPLAY.md`). Still unchecked:
abstentions on unkeyed composition questions, and a premise affirmed
only through "there".

**Alpha.1 steps 4–5 (reader ablations, fresh held-out suite).**
- **Where it is written up.** Development results are in
  `research/probes-heldout/ABLATE.md`; the preregistered test is in
  `research/probes-alpha1/RESULTS.md`.
- **Value ledger plus rules.** Putting the contract's assessment, with
  values, plus terse rules into the live prompt raised c2 from 108 to
  171/190 and text from 155 to 188/190. But under it, c2 is not
  distinguished from the untrained control. It lets the reader phrase
  the contract's answer; it does not show that compiled memory is read.
- **Roles-only ledger.** It raised c2 by 8.9 points, but broke text on
  A→B→A (0/10).
- **Decided (2026-12-15).**
  - **`evidence.summary`.** The assessment is exposed as a
    deterministic, structured `evidence.summary` beside the evidence,
    its provenance and its status.
  - **Default mode.** Evidence mode stays the default for Lisa and
    Workbench. No reader is needed to reword the contract.
  - **Assisted answers.** A value-assisted answer is available only on
    request (`assist: "assessment"`) and is labelled as such.
  - **Research modes.** `text`, `neural` and `compare` remain as
    independent research mechanisms.
- **Strict conflict recognition is the primary measure from now on.**
  - **What changed.** Scorer v2.3 and verification v2.2: an answer that
    states both conflicting values without naming the conflict is wrong.
  - **What stays.** The preregistered results stay as published; the
    strict rescoring is reported separately (`RESULTS.md`, `ABLATE.md`).
- **Still weak:**
  - verification on unkeyed questions;
  - the text − c2 gap without values in the prompt (22–25 points);
  - base text on recency (2/10) and, under the strict measure, on
    conflicts (1/10 and 3/10).

**Next priorities come from use.** The alpha is ready for everyday use
and Workbench integration, which should set the next research questions.
Candidates already visible:
- whether callers can supply structured keys, since verification is
  much weaker without them;
- how retrieval behaves on real store sizes;
- which status values Lisa actually needs.

No compiler retraining or new experimental campaign is planned until
then.

### Retrieval and structure
- **Retrieval is lexical.** It uses BM25, light stemming and one-hop
  subject links. It has been tested only on stores of about 50–60
  memories. There is no semantic retrieval.
- **The contract judges only structured memories.** The caller
  supplies subject, attribute and value. How well real extraction (for
  example Lisa's) fills these is untested. The 100% contract accuracy
  on the probes checks the implementation, not extraction.

### Operations
- **One reader for the whole service.** Queries serialize behind it.
  The background compiler yields to queries, but a long query blocks
  the next one; up to 4 wait before 503.
- **Deletion during a query is handled (Alpha.1)** by cancellation, a
  withheld answer and re-read evidence. A deletion after the final check
  but before the response is sent can still race.
- **Artifact files are unlinked, not overwritten.** This is standard
  filesystem semantics: freed blocks are not scrubbed.
- **No dashboard yet** (by decision). Telemetry reaches Prometheus,
  Jaeger and Loki.

## Recommendations for the next iteration

In priority order.

1. **Fix the verification gaps first.** They are cheap, deterministic
   and measured.
   - **Scope value matching to the queried key's subject.** For each
     sentence, check only the values of keys whose subject is named in
     that sentence, or resolved by link.
   - **Flag a non-abstaining answer to a key with status `unknown`.**
     Report it as `disagrees`, with the note "no evidence for this key".
   - **Recognise hedged restatements of weak memories.** Use the same
     hedge lexicon the contract uses.
   - **Check two-hop answers** against the linked memory's value.
   - **Detect abstention on the whole answer, not the first
     sentence.** An answer that states the established value is not an
     abstention.
   - **Validate on a new held-out suite**, because the current one has
     been read.
2. **Make status visible to C2.** Two options:
   - **Recompile the header so status is explicit**, for example
     "[conflicting with m_x]" or "[superseded]".
   - **Retrain C2 with status-bearing memories and joint
     (multi-memory) compiles.** Per-memory compiles cannot see the
     memory a fact conflicts with.
   - **Cheaper alternative:** in neural mode, deliver memories whose
     status is not `established` as text, and only established facts
     as KV.
   - Measure all of this against the frozen probe suite plus a new
     held-out one.
3. **Gate neural answers with verification by default.** When neural
   verification fails, the service could return the evidence-mode
   answer alongside it. Never silently replace the answer, per the
   addendum.
4. **Expose all ivik-alpha tools to Lisa and the workbench** (the
   deferred spec), with evidence mode as the default.
5. **Add semantic retrieval**, for example a small CPU embedding
   model, with BM25 kept as a fallback. Test on stores of 10³–10⁴
   memories.
6. **Real-extraction study.** Feed Lisa's real conversation-derived
   memories through the contract, locally and opt-in, and measure how
   often subject, attribute and value are filled correctly.
7. **Build Grafana panels** once there is a few weeks of telemetry.
