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
    """Coerce a model value to the field's type, dropping values the form would reject.

    Args:
        key: Field key from ``FIELD_SPECS``.
        value: Raw value from the model.

    Returns:
        The coerced value, or None if it is missing or invalid (negative, over 100 %, not a year...).
    """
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

    Values the consultant or an earlier upload already supplied are never overwritten.

    Args:
        profile: Existing intake to preserve, or None for a new enquiry.
        extraction: Candidate values returned by the model.
        estimating: True for estimates: values are marked ``estimated``, source excerpts are dropped
            and ``NEVER_ESTIMATE`` fields are skipped. False for extraction from sources.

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
    """Extract fields from uploaded documents and/or pasted text.

    Quotes that cannot be found in the readable source text are removed, so a quote shown to the
    consultant is always verbatim.

    Args:
        llm: Client used for the extraction call.
        documents: Uploaded PDF or text files.
        text: Pasted text, or None.
        known: Existing intake when filling gaps from another document, or None for a new enquiry.

    Returns:
        The merged intake and the keys of the fields this call filled.

    Raises:
        LLMError: If the model call fails.
    """
    extraction = llm.extract(documents, text, known)
    result = merge_extraction(known, extraction, estimating=False)
    _drop_unverified_excerpts(result, documents, text)
    return result


def _normalise(text: str) -> str:
    """Collapse all whitespace to single spaces so line wrapping doesn't break quote matching."""
    return " ".join(text.split())


def _source_texts(documents: list[SourceDocument], text: str | None) -> list[str]:
    """Return each source's normalised text separately, so a quote cannot span two documents.

    Args:
        documents: Uploaded files; PDF text is read with pypdf (unreadable PDFs yield nothing).
        text: Pasted text, or None.

    Returns:
        Normalised, non-empty source texts.
    """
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
    """Remove, in place, every quote on a newly filled field that does not occur in any source.

    Args:
        result: Extraction result to clean.
        documents: Uploaded files the quotes should come from.
        text: Pasted text, or None.
    """
    sources = _source_texts(documents, text)
    for key in result.filled_fields:
        f = result.profile.field(key)
        if f.source_excerpt and not any(_normalise(f.source_excerpt) in source for source in sources):
            f.source_excerpt = None


def estimate(llm: LLMClient, profile: CompanyProfile) -> ExtractResponse:
    """Ask the model to estimate the missing fields and mark the results as unconfirmed estimates.

    Args:
        llm: Client used for the estimate call.
        profile: Current intake. If nothing is missing, it is returned unchanged without a model call.

    Returns:
        The intake with estimates added and the keys of the fields this call filled.

    Raises:
        LLMError: If the model call fails.
    """
    if not profile.missing_fields():
        return ExtractResponse(profile=profile, filled_fields=[])
    extraction = llm.estimate(profile)
    return merge_extraction(profile, extraction, estimating=True)
