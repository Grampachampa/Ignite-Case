"""Filesystem-safe export filenames."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from fzulg.models import Draft, ExportMode

from .context import normalise_mode
from .formatting import parse_date

_TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def _slug(text: str, max_len: int = 60) -> str:
    """ASCII slug: umlauts transliterated, other characters dropped, runs of separators become ``-``."""
    text = unicodedata.normalize("NFKD", text.translate(_TRANSLIT)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text[:max_len].rstrip("-")


def export_filename(draft: Draft, ext: str, mode: ExportMode = "review") -> str:
    """Build the download filename, e.g. ``FZulG-Draft_Beispiel-Robotik-GmbH_2026-12-07_review.pdf``.

    Args:
        draft: The draft; assessment memos get the prefix ``FZulG-Assessment``.
        ext: File extension, with or without the dot.
        mode: ``"review"`` or ``"clean"``, appended to the name.

    Returns:
        An ASCII-only filename.
    """
    company = draft.profile.value("company_name")
    slug = _slug(str(company)) if company is not None else ""
    d = parse_date(draft.created_at) or date.today()
    ext = re.sub(r"[^A-Za-z0-9]", "", ext.lstrip(".")).lower() or "bin"
    prefix = "FZulG-Assessment" if draft.kind == "assessment" else "FZulG-Draft"
    return f"{prefix}_{slug or 'Unknown-Company'}_{d.isoformat()}_{normalise_mode(mode)}.{ext}"
