"""Deterministic stand-in for the LLM, used by tests and by ``LLM_MODE=fake`` (demo / UI work)."""

from __future__ import annotations

from ..models import (
    FIELD_KEYS,
    CompanyProfile,
    CostCalculation,
    ExtractedBool,
    ExtractedFloat,
    ExtractedInt,
    ExtractedStr,
    Language,
    LLMActivities,
    LLMAssessmentMemo,
    LLMDraftOutput,
    LLMExtraction,
    LLMRDAssessment,
    LLMSection,
    RDActivity,
    TriState,
)
from .base import SourceDocument

SAMPLE_PROJECT = (
    "We are developing a self-calibrating vision system for robotic bin picking of reflective metal parts. "
    "Existing structured-light sensors fail on specular surfaces, producing holes and phantom points in the "
    "depth map. It is unclear whether a learned fusion of polarisation imaging and multi-exposure depth can "
    "reach the sub-millimetre accuracy needed for grasping within a 300 ms cycle time. New is the online "
    "self-calibration that adapts to changing lighting without a calibration target."
)

ROUTINE_KEYWORDS = ("website", "redesign", "webseite", "relaunch")

SAMPLE_EXTRACTION = LLMExtraction(
    company_name=ExtractedStr(source_excerpt=None, value="Beispiel Robotik GmbH", estimate_note=None),
    registered_in_germany=ExtractedBool(source_excerpt=None, value=True, estimate_note="Inferred from the legal form 'GmbH'."),
    company_activity=ExtractedStr(source_excerpt=None, value="Develops machine-vision systems for industrial robot automation.", estimate_note=None),
    employees=ExtractedInt(source_excerpt=None, value=48, estimate_note=None),
    annual_revenue_eur=ExtractedFloat(source_excerpt=None, value=7_500_000, estimate_note="Converted from '€7.5M'."),
    project_description=ExtractedStr(source_excerpt=None, value=SAMPLE_PROJECT, estimate_note=None),
    project_headcount=ExtractedInt(source_excerpt=None, value=6, estimate_note=None),
    project_time_share_pct=ExtractedFloat(source_excerpt=None, value=None, estimate_note=None),
    personnel_costs_eur=ExtractedFloat(source_excerpt=None, value=540_000, estimate_note=None),
    contractor_costs_eur=ExtractedFloat(source_excerpt=None, value=None, estimate_note=None),
    depreciation_eur=ExtractedFloat(source_excerpt=None, value=None, estimate_note=None),
    claim_year=ExtractedInt(source_excerpt="claiming for 2026", value=2026, estimate_note=None),
)

_ESTIMATES: dict[str, object] = {
    "company_name": ExtractedStr(source_excerpt=None, value=None, estimate_note=None),
    "registered_in_germany": ExtractedBool(source_excerpt=None, value=None, estimate_note=None),
    "company_activity": ExtractedStr(source_excerpt=None, value=None, estimate_note=None),
    "employees": ExtractedInt(source_excerpt=None, value=40, estimate_note="Fake estimate: typical size for a company of this kind."),
    "annual_revenue_eur": ExtractedFloat(source_excerpt=None, value=5_000_000, estimate_note="Fake estimate: ~EUR 125k revenue per employee."),
    "project_description": ExtractedStr(source_excerpt=None, value=None, estimate_note=None),
    "project_headcount": ExtractedInt(source_excerpt=None, value=4, estimate_note="Fake estimate: small project team."),
    "project_time_share_pct": ExtractedFloat(source_excerpt=None, value=60, estimate_note="Fake estimate: majority of working time."),
    "personnel_costs_eur": ExtractedFloat(
        source_excerpt=None, value=4 * 0.6 * 85_000, estimate_note="Fake estimate: headcount x time share x EUR 85k loaded salary."
    ),
    "contractor_costs_eur": ExtractedFloat(source_excerpt=None, value=50_000, estimate_note="Fake estimate: modest external services."),
    "depreciation_eur": ExtractedFloat(source_excerpt=None, value=20_000, estimate_note="Fake estimate: lab equipment depreciation."),
    "claim_year": ExtractedInt(source_excerpt=None, value=None, estimate_note=None),
}


class FakeLLM:
    """Returns canned data and records every call in ``calls`` so tests can assert on them.

    ``extract`` always returns the sample robotics enquiry, ``estimate`` fixed demo estimates. The
    screening says "no" for website/redesign descriptions, "unsure" for very short ones, else "yes".
    """

    def __init__(self, genuine_rd: TriState | None = None) -> None:
        """Create the fake.

        Args:
            genuine_rd: Force the screening verdict (``"yes"``, ``"no"`` or ``"unsure"``). None derives
                it from the project description as described above.
        """
        self.calls: list[tuple[str, dict]] = []
        self.genuine_rd = genuine_rd

    def extract(
        self, documents: list[SourceDocument], text: str | None, known: CompanyProfile | None
    ) -> LLMExtraction:
        """Return the sample robotics enquiry, whatever the input."""
        self.calls.append(("extract", {"documents": documents, "text": text, "known": known}))
        return SAMPLE_EXTRACTION.model_copy(deep=True)

    def estimate(self, profile: CompanyProfile) -> LLMExtraction:
        """Return fixed demo estimates (never for name, activity, description or claim year)."""
        self.calls.append(("estimate", {"profile": profile}))
        return LLMExtraction(**{k: _ESTIMATES[k] for k in FIELD_KEYS})

    def assess(self, profile: CompanyProfile, language: Language) -> LLMRDAssessment:
        """Return ``genuine_rd`` if forced, else a verdict from the description (see class docstring)."""
        self.calls.append(("assess", {"profile": profile, "language": language}))
        verdict = self.genuine_rd
        if verdict is None:
            text = str(profile.value("project_description") or "").lower()
            if any(w in text for w in ROUTINE_KEYWORDS):
                verdict = "no"
            elif len(text.split()) < 15:
                verdict = "unsure"
            else:
                verdict = "yes"
        reasoning = {
            "yes": "[Demo] The project addresses an open technical problem with uncertain outcome.",
            "no": "[Demo] The described work applies established web technologies; no technical uncertainty is described.",
            "unsure": "[Demo] The description is too brief to judge whether there is technical uncertainty.",
        }[verdict]
        return LLMRDAssessment(genuine_rd=verdict, reasoning=reasoning)

    def generate_memo(self, profile: CompanyProfile, language: Language, reasons: list[str]) -> LLMAssessmentMemo:
        """Return a fixed demo memo for a website redesign."""
        self.calls.append(("generate_memo", {"profile": profile, "language": language, "reasons": reasons}))
        return LLMAssessmentMemo(
            project_title="[Demo] Website redesign",
            project_summary="[Demo] The company is redesigning its customer-facing website.",
            why_not_rd="[Demo] The work uses established frameworks and design practice. No technical problem "
            "with an unknown solution is described, so the BSFZ criteria of novelty and uncertainty are not met.",
            what_would_change=["[Demo] A specific technical problem the team could not solve with existing tools."],
            notes=["[Demo] Check whether the company runs other projects that may qualify."],
        )

    def generate_draft(
        self, profile: CompanyProfile, calculation: CostCalculation, language: Language, assessment: LLMRDAssessment
    ) -> LLMDraftOutput:
        """Return a fixed demo draft for the sample project, in English or German."""
        self.calls.append(
            ("generate_draft", {"profile": profile, "calculation": calculation, "language": language, "assessment": assessment})
        )
        de = language == "de"
        return LLMDraftOutput(
            project_title=(
                "Selbstkalibrierendes Bildverarbeitungssystem für spiegelnde Bauteile"
                if de
                else "Self-calibrating vision system for reflective parts"
            ),
            project_summary=LLMSection(
                content=(
                    "[Demo] Das Projekt entwickelt ein Bildverarbeitungssystem für den Griff in die Kiste."
                    if de
                    else "[Demo] The project develops a vision system for robotic bin picking of reflective "
                    "metal parts, combining polarisation imaging with multi-exposure depth sensing."
                ),
                confidence="strong",
                confidence_reason="Concrete problem and approach are described." if not de else "Konkret beschrieben.",
            ),
            technical_uncertainty=LLMSection(
                content=(
                    "[Demo] Es ist unklar, ob die geforderte Genauigkeit erreichbar ist."
                    if de
                    else "[Demo] It is uncertain whether a learned fusion of polarisation and depth data can reach "
                    "sub-millimetre accuracy on specular surfaces within a 300 ms cycle.\n\n"
                    "State-of-the-art structured-light sensors produce holes and phantom points on such surfaces."
                ),
                confidence="needs_review",
                confidence_reason="Hypotheses could be stated more precisely.",
            ),
            rd_activities=LLMActivities(
                items=[
                    RDActivity(
                        activity="Sensor fusion model",
                        description="Design and train a model fusing polarisation and depth data.",
                        maps_to="Learned fusion of polarisation imaging and multi-exposure depth",
                    ),
                    RDActivity(
                        activity="Online self-calibration",
                        description="Develop target-free calibration that adapts to lighting changes.",
                        maps_to="Self-calibration without calibration target",
                    ),
                    RDActivity(
                        activity="Experimental validation",
                        description="Systematic test series on reflective parts against accuracy and cycle-time targets.",
                        maps_to="Sub-millimetre accuracy within 300 ms",
                    ),
                ],
                confidence="needs_review",
                confidence_reason="Activities are plausible but test plans are not yet described.",
            ),
            notes=["[Demo] Confirm the cycle-time and accuracy targets with the client's technical lead."],
        )
