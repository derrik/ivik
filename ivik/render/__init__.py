"""Corpus rendering: Renderer interface and deterministic template renderer."""

from .base import RenderError, Renderer, corpus_hash, write_corpus
from .template import TemplateRenderer

RENDERERS = {"template": TemplateRenderer}


def get_renderer(name):
    try:
        return RENDERERS[name]()
    except KeyError:
        raise RenderError("unknown renderer: %s" % name) from None


__all__ = ["RENDERERS", "RenderError", "Renderer", "TemplateRenderer",
           "corpus_hash", "get_renderer", "write_corpus"]
