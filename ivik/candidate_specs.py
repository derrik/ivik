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
        # Retrieval candidates: trusted registry metadata, no adapter import.
        from ivik.retrieval.registry import unavailable_reason
        return unavailable_reason(self.name, environ)


CANDIDATES = {
    'none': CandidateSpec('none', role='control', instrumented=True, supports_lifecycle=True),
    'grep': CandidateSpec('grep', instrumented=True, supports_lifecycle=True),
    'sqlite-fts': CandidateSpec('sqlite-fts', instrumented=True, supports_lifecycle=True),
    'sqlite-bm25': CandidateSpec('sqlite-bm25', instrumented=True, supports_lifecycle=True),
    'dense-hash': CandidateSpec('dense-hash', instrumented=True, supports_lifecycle=True),
    'dense-minilm': CandidateSpec('dense-minilm', instrumented=True, supports_lifecycle=True),
    'dense-bge-small': CandidateSpec('dense-bge-small', instrumented=True, supports_lifecycle=True),
    'dense-qwen3-0.6b': CandidateSpec('dense-qwen3-0.6b', instrumented=True, supports_lifecycle=True),
    'hybrid-hash': CandidateSpec('hybrid-hash', instrumented=True, supports_lifecycle=True),
    'hybrid-minilm': CandidateSpec('hybrid-minilm', instrumented=True, supports_lifecycle=True),
    'hybrid-bge-small': CandidateSpec('hybrid-bge-small', instrumented=True, supports_lifecycle=True),
    'hybrid-qwen3-0.6b': CandidateSpec('hybrid-qwen3-0.6b', instrumented=True, supports_lifecycle=True),
    'llm': CandidateSpec('llm', role='optional', reports_tokens=True),
    'probe': CandidateSpec('probe', role='isolation probe', competitive=False),
    # Explorers (Experiment 005): local, deterministic, lifecycle-capable.
    'gated-hash': CandidateSpec('gated-hash', instrumented=True,
                                supports_lifecycle=True),
    **{('explore-hash-h%d' % _h): CandidateSpec('explore-hash-h%d' % _h,
                                                instrumented=True,
                                                supports_lifecycle=True)
       for _h in (1, 2, 3, 4)},
    **{('adjacency-h%d' % _h): CandidateSpec('adjacency-h%d' % _h,
                                             instrumented=True,
                                             supports_lifecycle=True)
       for _h in (1, 2, 3, 4)},
    **{('graph-h%d' % _h): CandidateSpec('graph-h%d' % _h,
                                         instrumented=True,
                                         supports_lifecycle=True)
       for _h in (1, 2, 3, 4)},
    **{('hybrid-graph-hash-h%d' % _h): CandidateSpec(
           'hybrid-graph-hash-h%d' % _h, instrumented=True,
           supports_lifecycle=True) for _h in (1, 2, 3, 4)},
}

def spec_for(name):
    """Spec of a candidate or pathfinder name (KeyError when unknown).

    Pathfinders are composed names and deliberately not entries of
    ``CANDIDATES``, so commands that do not support them keep rejecting them.
    """
    if name in CANDIDATES:
        return CANDIDATES[name]
    from ivik.retrieval.registry import parse_pathfinder
    parts = parse_pathfinder(name)
    if parts is None:
        raise KeyError(name)
    model = parts[1] if parts[1] in ('hash', 'minilm') else None
    return CandidateSpec(name, model=model, instrumented=True,
                         supports_lifecycle=True)


LISTING = [('none', 'control'), ('grep', 'baseline'), ('sqlite-fts', 'baseline'),
           ('llm', 'optional'), ('oracle', 'validation')]
