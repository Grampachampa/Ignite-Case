"""Extraction, quote verification and estimates for enquiry intake."""

from __future__ import annotations

import io
import math

from pypdf import PdfReader

from .llm import LLMClient, SourceDocument
from .models import (
    FIELD_KEYS,
    FIELD_SPECS,
    CompanyProfile,
    ExtractResponse,
    FieldPrimitive,
    FieldValue,
    LLMExtraction,
    Source,
)


# These fields require source material or consultant input.
NEVER_ESTIMATE = frozenset({"company_name", "company_activity", "project_description", "claim_year"})


def _coerce(key: str, value: FieldPrimitive) -> FieldPrimitive:
    """Coerce an LLM value to the field's type; drop values that are invalid for the form."""
    if value is None:
        return None
    typ = FIELD_SPECS[key][0]
    try:
        if typ is bool:
            return value if isinstance(value, bool) else None
        if typ is str:
            s = str(value).strip()
            return s or None
        if isinstance(value, bool):
            return None
        num = float(value)
        if math.isnan(num) or math.isinf(num) or num < 0:
            return None
        if key == "project_time_share_pct" and num > 100:
            return None
        if key == "claim_year" and (not num.is_integer() or not 1000 <= num <= 9999):
            return None
        return int(round(num)) if typ is int else num
    except (TypeError, ValueError):
        return None


def merge_extraction(
    profile: CompanyProfile | None,
    extraction: LLMExtraction,
    *,
    estimating: bool,
) -> ExtractResponse:
    """Fill only the fields that are missing in ``profile`` from the LLM output.

    Args:
        profile: Existing intake to preserve, or None for a new enquiry.
        extraction: Candidate values returned by the model.
        estimating: Mark added values as estimates and omit source excerpts.

    Returns:
        A copy of the intake and the fields filled by this operation.
    """
    result = profile.model_copy(deep=True) if profile else CompanyProfile()
    filled: list[str] = []
    for key in FIELD_KEYS:
        if not result.field(key).missing:
            continue
        if estimating and key in NEVER_ESTIMATE:
            continue
        item = getattr(extraction, key)
        value = _coerce(key, item.value)
        if value is None:
            continue
        note = (item.estimate_note or "").strip() or None
        if estimating and note is None:
            note = "Estimated by AI (no explanation was given)."
        source = Source.estimated if estimating else Source.extracted
        excerpt = None if estimating else ((item.source_excerpt or "").strip() or None)
        setattr(result, key, FieldValue(value=value, source=source, estimate_note=note, source_excerpt=excerpt))
        filled.append(key)
    return ExtractResponse(profile=result, filled_fields=filled)


def extract(
    llm: LLMClient,
    documents: list[SourceDocument],
    text: str | None,
    known: CompanyProfile | None,
) -> ExtractResponse:
    extraction = llm.extract(documents, text, known)
    result = merge_extraction(known, extraction, estimating=False)
    _drop_unverified_excerpts(result, documents, text)
    return result


def _normalise(text: str) -> str:
    """Ignore line wrapping and other whitespace differences in extracted text."""
    return " ".join(text.split())


def _source_texts(documents: list[SourceDocument], text: str | None) -> list[str]:
    """Return readable source texts individually so an excerpt cannot span documents."""
    parts = [text or ""]
    for doc in documents:
        if doc.media_type == "application/pdf":
            try:
                reader = PdfReader(io.BytesIO(doc.data))
                pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
            except Exception:  # noqa: BLE001 - any parsing problem means we cannot verify
                pdf_text = ""
            parts.append(pdf_text)
        else:
            parts.append(doc.data.decode("utf-8", errors="replace"))
    return [_normalise(part) for part in parts if part.strip()]


def _drop_unverified_excerpts(result: ExtractResponse, documents: list[SourceDocument], text: str | None) -> None:
    """Keep an excerpt only when it occurs in a readable source."""
    sources = _source_texts(documents, text)
    for key in result.filled_fields:
        f = result.profile.field(key)
        if f.source_excerpt and not any(_normalise(f.source_excerpt) in source for source in sources):
            f.source_excerpt = None


def estimate(llm: LLMClient, profile: CompanyProfile) -> ExtractResponse:
    if not profile.missing_fields():
        return ExtractResponse(profile=profile, filled_fields=[])
    extraction = llm.estimate(profile)
    return merge_extraction(profile, extraction, estimating=True)
