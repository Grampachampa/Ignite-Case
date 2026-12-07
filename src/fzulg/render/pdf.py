"""HTML → A4 PDF via headless Chromium (Playwright sync API)."""

from __future__ import annotations

import asyncio
import html as _html
from concurrent.futures import ThreadPoolExecutor

from fzulg.models import Draft, ExportMode

from .context import build_context, normalise_mode
from .html import render_html


class PdfRenderError(RuntimeError):
    """Raised when Chromium is unavailable or printing fails."""


# Review copy: 174 mm text block = main column + 8 mm gutter + 44 mm note column.
# Clean copy: single 150 mm column.
_MARGINS: dict[str, dict[str, str]] = {
    "review": {"top": "20mm", "bottom": "20mm", "left": "18mm", "right": "18mm"},
    "clean": {"top": "20mm", "bottom": "20mm", "left": "30mm", "right": "30mm"},
}


def _footer(draft: Draft, mode: ExportMode) -> str:
    """Build Chromium's footer template: disclaimer on the left, page numbers on the right."""
    ctx = build_context(draft, mode)
    L = ctx["L"]
    side = _MARGINS[ctx["mode"]]["left"]
    return (
        f'<div style="box-sizing:border-box;width:100%;padding:0 {side};'
        "font-size:7pt;color:#737a87;font-family:'Segoe UI',Calibri,Arial,sans-serif;"
        '-webkit-print-color-adjust:exact;">'
        '<div style="display:flex;justify-content:space-between;gap:12px;padding-top:5px;'
        'border-top:0.5pt solid #d3d7de;">'
        f"<span>{_html.escape(ctx['footer'])}</span>"
        f'<span>{L["page"]} <span class="pageNumber"></span> {L["of"]} <span class="totalPages"></span></span>'
        "</div></div>"
    )


def html_to_pdf(html: str, footer_html: str | None = None, margin: dict[str, str] | None = None) -> bytes:
    """Print an HTML string to an A4 PDF. Blocking; must not run inside an event loop.

    Args:
        html: Complete HTML document.
        footer_html: Chromium footer template, or None for no header and footer.
        margin: Page margins as CSS lengths (``top``, ``bottom``, ``left``, ``right``). Defaults to the
            review-copy margins.

    Returns:
        The PDF bytes.

    Raises:
        PdfRenderError: If Chromium is not installed or printing fails.
    """
    from playwright.sync_api import Error as PlaywrightError
    from playwright.sync_api import sync_playwright

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content(html, wait_until="load")
                page.emulate_media(media="print")
                return page.pdf(
                    format="A4",
                    print_background=True,
                    margin=margin or _MARGINS["review"],
                    display_header_footer=footer_html is not None,
                    header_template="<span></span>",
                    footer_template=footer_html or "<span></span>",
                )
            finally:
                browser.close()
    except PlaywrightError as exc:
        hint = ""
        if "Executable doesn't exist" in str(exc):
            hint = " Chromium is not installed - run `uv run python -m playwright install chromium`."
        raise PdfRenderError(f"PDF rendering failed: {exc}.{hint}") from exc


def render_pdf(draft: Draft, mode: ExportMode = "review") -> bytes:
    """Render the draft to PDF bytes (A4, disclaimer and page numbers in the footer).

    Uses the Playwright *sync* API. If called from a thread that runs an asyncio loop
    (e.g. directly inside an ``async def`` endpoint) the work is moved to a helper thread,
    so it is safe either way - but prefer calling it from a plain ``def`` endpoint.

    Args:
        draft: Draft to render.
        mode: ``"review"`` (two-column layout with margin notes and appendix) or ``"clean"``.

    Returns:
        The PDF bytes.

    Raises:
        PdfRenderError: If Chromium is not installed or printing fails.
    """
    mode = normalise_mode(mode)
    html = render_html(draft, mode)
    footer = _footer(draft, mode)
    margin = _MARGINS[mode]
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return html_to_pdf(html, footer, margin)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(html_to_pdf, html, footer, margin).result()
