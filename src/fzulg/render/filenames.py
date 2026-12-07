"""Filesystem-safe export filenames."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from fzulg.models import Draft

from .formatting import parse_date

_TRANSLIT = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})


def _slug(text: str, max_len: int = 60) -> str:
    text = unicodedata.normalize("NFKD", text.translate(_TRANSLIT)).encode("ascii", "ignore").decode()
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-")
    return text[:max_len].rstrip("-")


def export_filename(draft: Draft, ext: str) -> str:
    """e.g. ``FZulG-Draft_Beispiel-Robotik-GmbH_2026-12-07.pdf`` (ASCII only)."""
    company = draft.profile.value("company_name")
    slug = _slug(str(company)) if company is not None else ""
    d = parse_date(draft.created_at) or date.today()
    ext = re.sub(r"[^A-Za-z0-9]", "", ext.lstrip(".")).lower() or "bin"
    return f"FZulG-Draft_{slug or 'Unknown-Company'}_{d.isoformat()}.{ext}"
