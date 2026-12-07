"""Business logic between the API and the LLM: merging extractions, system notes and draft assembly."""

from __future__ import annotations

import math

from .calc import calculate, combine_eligibility
from .llm import LLMClient, SourceDocument
from .models import (
    FIELD_KEYS,
    FIELD_SPECS,
    CompanyProfile,
    CostCalculation,
    Draft,
    ExtractResponse,
    FieldValue,
    Language,
    LLMExtraction,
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


def system_notes(profile: CompanyProfile, calculation: CostCalculation) -> list[Note]:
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
    for w in calculation.warnings:
        notes.append(Note(origin="system", severity="warning", text=w))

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
    if profile.field("project_description").missing:
        raise DraftBlockedError(
            "A project description is required before a draft can be generated. "
            "The AI will not invent one — please provide it or upload a document that describes the project."
        )
    calculation = calculate(profile)
    output = llm.generate_draft(profile, calculation, language)
    reg = profile.value("registered_in_germany")
    eligibility = combine_eligibility(
        reg if isinstance(reg, bool) else None,
        output.rd_assessment.genuine_rd,
        output.rd_assessment.reasoning,
        language,
    )
    notes = system_notes(profile, calculation)
    notes += [Note(origin="llm", text=n) for n in output.notes if n.strip()]
    return Draft(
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
