"""Corpus rendering: Renderer interface and deterministic template renderer."""

from .base import RenderError, Renderer, corpus_hash, write_corpus
from .template import TemplateRenderer


def _narrative(*args, **kwargs):
    # Imported lazily: ivik.narrative builds on ivik.render.base.
    from ivik.narrative.render import NarrativeRenderer
    return NarrativeRenderer(*args, **kwargs)


RENDERERS = {"template": TemplateRenderer, "narrative": _narrative}


def get_renderer(name):
    try:
        return RENDERERS[name]()
    except KeyError:
        raise RenderError("unknown renderer: %s" % name) from None


__all__ = ["RENDERERS", "RenderError", "Renderer", "TemplateRenderer",
           "corpus_hash", "get_renderer", "write_corpus"]
