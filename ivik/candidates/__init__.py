"""Lazy adapter loading, invoked only inside the restricted worker.

Importing the trusted base interface (e.g. for the oracle) must not import
ordinary adapter modules as a side effect. Controller discovery uses
``ivik.candidate_specs``; this loader preserves the direct adapter API.
"""

from collections.abc import Mapping
from importlib import import_module

from .base import Candidate

_IMPORTS = {
    'none': ('none', 'NoneCandidate'),
    'grep': ('grep', 'GrepCandidate'),
    'sqlite-fts': ('sqlite_fts', 'SqliteFtsCandidate'),
    'sqlite-bm25': ('bm25', 'SqliteBm25Candidate'),
    'dense-hash': ('dense', 'DenseHashCandidate'),
    'dense-minilm': ('dense', 'DenseMinilmCandidate'),
    'dense-bge-small': ('dense', 'DenseBgeSmallCandidate'),
    'dense-qwen3-0.6b': ('dense', 'DenseQwen3Candidate'),
    'hybrid-hash': ('hybrid', 'HybridHashCandidate'),
    'hybrid-minilm': ('hybrid', 'HybridMinilmCandidate'),
    'hybrid-bge-small': ('hybrid', 'HybridBgeSmallCandidate'),
    'hybrid-qwen3-0.6b': ('hybrid', 'HybridQwen3Candidate'),
    'llm': ('llm', 'LlmCandidate'),
    'probe': ('probe', 'ProbeCandidate'),
    'gated-hash': ('explore', 'GatedHashCandidate'),
    'explore-hash-h1': ('explore', 'ExploreHashH1Candidate'),
    'explore-hash-h2': ('explore', 'ExploreHashH2Candidate'),
    'explore-hash-h3': ('explore', 'ExploreHashH3Candidate'),
    'explore-hash-h4': ('explore', 'ExploreHashH4Candidate'),
    'adjacency-h1': ('explore', 'AdjacencyH1Candidate'),
    'adjacency-h2': ('explore', 'AdjacencyH2Candidate'),
    'adjacency-h3': ('explore', 'AdjacencyH3Candidate'),
    'adjacency-h4': ('explore', 'AdjacencyH4Candidate'),
}


class _CandidateClasses(Mapping):
    def __getitem__(self, name):
        module, attribute = _IMPORTS[name]
        return getattr(import_module('.' + module, __name__), attribute)

    def __iter__(self):
        return iter(_IMPORTS)

    def __len__(self):
        return len(_IMPORTS)


CANDIDATES = _CandidateClasses()


def __getattr__(name):
    for key, (_, attribute) in _IMPORTS.items():
        if attribute == name:
            return CANDIDATES[key]
    raise AttributeError(name)
# (name, role) as listed by list-candidates; oracle lives in ivik.validation.
LISTING = [("none", "control"), ("grep", "baseline"), ("sqlite-fts", "baseline"),
           ("llm", "optional"), ("oracle", "validation")]

__all__ = ["CANDIDATES", "Candidate", "AdjacencyH1Candidate",
           "AdjacencyH2Candidate", "AdjacencyH3Candidate",
           "AdjacencyH4Candidate", "DenseBgeSmallCandidate",
           "DenseHashCandidate", "DenseMinilmCandidate", "DenseQwen3Candidate",
           "ExploreHashH1Candidate", "ExploreHashH2Candidate",
           "ExploreHashH3Candidate", "ExploreHashH4Candidate",
           "GatedHashCandidate",
           "GrepCandidate", "HybridBgeSmallCandidate", "HybridHashCandidate",
           "HybridMinilmCandidate", "HybridQwen3Candidate", "LISTING",
           "LlmCandidate", "NoneCandidate", "ProbeCandidate",
           "SqliteBm25Candidate", "SqliteFtsCandidate"]
