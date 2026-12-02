# ADR 001: Deterministic Seeded World Generation

## Status

Accepted

## Context

We need to generate fictional universes that are:
- Deterministic: same seed produces identical output
- Configurable: size and mutation count can be adjusted
- Reproducible: experiments can be repeated exactly

## Decision

We implemented a seeded generator using Python's `random.Random(seed)` class. The generator produces:

- Systems with planets, settlements, and characters
- Factions with leaders and members
- Chronological events (leader changes, relocations, control changes)

All randomness is controlled by the seed parameter, ensuring reproducibility.

## Consequences

- Same seed always produces identical worlds
- Different seeds produce different worlds
- World structure is consistent (planets belong to systems, etc.)
