Implement IVIK Phase III.1: frontier intelligence orchestration and end-to-end knowledge-system evaluation.

Preserve all existing benchmark versions, historical artifacts, strict scoring, evidence validation, OS-level candidate isolation and reproducibility guarantees. Make benchmark V3 the default for new experiments while retaining explicit historical reproduction modes.

The purpose of this milestone is to measure the practical value of local knowledge systems when consumed by a frontier language model, rather than treating retrieval passages as final answers.

Implement a provider-independent LLM interface and a trusted, narrowly scoped inference broker that preserves the existing candidate isolation boundary. Candidate workers must not receive API credentials, unrestricted network access, private benchmark information or evaluator access. The inference broker must operate exclusively on explicitly permitted inputs and must not be able to access private evaluation artifacts.

Implement four initial end-to-end candidates:

1. Frontier LLM without access to the knowledge corpus.
2. Frontier LLM with the entire permitted corpus, subject to explicit context limits.
3. Frontier LLM with evidence retrieved by the existing Markdown/ripgrep implementation.
4. Frontier LLM with evidence retrieved by the existing SQLite FTS implementation.

Use equivalent answer instructions, model configurations and generation budgets. Distinguish one-shot retrieval from optional iterative tool-assisted retrieval, and do not combine their results without explicit labeling.

Require the existing atomic answer-or-abstain contract. Record malformed responses, refusals, timeouts and provider failures without silently excluding them from results. Keep retrieval evidence separate from generated answers.

Measure factual answer accuracy, abstention accuracy, evidence recall and precision, complete-path recall, ingestion time, retrieval latency, model latency, end-to-end latency, input and output tokens, tool calls, storage consumption and reported inference costs.

Record exact model identifiers, prompts, decoding settings, provider metadata, raw responses and experiment configuration. Distinguish deterministic dataset reproducibility from stochastic model behavior. Support repeated model trials and offline replay of recorded responses.

Provide configurable provider adapters, a deterministic mock provider for automated tests, explicit experiment budgets and a cost-limited live evaluation mode. Never fabricate live experimental results.

Include automated tests for broker isolation, credential protection, answer parsing, provider errors, budget enforcement, and prevention of ground-truth leakage.

Use development worlds for implementation and debugging, then freeze configurations before conducting a small fresh-world live pilot. Archive actual results and document limitations. If live credentials are unavailable, clearly report that live evaluation remains unexecuted.

Do not implement embeddings, vector databases, knowledge graphs, neural memory, fine-tuning or Workbench integration in this milestone. Establish a trustworthy end-to-end frontier-model baseline first.

IVIK remains a standalone, architecture-neutral knowledge-engine research project.
