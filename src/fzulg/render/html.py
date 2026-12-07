"""Draft → standalone HTML document (also the source for the PDF)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined, select_autoescape

from fzulg.models import Draft, ExportMode

from .context import build_context

TEMPLATES_DIR = Path(__file__).parent / "templates"


@lru_cache(maxsize=1)
def _env() -> Environment:
    """Return the Jinja environment (autoescaping, strict undefined variables), created once."""
    return Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(enabled_extensions=("html", "jinja"), default=True),
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def render_html(draft: Draft, mode: ExportMode = "review") -> str:
    """Render the draft as a complete, self-contained HTML document (CSS embedded).

    Args:
        draft: Draft to render.
        mode: ``"review"`` adds margin notes and the internal review appendix; ``"clean"`` omits them.

    Returns:
        The HTML document as a string.
    """
    return _env().get_template("draft.html.jinja").render(**build_context(draft, mode))
