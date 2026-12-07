"""HTML → A4 PDF via headless Chromium (Playwright sync API)."""

from __future__ import annotations

import asyncio
import html as _html
from concurrent.futures import ThreadPoolExecutor

from fzulg.models import Draft

from .context import build_context
from .html import render_html


class PdfRenderError(RuntimeError):
    """Raised when Chromium is unavailable or printing fails."""


_MARGIN = {"top": "16mm", "bottom": "18mm", "left": "15mm", "right": "15mm"}


def _footer(draft: Draft) -> str:
    ctx = build_context(draft)
    L = ctx["L"]
    left = _html.escape(f"{L['doc_title']} · {ctx['company']}")
    return (
        '<div style="width:100%;font-size:7.5pt;color:#7a8293;padding:0 15mm;'
        'font-family:\'Segoe UI\',Arial,sans-serif;display:flex;justify-content:space-between;">'
        f"<span>{left}</span>"
        f'<span>{L["page"]} <span class="pageNumber"></span> {L["of"]} <span class="totalPages"></span></span>'
        "</div>"
    )


def html_to_pdf(html: str, footer_html: str | None = None) -> bytes:
    """Print an HTML string to an A4 PDF. Blocking; must not run inside an event loop."""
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
                    margin=_MARGIN,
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


def render_pdf(draft: Draft) -> bytes:
    """Render the draft to PDF bytes (A4, page numbers in the footer).

    Uses the Playwright *sync* API. If called from a thread that runs an asyncio loop
    (e.g. directly inside an ``async def`` endpoint) the work is moved to a helper thread,
    so it is safe either way - but prefer calling it from a plain ``def`` endpoint.
    """
    html = render_html(draft)
    footer = _footer(draft)
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return html_to_pdf(html, footer)
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(html_to_pdf, html, footer).result()
