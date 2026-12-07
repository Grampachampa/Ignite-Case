"""Hand-built sample drafts for render tests (no LLM, no calc module involved)."""

from __future__ import annotations

from fzulg.models import (
    CompanyProfile,
    CostCalculation,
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


def sample_profile(*, sme_unknown: bool = False) -> CompanyProfile:
    def u(v):
        return FieldValue(value=v, source=Source.user)

    def x(v):
        return FieldValue(value=v, source=Source.extracted)

    def est(v, note):
        return FieldValue(value=v, source=Source.estimated, estimate_note=note)

    return CompanyProfile(
        company_name=x("Beispiel Robotik GmbH"),
        registered_in_germany=u(True),
        company_activity=x("Develops machine-vision guided robot cells for bin picking in automotive supply chains."),
        employees=FieldValue() if sme_unknown else x(48),
        annual_revenue_eur=FieldValue() if sme_unknown else x(7_500_000.0),
        project_description=x(
            "Robust 6-DoF pose estimation of highly reflective metal parts in cluttered bins.\n\n"
            "Existing structured-light methods fail on specular surfaces; it is unclear whether "
            "polarisation imaging combined with learned priors can reach 0.5 mm accuracy."
        ),
        project_headcount=x(6),
        project_time_share_pct=est(70.0, "Estimated from the stated team size and project plan (6 of 8 engineers)."),
        personnel_costs_eur=u(480_000.0),
        contractor_costs_eur=FieldValue() if sme_unknown else x(120_000.0),
        depreciation_eur=est(25_000.0, "Assumed 5-year straight-line depreciation of a EUR 125,000 test rig."),
        claim_year="past" if sme_unknown else "current",
    )


def sample_calculation(*, sme_unknown: bool = False) -> CostCalculation:
    personnel, contractors, depreciation = 480_000.0, 0.0 if sme_unknown else 120_000.0, 25_000.0
    contractor_eligible = contractors * 0.7
    eligible = personnel + contractor_eligible + depreciation
    if sme_unknown:
        return CostCalculation(
            personnel_costs=personnel,
            contractor_costs=contractors,
            contractor_eligible=contractor_eligible,
            depreciation=depreciation,
            eligible_before_cap=eligible,
            cap=12_000_000.0,
            cap_applied=False,
            eligible_costs=eligible,
            sme_status="unknown",
            rate=None,
            tax_credit=None,
            tax_credit_if_sme=eligible * 0.35,
            tax_credit_if_not_sme=eligible * 0.25,
            missing_inputs=["contractor_costs_eur", "employees", "annual_revenue_eur"],
            estimated_inputs=["depreciation_eur"],
            warnings=["Contractor costs are missing and were counted as 0."],
            confidence="weak",
            confidence_reason="Cost inputs are missing; the result is a lower bound.",
        )
    return CostCalculation(
        personnel_costs=personnel,
        contractor_costs=contractors,
        contractor_eligible=contractor_eligible,
        depreciation=depreciation,
        eligible_before_cap=eligible,
        cap=12_000_000.0,
        cap_applied=False,
        eligible_costs=eligible,
        sme_status="sme",
        rate=0.35,
        tax_credit=eligible * 0.35,
        tax_credit_if_sme=eligible * 0.35,
        tax_credit_if_not_sme=eligible * 0.25,
        missing_inputs=[],
        estimated_inputs=["depreciation_eur"],
        warnings=[],
        confidence="needs_review",
        confidence_reason="Depreciation is an estimate.",
    )


def sample_draft(*, language: str = "en", sme_unknown: bool = False) -> Draft:
    de = language == "de"
    return Draft(
        created_at=CREATED_AT,
        language=language,
        profile=sample_profile(sme_unknown=sme_unknown),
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
            items=[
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
            ],
            confidence="weak" if sme_unknown else "strong",
            confidence_reason="Activities are derived from a short description." if sme_unknown else "Activities map directly to the stated goals.",
        ),
        calculation=sample_calculation(sme_unknown=sme_unknown),
        eligibility=Eligibility(
            verdict="unsure" if sme_unknown else "eligible",
            registered_in_germany="yes",
            genuine_rd="unsure" if sme_unknown else "yes",
            reasoning="The project addresses an open technical problem with a systematic approach.",
        ),
        notes=[
            Note(origin="system", severity="info", text="Depreciation was estimated."),
            Note(origin="llm", severity="warning", text="The state of the art should be documented with references."),
        ]
        + ([Note(origin="system", severity="warning", text="Contractor costs are missing.")] if sme_unknown else []),
    )
