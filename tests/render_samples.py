"""Hand-built sample drafts for render tests (no LLM, no calc module involved).

Figures follow the calc contract: unconfirmed AI estimates are excluded from the headline
figures (counted as 0) and only appear in ``CostCalculation.scenario``.
"""

from __future__ import annotations

from fzulg.models import (
    AssessmentMemo,
    CompanyProfile,
    CostCalculation,
    CostScenario,
    Draft,
    Eligibility,
    FieldValue,
    LLMActivities,
    LLMSection,
    Note,
    RDActivity,
    Source,
)

CREATED_AT = "2026-12-07T10:15:00+00:00"
CAP = 12_000_000.0


def _u(v):
    return FieldValue(value=v, source=Source.user)


def _x(v, excerpt=None):
    return FieldValue(value=v, source=Source.extracted, source_excerpt=excerpt)


def _est(v, note):
    return FieldValue(value=v, source=Source.estimated, estimate_note=note)


def sample_profile(*, sme_unknown: bool = False, estimates: bool = False, registered: bool = True) -> CompanyProfile:
    return CompanyProfile(
        company_name=_x("Beispiel Robotik GmbH"),
        registered_in_germany=_u(registered),
        company_activity=_x("Develops machine-vision guided robot cells for bin picking in automotive supply chains."),
        employees=FieldValue() if sme_unknown else _x(48, "We currently employ 48 people"),
        annual_revenue_eur=FieldValue() if sme_unknown else _x(7_500_000.0),
        project_description=_x(
            "Robust 6-DoF pose estimation of highly reflective metal parts in cluttered bins.\n\n"
            "Existing structured-light methods fail on specular surfaces; it is unclear whether "
            "polarisation imaging combined with learned priors can reach 0.5 mm accuracy."
        ),
        project_headcount=_x(6),
        project_time_share_pct=_est(70.0, "Estimated from the stated team size and project plan (6 of 8 engineers)."),
        personnel_costs_eur=_u(480_000.0),
        contractor_costs_eur=(
            FieldValue()
            if sme_unknown
            else _est(120_000.0, "Typical external lab budget for a project of this size.")
            if estimates
            else _x(120_000.0)
        ),
        depreciation_eur=(
            _est(25_000.0, "Assumed 5-year straight-line depreciation of a EUR 125,000 test rig.")
            if sme_unknown or estimates
            else _u(25_000.0)
        ),
        claim_year=_x(2023, "claim for the 2023 tax year") if sme_unknown else _u(2026),
    )


def _calc(
    personnel: float,
    contractors: float,
    depreciation: float,
    sme_status: str,
    *,
    missing: list[str] | None = None,
    estimated: list[str] | None = None,
    scenario: CostScenario | None = None,
    confidence: str = "strong",
    reason: str = "All inputs were provided by the consultant or stated in source documents.",
    warnings: list[str] | None = None,
) -> CostCalculation:
    contractor_eligible = contractors * 0.7
    before = personnel + contractor_eligible + depreciation
    eligible = min(before, CAP)
    rate = {"sme": 0.35, "not_sme": 0.25}.get(sme_status)
    return CostCalculation(
        personnel_costs=personnel,
        contractor_costs=contractors,
        contractor_eligible=contractor_eligible,
        depreciation=depreciation,
        eligible_before_cap=before,
        cap=CAP,
        cap_applied=before > CAP,
        eligible_costs=eligible,
        sme_status=sme_status,
        rate=rate,
        tax_credit=eligible * rate if rate is not None else None,
        tax_credit_if_sme=eligible * 0.35,
        tax_credit_if_not_sme=eligible * 0.25,
        missing_inputs=missing or [],
        estimated_inputs=estimated or [],
        scenario=scenario,
        warnings=warnings or [],
        confidence=confidence,
        confidence_reason=reason,
    )


def _scenario(eligible: float, sme_status: str) -> CostScenario:
    rate = {"sme": 0.35, "not_sme": 0.25}.get(sme_status)
    return CostScenario(
        eligible_costs=eligible,
        cap_applied=False,
        sme_status=sme_status,
        rate=rate,
        tax_credit=eligible * rate if rate is not None else None,
        tax_credit_if_sme=eligible * 0.35,
        tax_credit_if_not_sme=eligible * 0.25,
    )


def sample_calculation(*, sme_unknown: bool = False, estimates: bool = False) -> CostCalculation:
    if sme_unknown:
        # contractor costs missing, depreciation an unconfirmed estimate -> headline 480,000
        return _calc(
            480_000.0, 0.0, 0.0, "unknown",
            missing=["contractor_costs_eur", "employees", "annual_revenue_eur"],
            estimated=["depreciation_eur"],
            scenario=_scenario(505_000.0, "unknown"),
            confidence="weak",
            reason="One or more cost components are missing and were counted as 0.",
            warnings=["Missing cost inputs counted as 0: Contractor costs (EUR)."],
        )
    if estimates:
        # contractor costs + depreciation unconfirmed -> headline 480,000, scenario 589,000
        return _calc(
            480_000.0, 0.0, 0.0, "sme",
            estimated=["contractor_costs_eur", "depreciation_eur"],
            scenario=_scenario(589_000.0, "sme"),
            confidence="weak",
            reason="Some cost components are unconfirmed AI estimates and are not yet counted.",
            warnings=["Unconfirmed AI estimates are excluded from the figures until confirmed."],
        )
    return _calc(480_000.0, 120_000.0, 25_000.0, "sme")  # 589,000 eligible, 206,150 credit


ACTIVITIES = [
    RDActivity(
        activity="Polarisation imaging pipeline",
        description="Design and evaluate a capture pipeline that recovers surface normals of specular parts.",
        maps_to="Failure of structured light on reflective surfaces",
    ),
    RDActivity(
        activity="Learned shape priors",
        description="Train models that complete partial geometry from CAD data.\n\nSystematic ablation on three part families.",
        maps_to="0.5 mm accuracy target",
    ),
    RDActivity(
        activity="Calibration method",
        description="Develop a joint calibration of polarisation camera and robot.",
        maps_to="Hand-eye calibration error budget",
    ),
]


def sample_draft(
    *,
    language: str = "en",
    sme_unknown: bool = False,
    estimates: bool = False,
    no_activities: bool = False,
    rd_unsure: bool = False,
) -> Draft:
    de = language == "de"
    rd = "unsure" if (rd_unsure or sme_unknown) else "yes"
    return Draft(
        created_at=CREATED_AT,
        kind="claim",
        language=language,
        profile=sample_profile(sme_unknown=sme_unknown, estimates=estimates),
        project_title=(
            "Polarisationsbasierte Lageerkennung spiegelnder Bauteile"
            if de
            else "Polarisation-based pose estimation for reflective parts"
        ),
        project_summary=LLMSection(
            content=(
                "Beispiel Robotik develops a vision system that locates shiny metal parts in bins.\n\n"
                "The project combines:\n"
                "- polarisation cameras\n"
                "- learned shape priors\n"
                "- a new calibration procedure"
            ),
            confidence="strong",
            confidence_reason="Project goals and approach are clearly described in the source.",
        ),
        technical_uncertainty=LLMSection(
            content=(
                "It is not known whether sub-millimetre accuracy is achievable on specular surfaces.\n"
                "No published method reports this for cluttered bins."
            ),
            confidence="needs_review",
            confidence_reason="The accuracy target is stated, but the state of the art is not referenced.",
        ),
        rd_activities=LLMActivities(
            items=[] if no_activities else [a.model_copy() for a in ACTIVITIES],
            confidence="weak" if (sme_unknown or no_activities) else "strong",
            confidence_reason=(
                "No activity clearly goes beyond routine engineering."
                if no_activities
                else "Activities are derived from a short description."
                if sme_unknown
                else "Activities map directly to the stated goals."
            ),
        ),
        calculation=sample_calculation(sme_unknown=sme_unknown, estimates=estimates),
        eligibility=Eligibility(
            verdict="unsure" if rd == "unsure" else "eligible",
            registered_in_germany="yes",
            genuine_rd=rd,
            reasoning="The project addresses an open technical problem with a systematic approach.",
        ),
        notes=[
            Note(origin="system", severity="info", text="Depreciation is assumed to relate only to project equipment."),
            Note(origin="llm", severity="warning", text="The state of the art should be documented with references."),
        ]
        + ([Note(origin="system", severity="warning", text="Missing value: Contractor costs (EUR).")] if sme_unknown else []),
    )


def sample_assessment(*, language: str = "en", registered: bool = True) -> Draft:
    de = language == "de"
    return Draft(
        created_at=CREATED_AT,
        kind="assessment",
        language=language,
        profile=sample_profile(registered=registered),
        project_title="Migration des Webshops auf ein Standard-CMS" if de else "Web shop migration to a standard CMS",
        project_summary=LLMSection(
            content="The company plans to move its web shop to an off-the-shelf content management system "
            "and connect it to the existing ERP via the vendor's standard interface.",
            confidence="strong",
            confidence_reason="The project scope is clearly described.",
        ),
        assessment=AssessmentMemo(
            why_not_rd=(
                "The project applies established, commercially available technology. The integration "
                "steps follow documented vendor procedures, so no technical uncertainty is described "
                "that a skilled practitioner could not resolve with known methods."
            ),
            what_would_change=[
                "A technical problem for which no known solution exists (e.g. real-time sync beyond the vendor API's limits).",
                "Evidence of systematic experimentation: hypotheses, test series, documented failures.",
            ],
        ),
        eligibility=Eligibility(
            verdict="not_eligible",
            registered_in_germany="yes" if registered else "no",
            genuine_rd="no",
            reasoning="Routine software integration using known methods.",
        ),
        notes=[
            Note(origin="llm", severity="info", text="Ask whether any custom algorithms are planned beyond the CMS setup."),
            Note(origin="system", severity="warning", text="Missing value: Annual revenue (EUR)."),
        ],
    )
