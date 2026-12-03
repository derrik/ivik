"""Trusted controller metadata. Never import candidate implementations here.

Adding an adapter requires explicit metadata plus a worker-side loader entry;
the controller must not execute adapter code to discover capabilities.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CandidateSpec:
    name: str
    role: str = 'baseline'
    version: str = '1'
    model: str | None = None
    competitive: bool = True
    reports_tokens: bool = False
    instrumented: bool = False
    supports_lifecycle: bool = False

    def unavailable(self, environ):
        if self.name == 'llm':
            if not environ.get('IVIK_LLM_API_KEY'):
                return 'IVIK_LLM_API_KEY not set'
            if not environ.get('IVIK_LLM_MODEL'):
                return 'IVIK_LLM_MODEL not set'
        return None


CANDIDATES = {
    'none': CandidateSpec('none', role='control', instrumented=True, supports_lifecycle=True),
    'grep': CandidateSpec('grep', instrumented=True, supports_lifecycle=True),
    'sqlite-fts': CandidateSpec('sqlite-fts', instrumented=True, supports_lifecycle=True),
    'llm': CandidateSpec('llm', role='optional', reports_tokens=True),
    'probe': CandidateSpec('probe', role='isolation probe', competitive=False),
}

LISTING = [('none', 'control'), ('grep', 'baseline'), ('sqlite-fts', 'baseline'),
           ('llm', 'optional'), ('oracle', 'validation')]
