# IVIK Charter

## Mission

IVIK is a research laboratory for information retrieval in fictional universes. It provides tools to:

1. Generate deterministic fictional universes with configurable size and mutations
2. Render universes into natural language Markdown corpora
3. Generate benchmark questions across six categories
4. Evaluate candidate retrieval systems (none, grep, sqlite-fts, optional llm, oracle)
5. Persist and export experiment results

## Scope

IVIK is a command-line tool for reproducible research in information retrieval. It supports:

- Seeded world generation with deterministic output
- Markdown corpus rendering without raw entity IDs
- Benchmark question generation with category coverage
- Interchangeable candidate adapters for evaluation
- Persistent experiment registry with machine-readable export

## Constraints

- Python 3 standard library only
- No external dependencies beyond ripgrep (optional for grep candidate)
- No network access required
- Fully deterministic and reproducible results

## Governance

The IVIK project follows the specifications defined in the Anvil framework.
