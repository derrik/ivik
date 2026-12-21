# IVIK V0 — Independent Versioned Information and Knowledge

## Intent

Build a standalone, local-first knowledge engine based on the completed IVIK research program.

IVIK provides persistent, mutable, provenance-preserving knowledge to intelligent consumers without requiring a particular language model, knowledge representation or storage architecture.

The canonical architectural guidance is:

https://github.com/derrik/ivik/blob/9b4bb76dbd6e09f077fb82b933a8b1a42bbe3572/docs/research/revised/IVIK-V0-RECOMMENDATION.md

## Desired capabilities

- Durable ingestion and preservation of authoritative source knowledge.
- Versioning, temporal visibility, revision, deletion and provenance.
- Language-aware evidence retrieval with bounded context and replaceable retrieval mechanisms.
- Contextual evidence delivery appropriate to the source material, including conversational exchange framing.
- Separate, explicitly scoped assessment of structured knowledge.
- Clear distinctions between retrieved evidence, assessed knowledge and generated answers.
- Observable, reliable operation suitable for long-running agent integrations.

## Constraints

- Preserve IVIK's independence from Workbench, Anvil and individual LLM providers.
- Evidence retrieval is the default. Free-text retrieval must not imply epistemic certainty.
- Assessment requires explicit structured inputs and declared evidence coverage.
- Original sources remain authoritative. Derived representations must be replaceable and rebuildable.
- No mandatory LLM inference for foundational functionality.
- Follow the final research recommendation regarding optional, experimental and excluded mechanisms.
- Preserve the completed research archive.
- Leave the running IVIK Alpha service and its personal knowledge store untouched.
- Do not reopen the experimental research program as part of implementation.

## Initial assignment

Review the completed research and propose the IVIK V0 architecture, public contracts, implementation milestones and measurable acceptance criteria.

Evaluate which existing IVIK and Alpha components can be reused safely without inheriting research-specific complexity or unsupported architectural assumptions.

Identify consequential design decisions requiring owner input before implementation begins.

## Success

A coherent, independently deployable knowledge engine that faithfully implements the evidence-backed architectural recommendation, with explicit correctness guarantees, reproducible tests, measured operational performance and a clean integration boundary for future consumers such as Lisa.
