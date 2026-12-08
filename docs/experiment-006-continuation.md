# Experiment 006 continuation: results and decision

**Neither tested mechanism demonstrates an advantage over the strong sparse
and connected controls.** The associative matrix loses accuracy, abstention
and behavioral forgetting under matched acquisition, and costs more at the
tested Chronicle scale. The inference-integrated edit layer works on a real
language model, but its hidden-state gate causes substantial relation
confusion. A sparse trigger achieves the same exact/paraphrase recall and
update success without those additional misfires.

This is evidence about these implementations and workloads, not a rejection
of learned memory in general. The original pilot was not capable of deciding
the question: deterministic acquisition failed on held-out narrative language,
and Weaver used mocked reading and hash embeddings. Its results are preserved.

See the [recorded protocol](experiment-006-continuation-protocol.md),
[implementation audit](experiment-006-audit.md), and
[reproducible artifacts](../samples/experiment-006/continuation/README.md).
All new inference ran locally on Weaver; paid inference cost was **$0**.

## 1. Storage mechanisms with identical acquisition

The ten archived 005G.2 held-out worlds were regenerated and every public
document hash was verified against its archived local-LLM extraction store.
The local condition uses those exact acquired records without re-extraction
or oracle repair. Oracle acquisition is a separate evaluator-only ceiling.
Within each condition, every arm receives identical positive/asserted records
for `lives_in`, `controlled_by` and `led_by`, the same acquired aliases,
chronology, queries and 256-token evidence limit.

This isolates storage and traversal using structured public queries and a
common deterministic reader. It does **not** measure narrative acquisition
or natural-language question interpretation. Reusing already studied worlds
makes this a retrospective exploratory comparison, not a new held-out trial.

| Acquired knowledge | Architecture | Direct recall | Two-hop recall | Unavailable-query abstention | Forget target | Unrelated changes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 005G.2 local | Sparse / connected | 86.2% | 79.5% | 92.9% | 10/10 | 0/360 |
| 005G.2 local | Matrix | 83.6% | 75.6% | 70.6% | 8/10 | 4/360 |
| 005G.2 local | Hybrid | 86.0% | 79.5% | 70.0% | 8/10 | 0/360 |
| Oracle ceiling | Sparse / connected | 100% | 100% | 100% | 10/10 | 0/360 |
| Oracle ceiling | Matrix | 96.8% | 91.3% | 73.8% | 8/10 | 7/360 |
| Oracle ceiling | Hybrid | 99.9% | 99.9% | 73.8% | 8/10 | 0/360 |

Each arm/condition has 1,511 supported direct probes, 809 supported two-hop
probes and 340 unavailable probes. All four arms answer the new value after
insertion in 10/10 worlds. Rollback restores the oracle answer in 10/10;
the local condition scores 9/10 because its original knowledge is imperfect.
After erasing every source for the target subject/relation, the matrix still
answers in two worlds. Its exact subtractive rollback is therefore not a
guarantee of behavioral forgetting. The hybrid's abstention-only fallback
cannot repair a confidently wrong matrix answer.

Paired world-cluster bootstrap differences, matrix minus sparse, with 5,000
replicates and the recorded seed:

| Knowledge | Direct recall difference | Two-hop difference | Abstention difference |
| --- | ---: | ---: | ---: |
| Local | −2.65 points [−4.13, −1.35] | −3.83 [−5.71, −2.11] | −22.35 [−27.08, −17.51] |
| Oracle | −3.18 points [−5.32, −1.28] | −8.65 [−15.17, −2.86] | −26.18 [−30.03, −22.97] |

These exploratory intervals describe variation among these ten worlds;
they are not multiplicity-adjusted confirmatory tests. The forgetting
difference is −20 points with a wide interval [−50, 0] for only ten targets.

## 2. Capacity, interference and measured cost

The stress test contains 360 architecture cells: two naming regimes, three
seeds, dimensions 32/64/128, five loads and four architectures. Each load
puts 8–2,048 associations into each of two same-time relation buckets. It
tests direct and composed recall, missing subjects for an existing relation,
replacement, removal and unrelated changes. Raw per-query results are retained.

![Capacity results](../samples/experiment-006/continuation/capacity.png)

At dimension 64 with opaque names, direct recall falls from 100% at load 32
to 87.0% at 128, 10.4% at 512 and 1.0% at 2,048. Two-hop recall falls faster.
Correlated names increase interference. Larger dimensions postpone the
decline; they do not remove it. Sparse and connected controls retain 100%
direct, composed and missing-key accuracy at every tested load.

The matrix also is not a fixed-total-size memory. It allocates a separate
matrix for each relation/effective/publication bucket and retains a growing
output vocabulary, output-code cache and rollback ledger. All those bytes
are included in the continuation's logical state accounting.

The initial query timer included a shared token-count cache, which favored
later arms. A separate audit uses an independent, fully warmed tokenizer
cache per arm, rotates arm order, repeats queries three times and verifies
that predictions/evidence exactly match the original traces:

| Local acquired knowledge | Mean logical state | Median warm query | p95 warm query |
| --- | ---: | ---: | ---: |
| Sparse | 30.3 KB | 0.0022 ms | 0.0037 ms |
| Connected | 30.9 KB | 0.0023 ms | 0.0055 ms |
| Matrix | 600.3 KB | 0.0476 ms | 0.1056 ms |
| Hybrid | 629.1 KB | 0.0480 ms | 0.1072 ms |

These are measured implementation costs on Weaver, not theoretical lower
bounds. Logical state bytes are not process heap/RSS. The matrix has no
measured speed or storage benefit at this scale; high-load storage tradeoffs
must be considered together with its severe recall loss.

## 3. Real Weaver execution

The new runner executes the actual BGE-small transformer on CPU and the
existing Qwen4-35B-A3B Q4_K_M server. It verifies BGE file hashes and revision,
and the GGUF's SHA-256, size, filename, server build and context. BGE vector checksums,
model smoke outputs, exact requests/replies and runtime metadata are archived.
Every reader arm receives the full question and as-of year, the same greedy
reader, and a final rendered evidence string counted with the pinned 005G.2
tokenizer. Maximum observed evidence size is exactly 256 tokens.

The first two archived held-out seeds, selected in their recorded order,
each contribute the original 70 natural-language questions:

| Reference retrieval | Supported answers | Multi-hop answers | Unavailable-query abstention |
| --- | ---: | ---: | ---: |
| Raw BM25 | 58/112 | 11/38 | 20/28 |
| Real BGE | 59/112 | 11/38 | 18/28 |
| Normalized local store | 50/112 | 5/38 | 22/28 |
| Connected local store | 58/112 | 14/38 | 22/28 |
| Connected oracle | 74/112 | 16/38 | 21/28 |

This two-world pilot does not supersede 005G.2's ten-world architecture
comparison. Its purpose is genuine execution and reader/budget parity. The
four memory architectures also receive a separate matched reader evaluation
on direct, composed, absent and lifecycle probes. That small comparison
shows no matrix advantage; its oracle composition score is 4/8 versus 8/8
for sparse/connected. Those structured-query results must not be pooled with
the broader natural-language reference task.

The reader strips the numeric suffix from the synthetic update name
`New Haven <seed>` in both worlds. Therefore every architecture scores 0/2
on strict reader-mediated update even though the memory outputs the exact
new value. The raw responses expose this common formatting failure. Neither
the label nor the scoring was changed to improve the result.

Across 1,276 reader observations there were **657 real calls and 619 exact
cache hits**, 250,378 live input tokens, 8,358 live output tokens and 463.2
seconds of live service latency. Total runner wall time was 518.1 seconds,
including model verification and BGE execution. Cached original latency
(376.4 seconds) is recorded separately and is not new work. BGE embedded
2,868 sentences and 140 queries, with about 14.1 seconds in embedding calls
plus 0.86 seconds for model load/smoke. Server process CPU, peak RSS and VRAM
attribution are null; controller RSS is not presented as model-service memory.

## 4. Actual LM inference with mutable knowledge

The separate proof of concept adapts the preprint's external edit layer to
a real frozen Qwen2.5-0.5B checkpoint, revision
`060db6499f32faf8b98477b0a26969ef7d8b9987`, on CPU. Acquired facts become
subject/relation records with final-hidden-state keys and answer tokens.
During generation the subject gate and cosine threshold decide whether to
raise an answer token's actual logit before greedy sampling. Continuation
also passes through real model forwards. No backbone weights are edited,
and there are zero gradient steps.

Eight acquired residence records from the first development world and eight
from the first held-out world are supplemented by their acquired control
facts, giving 13 and 16 total records. All edit/context arms receive the same
records. The checkpoint parameter hash is identical before and after the
run. There were 11,203 actual model forward calls and 640 answer observations.

| Both splits pooled | Exact recall | Paraphrases | Composition | Wrong-relation extra triggers |
| --- | ---: | ---: | ---: | ---: |
| Unmodified LM | 0/16 | 0/32 | 0/16 | — |
| Sparse trigger + logits | 16/16 | 32/32 | 0/16 | 0/16 |
| Hidden-state gate + logits | 16/16 | 32/32 | 2/16 | 15/16 |
| Connected evidence in prompt | 16/16 | 31/32 | 7/16 | — |

The sparse control recognizes the declared question forms; this is a strong
bounded grammar control, not proof of general paraphrase understanding. The
hidden gate accepts all held-out wrong-relation probes. Its two correct
composition answers fire directly on a control record for the named subject
in erroneous acquired `lives_in` records; they do not demonstrate a new
two-hop reasoning mechanism. Extraction errors remain shared across arms.

Both logit controls answer all six update and all six rollback probes
correctly. Deleting the record restores the exact unmodified output on 6/6
target prompts and leaks the removed answer on 0/6. **Explicit abstention
still scores 0/6**, because this small base model does not reliably say
`UNKNOWN`. Removal disables the overlay's knowledge; it is not an erasure
guarantee for knowledge already present in a pretrained backbone.

Unrelated and near-name outputs remain identical to the base model. The
small teacher-forced drift diagnostic leaves ordinary prose logits unchanged,
including prose mentioning the edited subject, but changes logits in the
same-subject wrong-relation QA context. That diagnostic is not a general
perplexity benchmark.

An accounting audit found 93 unused final forward passes in the first
generation loop when it reached its token limit. The true global counter
already includes them; the original per-row counters do not. The archive
retains both the original measurement and the reconciled accounting in
`analysis.json`. The corrected implementation avoids those calls; five new
real-model checks reproduce the archived output tokens exactly. The original
803.7-second run time is retained rather than replaced with an estimate.

## Decision

Keep sparse and connected knowledge stores as IVIK's default architecture
for these tasks. The tested matrix is less reliable and more expensive;
its fallback helps recall but does not fix false positive answers or
forgetting. The actual LM overlay is a successful feasibility demonstration
of mutable inference-time knowledge. Its recall benefit over an unmodified
LM is fully matched by the sparse control, and the hidden gate has worse
relation selectivity. It provides no demonstrated architectural advantage.

A broader claim would require new worlds, a gate calibrated only on
development data, stronger open-ended paraphrases, multi-relation subject
collisions, larger edit streams, and locality/forgetting controls. None of
those unperformed tests is credited to the present result.
