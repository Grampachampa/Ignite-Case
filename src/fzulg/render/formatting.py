"""Language-aware formatting of amounts, percentages, dates and free text."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

MISSING = "—"
NBSP = "\u00a0"  # amounts and units must not be split across lines ("EUR 1,234", "25 %", "1.234 €")

_MONTHS = {
    "en": [
        "January", "February", "March", "April", "May", "June",
        "July", "August", "September", "October", "November", "December",
    ],
    "de": [
        "Januar", "Februar", "März", "April", "Mai", "Juni",
        "Juli", "August", "September", "Oktober", "November", "Dezember",
    ],
}


def _group(n: int, sep: str) -> str:
    """Group thousands of a whole number with ``sep``."""
    return f"{n:,}".replace(",", sep)


def fmt_number(value: float | int | None, lang: str, decimals: int = 0) -> str:
    """Thousands-grouped number: en ``1,234.5`` / de ``1.234,5``.

    Args:
        value: Number, or None.
        lang: ``"en"`` or ``"de"``.
        decimals: Decimal places.

    Returns:
        The formatted number, or ``—`` for None.
    """
    if value is None:
        return MISSING
    s = f"{float(value):,.{decimals}f}"  # en style
    if lang == "de":
        s = s.replace(",", "\x00").replace(".", ",").replace("\x00", ".")
    return s


def fmt_eur(value: float | int | None, lang: str) -> str:
    """Whole-euro amount: en ``EUR 1,234,567`` / de ``1.234.567 €`` (non-breaking space).

    Args:
        value: Amount in EUR, or None.
        lang: ``"en"`` or ``"de"``.

    Returns:
        The rounded, formatted amount, or ``—`` for None.
    """
    if value is None:
        return MISSING
    n = round(float(value))
    sign = "-" if n < 0 else ""
    if lang == "de":
        return f"{sign}{_group(abs(n), '.')}{NBSP}€"
    return f"{sign}EUR{NBSP}{_group(abs(n), ',')}"


def fmt_pct(value: float | int | None, lang: str) -> str:
    """Percentage given on a 0–100 scale: en ``60%`` / de ``60 %`` (one decimal if needed).

    Args:
        value: Percentage (0–100), or None.
        lang: ``"en"`` or ``"de"``.
    """
    if value is None:
        return MISSING
    v = float(value)
    decimals = 0 if abs(v - round(v)) < 1e-9 else 1
    num = fmt_number(v, lang, decimals)
    return f"{num}{NBSP}%" if lang == "de" else f"{num}%"


def fmt_rate(rate: float | None, lang: str) -> str:
    """Rate given as a fraction (0.25) → ``25%`` / ``25 %``.

    Args:
        rate: Fraction, or None.
        lang: ``"en"`` or ``"de"``.
    """
    return MISSING if rate is None else fmt_pct(rate * 100, lang)


def parse_date(value: str | None) -> date | None:
    """Parse an ISO timestamp to a date in the local time zone.

    Args:
        value: ISO 8601 string (a trailing ``Z`` is accepted), or None.

    Returns:
        The date, or None if empty or unparseable.
    """
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = dt.astimezone()  # show the consultant's local date
    return dt.date()


def fmt_date(value: str | None, lang: str) -> str:
    """ISO timestamp → en ``7 December 2026`` / de ``7. Dezember 2026``.

    Args:
        value: ISO 8601 string, or None.
        lang: ``"en"`` or ``"de"``.

    Returns:
        The formatted date; the input unchanged if unparseable, ``—`` if empty.
    """
    d = parse_date(value)
    if d is None:
        return value or MISSING
    month = _MONTHS["de" if lang == "de" else "en"][d.month - 1]
    return f"{d.day}. {month} {d.year}" if lang == "de" else f"{d.day} {month} {d.year}"


# ---------------------------------------------------------------------------
# Free text → simple blocks (paragraphs and "- " bullet lists)
# ---------------------------------------------------------------------------

_BULLET = re.compile(r"^\s*-\s+")


def text_blocks(text: str | None) -> list[dict[str, Any]]:
    """Split free text into paragraphs and bullet lists. No other markup is interpreted.

    Args:
        text: Text with blank lines between paragraphs and ``"- "`` bullets, or None.

    Returns:
        ``{"type": "p", "lines": [...]}`` blocks (single newlines kept as line breaks) and
        ``{"type": "ul", "items": [...]}`` blocks for consecutive bullet lines.
    """
    if not text:
        return []
    blocks: list[dict[str, Any]] = []
    for chunk in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        current: dict[str, Any] | None = None
        for raw in chunk.split("\n"):
            line = raw.strip()
            if not line:
                continue
            if _BULLET.match(raw):
                item = _BULLET.sub("", raw).strip()
                if current is None or current["type"] != "ul":
                    current = {"type": "ul", "items": []}
                    blocks.append(current)
                current["items"].append(item)
            else:
                if current is None or current["type"] != "p":
                    current = {"type": "p", "lines": []}
                    blocks.append(current)
                current["lines"].append(line)
    return blocks
