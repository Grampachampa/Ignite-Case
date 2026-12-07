"""Business logic between the API and the LLM: merging extractions, system notes and draft assembly."""

from __future__ import annotations

import io
import math

from pypdf import PdfReader

from .calc import calculate, check_claim_year, combine_eligibility
from .llm import LLMClient, SourceDocument
from .models import (
    AssessmentMemo,
    FIELD_KEYS,
    FIELD_SPECS,
    CompanyProfile,
    CostCalculation,
    Draft,
    ExtractResponse,
    FieldValue,
    Language,
    LLMExtraction,
    LLMSection,
    Note,
    Source,
)

# Fields the LLM may never estimate (only extract from a source).
# claim_year is the consultant's decision, not something to guess.
NEVER_ESTIMATE = frozenset({"company_name", "company_activity", "project_description", "claim_year"})


class DraftBlockedError(ValueError):
    """The draft cannot be generated from the current profile."""


def _label(key: str) -> str:
    return FIELD_SPECS[key][1]


def _display(value: object) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (int, float)):
        return f"{value:,}"
    return str(value)


def _coerce(key: str, value: object) -> object | None:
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
        num = float(value)  # type: ignore[arg-type]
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

    Extraction (``estimating=False``) yields ``extracted`` values: they are stated in a source, and any
    note only documents a unit/currency conversion or simple derivation. Only the estimation step yields
    ``estimated`` values, which stay out of the headline figures until the consultant confirms them.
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


def system_notes(profile: CompanyProfile, calculation: CostCalculation | None) -> list[Note]:
    """Deterministic notes. ``calculation`` is None for assessment memos (no cost content)."""
    notes: list[Note] = []
    for key in profile.missing_fields():
        notes.append(Note(origin="system", severity="warning", text=f"Missing value: {_label(key)}."))
    for key in profile.estimated_fields():
        f = profile.field(key)
        notes.append(
            Note(
                origin="system",
                severity="warning",
                text=f"{_label(key)} is an unconfirmed AI estimate ({_display(f.value)}): "
                f"{f.estimate_note or 'no explanation given'}",
            )
        )
    employees = profile.value("employees")
    headcount = profile.value("project_headcount")
    if isinstance(employees, (int, float)) and isinstance(headcount, (int, float)) and headcount > employees:
        notes.append(
            Note(
                origin="system",
                severity="warning",
                text=f"Project headcount ({headcount}) exceeds the company's employee count ({employees}).",
            )
        )
    if calculation is None:
        return notes
    for w in calculation.warnings:
        notes.append(Note(origin="system", severity="warning", text=w))

    if calculation.claim_year_message and calculation.claim_year_status != "out_of_window":
        notes.append(Note(origin="system", severity="warning" if calculation.claim_year_status == "missing" else "info",
                          text=calculation.claim_year_message))
    if calculation.sme_status == "sme":
        notes.append(
            Note(
                origin="system",
                text="SME status is based on headcount and revenue only. The full EU SME test also looks at the "
                "balance sheet total and at partner/linked enterprises — verify before applying the 35% rate.",
            )
        )
    notes.append(
        Note(
            origin="system",
            text="Projects started in 2026 or later may qualify for an additional 20% overhead allowance on "
            "personnel costs, which is not included here — check the project start date.",
        )
    )
    if profile.value("depreciation_eur"):
        notes.append(
            Note(
                origin="system",
                text="Depreciation is assumed to relate only to equipment used exclusively for the project.",
            )
        )
    return notes


def generate_draft(llm: LLMClient, profile: CompanyProfile, language: Language) -> Draft:
    """Screen the project first, then write either a claim draft or an assessment memo.

    Screening before drafting matters: asking for a claim first biases the model towards
    finding R&D in it. Not eligible (routine work, or not registered in Germany) -> memo
    without activities or cost figures. Eligible or unsure -> claim draft.
    """
    if profile.field("project_description").missing:
        raise DraftBlockedError(
            "A project description is required before a draft can be generated. "
            "The AI will not invent one — please provide it or upload a document that describes the project."
        )
    year = profile.value("claim_year")
    year_status, year_message = check_claim_year(int(year) if year is not None else None)
    if year_status == "out_of_window":
        raise DraftBlockedError(year_message)
    assessment = llm.assess(profile, language)
    reg = profile.value("registered_in_germany")
    eligibility = combine_eligibility(
        reg if isinstance(reg, bool) else None,
        assessment.genuine_rd,
        assessment.reasoning,
        language,
    )

    if eligibility.verdict == "not_eligible":
        reasons = [eligibility.reasoning]
        memo = llm.generate_memo(profile, language, reasons)
        notes = system_notes(profile, None)
        notes += [Note(origin="llm", text=n) for n in memo.notes if n.strip()]
        return Draft(
            kind="assessment",
            language=language,
            profile=profile,
            project_title=memo.project_title,
            project_summary=LLMSection(
                content=memo.project_summary,
                confidence="strong",
                confidence_reason="Neutral summary of the described project.",
            ),
            assessment=AssessmentMemo(why_not_rd=memo.why_not_rd, what_would_change=memo.what_would_change),
            eligibility=eligibility,
            notes=notes,
        )

    calculation = calculate(profile)
    output = llm.generate_draft(profile, calculation, language, assessment)
    notes = system_notes(profile, calculation)
    if eligibility.genuine_rd == "unsure":
        notes.insert(
            0,
            Note(
                origin="system",
                severity="warning",
                text="R&D character uncertain: the screening could not tell whether this is R&D. "
                + assessment.reasoning,
            ),
        )
    if not output.rd_activities.items:
        notes.append(Note(origin="system", severity="warning", text="No qualifying R&D activities were identified."))
    notes += [Note(origin="llm", text=n) for n in output.notes if n.strip()]
    return Draft(
        kind="claim",
        language=language,
        profile=profile,
        project_title=output.project_title,
        project_summary=output.project_summary,
        technical_uncertainty=output.technical_uncertainty,
        rd_activities=output.rd_activities,
        calculation=calculation,
        eligibility=eligibility,
        notes=notes,
    )


def refresh_calculation(draft: Draft) -> Draft:
    """Recompute cost figures from the draft's inputs (never trust figures sent back by the client)."""
    if draft.kind != "claim":
        return draft.model_copy(update={"calculation": None})
    return draft.model_copy(update={"calculation": calculate(draft.profile)})
