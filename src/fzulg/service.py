"""Draft screening, review notes and assembly."""

from __future__ import annotations

from .calc import calculate, combine_eligibility
from .claim_year import check_claim_year
from .llm import LLMClient
from .models import (
    AssessmentMemo,
    FIELD_SPECS,
    CompanyProfile,
    CostCalculation,
    Draft,
    Language,
    LLMSection,
    Note,
)


class DraftBlockedError(ValueError):
    """The draft cannot be generated from the current profile (no description, or claim year too old)."""


def _label(key: str) -> str:
    """Return the English form label for a field key."""
    return FIELD_SPECS[key][1]


def _display(value: object) -> str:
    """Format a field value for a note: ``yes``/``no`` for booleans, thousands separators for numbers."""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, (int, float)):
        return f"{value:,}"
    return str(value)


def system_notes(profile: CompanyProfile, calculation: CostCalculation | None) -> list[Note]:
    """Collect matters for the consultant to check outside the cost breakdown.

    Covers missing values, unconfirmed estimates and implausible headcounts; for claims also the
    claim year, the simplified SME test, the overhead allowance and depreciation.

    Args:
        profile: Intake used for the draft.
        calculation: Claim calculation, or None for an assessment memo (cost-related notes are skipped).

    Returns:
        Notes with ``origin="system"``.
    """
    notes: list[Note] = []
    for key in profile.missing_fields():
        if key == "claim_year" and calculation is not None:
            continue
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
            text="Not included in this estimate: projects started in 2026 or later receive an additional 20% "
            "allowance for overheads. If this project started in 2026 or later, the credit may be higher.",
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

    Args:
        llm: Client for the screening and drafting calls.
        profile: Validated intake. Needs a project description.
        language: Output language (``"en"`` or ``"de"``).

    Returns:
        A ``Draft`` of kind ``"claim"`` (with calculation) or ``"assessment"`` (without).

    Raises:
        DraftBlockedError: If the description is missing or the claim year is outside the window.
        LLMError: If a model call fails.
    """
    if profile.field("project_description").missing:
        raise DraftBlockedError(
            "Add a project description before generating a draft."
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
    """Recompute cost figures from the draft's inputs (never trust figures sent back by the client).

    Args:
        draft: Draft as sent by the browser, possibly edited.

    Returns:
        A copy with a fresh calculation for claims, or with no calculation for assessment memos.
    """
    if draft.kind != "claim":
        return draft.model_copy(update={"calculation": None})
    return draft.model_copy(update={"calculation": calculate(draft.profile)})
