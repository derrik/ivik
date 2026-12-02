# ADR 002: Template Renderer Interface

## Status

Accepted

## Context

We need to convert the structured world data into natural language Markdown files. The renderer must:

- Produce human-readable content without raw entity IDs
- Be deterministic and reproducible
- Allow easy extension for different rendering strategies

## Decision

We implemented a `Renderer` interface with a `TemplateRenderer` that:

- Takes world entities and generates Markdown documents
- Uses templates to produce consistent narrative text
- Outputs one file per entity (system, planet, settlement, character, faction, event)

The interface allows for future renderers (e.g., narrative style, bullet points, etc.)

## Consequences

- TemplateRenderer provides consistent, readable output
- Interface design enables future rendering strategies
- No entity IDs appear in rendered output
