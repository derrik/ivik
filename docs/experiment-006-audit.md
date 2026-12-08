# Experiment 006 implementation audit

Reviewed baseline: `b7de1f967384c21f72dea0ee9bbb9d81fb1cf4bb`.
The original reports, frozen configurations and pre-registration remain
unchanged. New measurements are reported separately in the continuation.

## Findings at the reviewed commit

| Finding | Scientific consequence | Continuation action |
| --- | --- | --- |
| Held-out narrative claims are acquired with the grammar that already failed 005G.1. | Zero supported answers cannot distinguish memory architectures. | Reuse the exact archived 005G.2 local-LLM records; compare all storage arms with identical inputs. Keep oracle acquisition a separate ceiling. |
| `BgeStyleEmbedder` always executes sign hashing. `torch_available()` only changes its report label. | A report can claim `torch` without any BGE inference. | New runner uses `TorchModelEmbedder`, executes real forwards, records file hashes, vector checksums, device, dtype and timings. Historical route always reports hash projection. |
| `_pinned_local_model()` climbs one directory too far and returns `None` when the file is absent. | The advertised model-name comparison can silently disappear. | Correct the path; real runner verifies GGUF hash, size, filename, server build and context. |
| Artifact verification accepts any nonempty self-consistent manifest, including placeholder files. | A fake artifact can satisfy the old preflight. | Real runner requires the entire pinned BGE file set and revision, checks file hashes, and successfully loads and executes the transformer. |
| Only `raw-bge` and `connected-local-llm` use the LLM; five other arms use a deterministic reader. | The claimed shared-reader comparison is false. | Separate mechanism-only results from reader results. All arms within the real-reader comparison use the same actual model, prompt, decoder and full question. Historical reports now declare the two actual reader arms. |
| The Weaver reader receives the entity name rather than the question. | Even a functioning model is not told which relation or composition to answer. | Pass the full question; regression-check the public reader projection. |
| The old connected LLM package starts from one-hop adjacency only; the raw-BGE second hop depends on the failed grammar and may exhaust its budget on hop one. | These are not faithful implementations of 005G.2's strongest retrieval baselines. | Reuse 005G.2 BM25 and connected ranking directly in a separate reference comparison. |
| Budget accounting uses whitespace, counts provenance but omits some rendering, and treats a generated memory triple differently. | "256 tokens" is not a common 005G.2 evidence budget. | Count the final complete rendered package with the pinned tokenizer; enforce 256 including metadata and separators. Use identical canonical evidence for the four storage arms. |
| Cached replies contribute their original latency and token usage to current costs. | Warm replay looks like new inference. | Separate current wall time, live service time/tokens, and replayed historical service time/tokens. |
| Local cache keys use a request model alias without a model artifact hash. | The same alias can replay replies from another model or mock. | New cache keys include verified model SHA-256, server build and context, plus a distinct real-run protocol identifier. |
| A failed extraction becomes an empty store; a failed reader becomes an abstention. | Infrastructure failure can improve abstention/deletion scores. | Real runner fails before publishing a completed report on service errors. Malformed completed answers remain incorrect. |
| Dense serialized storage excludes vectors; worker CPU/RSS excludes the model service. | Resource comparisons omit material costs. | Report dense vector bytes and separate embedding/model timings. State clearly which process RSS/CPU is measured; unavailable service RSS/VRAM/CPU remain null. |
| Reusing a document name overwrites its rollback ledger while adding a second matrix contribution. | Replacement and later removal can leave old knowledge in memory. | Remove the old contribution first; cover replacement and final deletion with regression tests. |
| Matrix inference has relation/effective/publication buckets and a growing object vocabulary. | A fixed dimension does not imply fixed total capacity. | Report bucket occupancy, matrix bytes, vocabulary/code cache and rollback metadata; stress same-time buckets. |
| Matrix rollback is exact arithmetic, but a different remaining association can still cross the gate. | Exact state rollback does not prove behavioral forgetting or reliable abstention. | Probe missing keys for existing relations and remove all source records for selected targets; measure returned answers and unrelated changes. |

The original worker boundary does filter questions to `question` and
`as_of` before dispatch. Passing the controller's full probe to
`CandidateProcess.answer` was therefore not an answer-label leak. The
continuation's trusted harness uses an explicit public-field projection as
well. It does not claim to be an adversarial sandbox benchmark.

## Treatment of the old Weaver command

The old `--neural-memory --profile weaver` route is retained for wiring
rehearsal only, behind `IVIK_ALLOW_NEURAL_REHEARSAL=1`. Without that explicit
opt-in it fails before creating scientific artifacts. Its new reports say
`scientific_measurement: false`, disclose the hash embedder and mixed readers,
and distinguish live from replayed work. The complete real-model comparison
is `python -m ivik.runner.memory_weaver`. No old report is relabelled in place.

## Preprint interpretation

The original source is Youngseong Kim, *A Language Model Architecture Whose
Initial Weights an LLM Can Write as Code*, v1, 30 November 2026,
[DOI 10.20944/preprints202611.3172.v1](https://doi.org/10.20944/preprints202611.3172.v1).
It is an unreviewed preprint. Its pretrained sparse-table language model
and its external edit layer are distinct contributions. Section 5 describes
subject-span matching, a final-hidden-state cosine gate, and answer-token
logit injection. It does not describe the additive outer-product memory
implemented in the IVIK pilot.

The inspected public implementation is pinned at
[`970a1fccdac7418212d12cf8ecb7e3737c11b520`, `edit_overlay.py`](https://github.com/Kim-Ai-gpu/wtable-lm/blob/970a1fccdac7418212d12cf8ecb7e3737c11b520/wtable/edit_overlay.py).
It stores per-fact keys and tokens, replaces records by subject/relation,
uses a subject index, and modifies output logits. Its default constructor
threshold differs from the paper's selected experimental threshold; the
continuation explicitly uses the paper's .93 and margin 1.5. A gate firing
forces the stored answer under greedy decoding, so exact-question success
alone is weak evidence. Paraphrase behavior, wrong-relation triggering,
composition, locality, and deletion are essential controls.

The preprint's reported editing comparison is against fine-tuning, LoRA and
table-rule writes. It does not establish superiority to IVIK's exact sparse
lookup, connected evidence, or a sparse logit-injection control. Its streamed
benchmark does not undo edits, so its deletion claim needs a separate
behavioral test. The continuation tests a bounded adaptation on a real
pretrained Qwen model, without reproducing the sparse-table pretraining or
the large editing benchmark.

## Execution deviations and interpretation limits

- Only the Qwen2.5 tokenizer was cached. The pinned 988 MB checkpoint was
  downloaded with `hf download` and run locally on CPU; no paid inference.
- Eight residence facts per split are accompanied by the acquired
  control facts needed for their two-hop paths. All LM edit/context arms
  receive the same resulting record set. Labels evaluate retention of those
  acquired records, not an additional acquisition-quality benchmark.
- The logit layer is an adaptation: decoded subject spans with word
  boundaries in the last 64 tokens, a fixed Qwen QA prompt, final hidden-state
  gating at generation steps, and a separate teacher-forced drift diagnostic.
  It is not a claim of byte-for-byte reproduction of the author's overlay.
- The strong sparse logit control recognizes all declared residence question
  forms. Its paraphrase result is a bounded grammar control, not general
  natural-language understanding. The hidden gate has no such relation parser.
- Synthetic replacement names contain a numeric suffix. The real Qwen4
  reader drops that suffix in both worlds, returning `New Haven`; strict
  update accuracy is consequently zero for every arm despite correct memory
  output. This is a shared reader/label failure, not a matrix-update failure.
  The recorded scoring is not relaxed to hide it.
- The capacity sweep was repeated to retain per-query outcomes and timings
  for replacement/deletion, not to change dimensions, gates or query sets.
  Both executions remain available; the richer trace is the reported one.
- New mechanisms live outside `ivik/candidates` so the frozen 005D candidate
  fingerprint remains unchanged. The executed source archives retain the
  exact files used during the earlier runs, before this packaging move.
- Initial mechanism query timings share a memoized tokenizer counter across
  arms. A post-hoc timing audit uses independent arm-local caches, warms every
  actual query, rotates arm order and checks predictions against the original
  traces. The original timings are preserved; the controlled warm timings
  are used for the report's performance comparison.
- The first LM generation loop performs one unused forward after hitting its
  32-token limit. The actual global counter records all 11,203 calls; 93 are
  those unused calls, absent from the original per-row totals. `analysis.json`
  reconciles the counts. The final loop removes them, and five real-model
  generation checks reproduce the archived tokens exactly. Historical
  latency is preserved rather than estimated again.
