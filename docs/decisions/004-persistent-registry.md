# ADR 004: Persistent Experiment Registry

## Status

Accepted

## Context

We need to track and export experiment results. The system must:

- Store experiment results persistently
- Support listing and querying runs
- Export results in multiple formats (JSON, CSV)
- Handle multiple experiment runs

## Decision

We implemented a registry system that:

- Uses `IVIK_HOME` environment variable for storage location
- Stores each run in `runs/run-NNNN/` directory
- Maintains `registry.jsonl` with one line per run result
- Supports `list-runs` and `export-results` commands

## Consequences

- All experiments are tracked and can be retrieved
- Results can be exported for external analysis
- Run history is maintained across sessions
