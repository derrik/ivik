"""Provider-independent LLM inference.

Everything in this package except :mod:`.client` is copied into the isolated
broker process, so it must use only the standard library and relative imports
and must never import evaluator, validation or registry code.
"""
