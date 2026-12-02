# ADR 003: Interchangeable Candidate Architecture

## Status

Accepted

## Context

We need to evaluate different information retrieval approaches against our benchmark. The system must:

- Support multiple candidate strategies
- Allow easy addition of new candidates
- Isolate candidates from evaluation logic
- Handle candidate failures gracefully

## Decision

We implemented a `Candidate` interface with the following methods:

- `ingest(corpus_dir, config)`: Load the corpus and prepare for queries
- `answer(question)`: Return an answer string for a question
- `storage_bytes()`: Return storage size used
- `unavailable(environ)`: Check if candidate can run

Built-in candidates:
- `none`: Always returns "unknown" (control)
- `grep`: Basic text search (baseline)
- `sqlite-fts`: Full-text search (baseline)
- `llm`: Optional LLM integration (requires API key)

## Consequences

- Easy to add new candidates
- Evaluation is independent of candidate implementation
- Candidate failures don't stop experiment runs
- Oracle candidate is separate for validation only
