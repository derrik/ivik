# 005G.2: corrections to 005G.1 infrastructure, and operational notes

005G.1's archived results, code and frozen configuration are unchanged.
`frozen-heldout.json` hashes every `ivik/knowledge/*.py` source. All new
code therefore lives in a separate package, `ivik/acquisition/`, so the
005G.1 frozen run can still be reproduced byte for byte. One existing
file is edited, `ivik/cli.py`: a new `run-acquisition` subcommand. No
existing behaviour changed.

## D1: token budget (the 005G.1 inconsistency)

005G.1 used one token measure to pack and judge packages: the
whitespace-split word count. Every earlier IVIK budget (005D.F and
Chronicle) used the pinned Qwen3 tokenizer. 005G.1 also charged a store
item for its statement plus its sources, but a raw item only for its
sentence, and those counts are not what a reader receives.

005G.2 charges every arm the same way: pinned-Qwen3 tokens of each line
exactly as delivered (`[Year Y] <text>` plus a newline). The package text
is the reader's evidence. 256 whitespace words are about 330 Qwen3 tokens,
so T = 256 is now a tighter budget than in 005G.1, and the absolute levels
are not comparable. Mean tokens per arm are reported over answerable
questions; the 005G.1 report also averaged over them.

## D2: interpretability measurement (the 005G.1 limitation)

005G.1's *interpretable* equalled *complete* by construction, for two
reasons:
- Gold support groups include the antecedent sentence of a pronoun claim.
- The name check accepted any gold name or alias, so the alias mismatch
  Chronicle found (a question that says "Pudei Kogam" over evidence that
  says only "Snoceegle") could not be seen.

005G.2 keeps *complete* for continuity and adds two measures:
- **factual.** The claim-bearing sentence, the last span of a support
  group, is delivered. In the generator a multi-span group is always an
  antecedent or office sentence followed by the claim sentence. It was
  checked on 32 of 32 two-span groups in dev world 1.
- **interpretable.** Factual, and the package names every proof entity.
  When the question names that entity, the package must use the
  question's own form.

With this definition the oracle evidence is no longer trivially
interpretable: in dev world 1 it is complete for 1.000 of questions and
interpretable for 0.929. Name matching is still a case-folded,
word-bounded text check and can credit an accidental mention. Whether the
measure predicts answers is tested directly through accuracy by evidence
class.

## D3: LLM study-runner integration

005G.1's LLM extractors could run only through `render-corpus --acquire`.
The study runner never used them, and their instruction named no
predicates. 005G.2 adds the following:

- **Schema-guided prompt.** The prompt gives the store's ontology. Its
  version, text and schema are hashed into the frozen configuration.
- **Validation unchanged.** Every claim must still quote a sentence of the
  document (S6). It must now also name only things the document mentions:
  a name-grounding check.
- **Reply cache.** Every model call is stored under its request hash,
  together with tokens, latency and model identity. `--replay` re-runs a
  finished run with live calls forbidden, and the replays of the dev pilot
  (ga-0002) and of the held-out run (ga-0004) reproduced every result
  row and report line. Only the bookkeeping fields differ: live/cached
  flags (`read_live`, `calls_live`) and wall times (`wall_ms`).
- **Local backend.** The local llama.cpp server, with model identity
  pinned by the GGUF sha256.
- **Paid backend.** Claude through the existing credential-isolating
  broker, with a per-call worst-case reservation, a stage cap and a
  cumulative ledger. It is implemented and unit-tested against a fake
  broker, but has never been called live.
- **Matched paid arms.** `--worlds-of` runs paid arms on the same frozen
  held-out worlds as the local run.

## D4: frontier extractor endpoint

005G.1's `FrontierExtractor` speaks `openai-chat`. It is left untouched as
part of the frozen 005G.1 code. 005G.2 calls Claude through
`anthropic-messages`, the same path as 005D.F.

## Operational notes

- **Interpreter.** Every command ran with
  `~/.local/share/ivik/embeddings-venv/bin/python`, which has the
  tokenizer and torch for BGE on CPU. This is the same choice as 005D.F
  deviation F2.
- **Local model.** The model was served by the owner's running
  `coder.service`:
  - Qwen4-35B-A3B Q4_K_M;
  - llama.cpp `b0-fac2b1567`;
  - one slot, 131k context.

  It was not restarted or reconfigured. Anvil had no running jobs.
- **Session loss.** A session restart killed the first launch of the dev
  pilot while it was still hashing the model file, before any world. It
  was relaunched unchanged.
