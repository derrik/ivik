# Experiment 006 continuation: protocol recorded before execution

The b7de1f967384c21f72dea0ee9bbb9d81fb1cf4bb pilots remain historical
artifacts. This continuation is exploratory and retrospective: 005G.2's ten
held-out worlds and local extraction stores have already been evaluated.
There is no new claim of an untouched test set or a powered superiority test.
No paid inference is authorized or implemented by the continuation runners.

## A. Isolate storage and recall

Load the archived 005G.2 local-LLM stores without re-extracting. Regenerate
their public corpora and evaluator annotations from the archived seeds;
verify every document hash against the acquired store. Build a separate
oracle-acquisition ceiling with the existing evaluator. Never use that
ceiling to correct the local acquisition condition. Both conditions apply
the same positive/asserted filter for the three original memory relations:
`lives_in`, `controlled_by`, `led_by`. All arms receive byte-identical claims,
aliases, chronology and query inputs within each condition.

Compare exact sparse subject/relation lookup, connected adjacency traversal,
the original additive sign-encoded matrix (64 dimensions, seed 66,
confidence .55, margin .25), and its abstention-only connected fallback.
Use one explicit query representation and one deterministic temporal reader
for this mechanism experiment; do not test narrative parsing here. Count
canonical evidence with the pinned 005G.2 tokenizer, including metadata and
separators, at a 256-token cap. A candidate receives only the query fields,
not gold answers, proofs, annotations or category labels. Report direct,
two-hop, temporal and absent-query results, with numerator/denominator.

Queries cover canonical subjects at years 0, 5, 10 and 20 plus two-hop
residence/control and absent subjects with an existing relation. Independent
oracle claims determine expected answers. Local acquisition errors remain
in the scores. Alias mapping is derived only from the selected input store.

Lifecycle probes: insert a new dated value for one existing subject, remove
that insertion (rollback), then erase all evidence for the target
subject/relation. Report updated answer, restored answer, erased-answer
abstention, stale-answer leakage, historical behavior and changes to a fixed
set of unrelated queries. Distinguish exact rollback from behavioral
forgetting. Keep output vocabulary shared with retained facts where possible.

Capacity stress: 8, 32, 128, 512 and 2,048 same-time associations per relation;
dimensions 32, 64 and 128; seeds 11, 29 and 47. Include correlated names,
two-hop paths, missing keys for an existing relation, update, deletion and
unrelated-change probes. Gates are not retuned after observing results.
Report load per bucket, total matrix bytes, vocabulary and rollback metadata,
lookup latency and storage for all architectures. The matrix is not a fixed
total-capacity memory: relation/time buckets and vocabulary grow with data.

Use paired world-cluster percentile bootstrap intervals (5,000 replicates,
seed 20261207) for architecture differences. Synthetic seeds are separate
clusters. Small or deterministic ceilings do not establish general superiority.

## B. Genuine Weaver reader comparison

Run the real pinned BGE-small transformer and the local pinned 005G.2 Qwen4
GGUF. Verify files and execute inference; dependency presence is insufficient.
Use CPU BGE to avoid disturbing the existing GPU server. Reuse the 005G.2
BM25 and connected retrieval code as strong reference arms. All arms call
the same greedy local reader with the full question and as-of input.
Use the same pinned tokenizer and a measured 256-token package limit.

Bound this pilot to the first two archived held-out seeds in recorded order.
Run all 70 original questions for raw BM25, real BGE, normalized and connected
local stores, and connected oracle. Also run the four isolated memory arms
on a fixed subset of their direct, composition, absent and lifecycle probes,
with identical canonical evidence formatting. Keep the natural-language
retrieval comparison distinct from the structured-query mechanism test.

Retain exact requests/replies and per-call outcomes. Cache keys include the
model artifact identity and decoding settings. Separate current wall time,
live service time, cached historical service time, live token usage and
replayed usage. Failed calls stop scientific reporting; they are not scored
as abstention. Record hardware, software, model hashes, process RSS/CPU and
state bytes; report unavailable server resource readings as null. Publish
only completed reports, with hashes of code, inputs, protocol and traces.

## C. Bounded inference-integrated proof of concept

Revisit Kim's preprint v1, especially section 5, and the public implementation.
Its external edit layer stores subject spans, final hidden-state keys and
answer tokens, gates with cosine similarity and changes next-token logits.
It is separate from both its pretrained sparse-table LM and IVIK's matrix.

Use the already cached Qwen2.5-0.5B base model on CPU. Freeze weights and run
real forward passes, with no gradient steps. Implement a bounded adaptation:
subject in the last 64 tokens, cosine gate .93, output logit margin 1.5,
and answer-token continuation through the model's greedy decoder. Record
every firing, score and changed token. Query-time code must never receive
expected answers. Model/record deletion must change inference, not just disk.

Compare unmodified LM, exact sparse-trigger logit injection, hidden-key
injection and connected evidence in the prompt, using identical acquired
facts. Select at most eight unique unambiguous residence facts from the first
005G.2 dev world, and eight from the first held-out world. Use separate query
templates for exact recall, paraphrase, same-subject wrong relation,
unrelated/near-name subjects, and composition. Measure insert/update/rollback/
delete, and base-output restoration after deletion. Preserve same-subject
wrong-relation failures. No threshold tuning on held-out prompts. Report
token likelihood drift on a fixed small text set with and without edited
subjects, not a general perplexity benchmark. The adaptation and small base
model limit conclusions; it does not replicate the preprint's training or
10,000-edit benchmark.

## Artifacts and decision

Write new artifacts under `samples/experiment-006/continuation/`; never
overwrite the pilots. Runtime caches and large regenerated worlds go under
`.ivik_home/experiment-006-continuation/`. Archive enough inputs and hashes
to replay without paid calls. Report whether an observed benefit survives
matched acquisition, reader, evidence and locality controls, alongside costs
and limitations. A successful integration is not itself an architectural win.
