"""Business logic between the API and the LLM: merging extractions, system notes and draft assembly."""

from __future__ import annotations

import math

from .calc import calculate, combine_eligibility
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
NEVER_ESTIMATE = frozenset({"company_name", "company_activity", "project_description"})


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
        setattr(result, key, FieldValue(value=value, source=source, estimate_note=note))
        filled.append(key)
    return ExtractResponse(profile=result, filled_fields=filled)


def extract(
    llm: LLMClient,
    documents: list[SourceDocument],
    text: str | None,
    known: CompanyProfile | None,
) -> ExtractResponse:
    extraction = llm.extract(documents, text, known)
    return merge_extraction(known, extraction, estimating=False)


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

    if profile.claim_year == "past":
        notes.append(
            Note(
                origin="system",
                text="Claim is for one of the previous four years. This draft applies the current rules "
                "(70% contractor share, EUR 12M cap, 25%/35% rates); verify the rules that applied in that year.",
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
