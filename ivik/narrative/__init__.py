"""V4-narrative track: world overlay, linguistic families and renderer.

Everything here reads a canonical ``world.json`` dictionary and never
modifies it; the V3 template renderer and generator are untouched.
"""

from .render import (LEVELS, RENDERER_VERSION, NarrativeRenderer,
                     NarrativeSettings, render_narrative, write_annotations)

__all__ = ["LEVELS", "RENDERER_VERSION", "NarrativeRenderer",
           "NarrativeSettings", "render_narrative", "write_annotations"]
