"""Pydantic contracts shared by the API, the LLM layer, the calculator and the renderers.

Two families of models live here:

* **App models** (``CompanyProfile``, ``CostCalculation``, ``Draft`` ...) — what the API
  sends to / receives from the frontend.
* **LLM output models** (``LLMExtraction``, ``LLMRDAssessment``, ``LLMDraftOutput``,
  ``LLMAssessmentMemo``) — the schemas handed to Claude via structured outputs. They are kept
  deliberately flat and simple.
"""

from __future__ import annotations

import math
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from .claim_year import ClaimYearStatus, claim_year_window

# ---------------------------------------------------------------------------
# Enums / literals
# ---------------------------------------------------------------------------


class Source(str, Enum):
    """Where a field value came from."""

    user = "user"
    extracted = "extracted"  # stated in a source; estimate_note may document a conversion/derivation
    estimated = "estimated"  # unconfirmed LLM estimate; excluded from headline figures until confirmed


Language = Literal["en", "de"]
Confidence = Literal["strong", "needs_review", "weak"]
TriState = Literal["yes", "no", "unsure"]
EligibilityVerdict = Literal["eligible", "not_eligible", "unsure"]
SmeStatus = Literal["sme", "not_sme", "unknown"]

# ---------------------------------------------------------------------------
# Form / profile
# ---------------------------------------------------------------------------


FieldPrimitive = str | int | float | bool | None


class FieldValue(BaseModel):
    """One intake field with its provenance.

    Attributes:
        value: The value (str, int, float or bool), or None if missing.
        source: ``user``, ``extracted`` or ``estimated``; None when missing.
        estimate_note: How an estimate was made, or how an extracted value was converted.
        source_excerpt: Verbatim quote from the source that states the value (extracted values only).
    """

    value: FieldPrimitive = None
    source: Source | None = None
    estimate_note: str | None = None
    source_excerpt: str | None = None

    @property
    def missing(self) -> bool:
        """True if there is no value or only whitespace."""
        return self.value is None or (isinstance(self.value, str) and not self.value.strip())


# Field key -> (python type, human label). Order = form order.
FIELD_SPECS: dict[str, tuple[type, str]] = {
    "company_name": (str, "Company name"),
    "registered_in_germany": (bool, "Registered in Germany"),
    "company_activity": (str, "What the company does"),
    "employees": (int, "Number of employees"),
    "annual_revenue_eur": (float, "Annual revenue (EUR)"),
    "project_description": (str, "R&D project description"),
    "project_headcount": (int, "People working on the project"),
    "project_time_share_pct": (float, "Share of work time on project (%)"),
    "personnel_costs_eur": (float, "R&D personnel costs (EUR)"),
    "contractor_costs_eur": (float, "Contractor costs (EUR)"),
    "depreciation_eur": (float, "Depreciation of R&D equipment (EUR)"),
    "claim_year": (int, "Claim year"),
}
FIELD_KEYS: tuple[str, ...] = tuple(FIELD_SPECS)
COST_FIELDS: tuple[str, ...] = ("personnel_costs_eur", "contractor_costs_eur", "depreciation_eur")
PERCENT_FIELDS: tuple[str, ...] = ("project_time_share_pct",)


class CompanyProfile(BaseModel):
    """The intake form: one ``FieldValue`` per key in ``FIELD_SPECS``.

    Validation rejects wrong types, negative numbers, percentages over 100 and implausible years, and
    normalises numbers to the field's int/float type.
    """

    company_name: FieldValue = Field(default_factory=FieldValue)
    registered_in_germany: FieldValue = Field(default_factory=FieldValue)
    company_activity: FieldValue = Field(default_factory=FieldValue)
    employees: FieldValue = Field(default_factory=FieldValue)
    annual_revenue_eur: FieldValue = Field(default_factory=FieldValue)
    project_description: FieldValue = Field(default_factory=FieldValue)
    project_headcount: FieldValue = Field(default_factory=FieldValue)
    project_time_share_pct: FieldValue = Field(default_factory=FieldValue)
    personnel_costs_eur: FieldValue = Field(default_factory=FieldValue)
    contractor_costs_eur: FieldValue = Field(default_factory=FieldValue)
    depreciation_eur: FieldValue = Field(default_factory=FieldValue)
    claim_year: FieldValue = Field(default_factory=FieldValue)

    @model_validator(mode="before")
    @classmethod
    def _upgrade_legacy_claim_year(cls, data: Any) -> Any:
        """Drafts stored by earlier versions have claim_year "current" | "past" instead of a year."""
        if isinstance(data, dict) and data.get("claim_year") in ("current", "past"):
            data = dict(data)
            legacy = data.pop("claim_year")
            if legacy == "current":
                data["claim_year"] = {"value": datetime.now().year, "source": "user"}
        return data

    def field(self, key: str) -> FieldValue:
        """Return the field for a key from ``FIELD_KEYS``."""
        return getattr(self, key)

    def value(self, key: str) -> FieldPrimitive:
        """Return a field's value, or None if it is missing (including blank strings)."""
        f = self.field(key)
        return None if f.missing else f.value

    def missing_fields(self) -> list[str]:
        """Return the keys of all missing fields, in form order."""
        return [k for k in FIELD_KEYS if self.field(k).missing]

    def estimated_fields(self) -> list[str]:
        """Fields holding an AI estimate the consultant has not confirmed (confirming makes them ``user``)."""
        return [k for k in FIELD_KEYS if not self.field(k).missing and self.field(k).source == Source.estimated]

    @model_validator(mode="after")
    def _validate_values(self) -> CompanyProfile:
        """Server-side boundary: every value must match its field's type and range."""
        errors: list[str] = []
        for key in FIELD_KEYS:
            f = self.field(key)
            if f.missing:
                continue
            typ, label = FIELD_SPECS[key]
            v = f.value
            if typ is bool:
                if not isinstance(v, bool):
                    errors.append(f"{label} must be true or false")
            elif typ is str:
                if not isinstance(v, str):
                    errors.append(f"{label} must be text")
            elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                errors.append(f"{label} must be a number")
            elif v < 0:
                errors.append(f"{label} must not be negative")
            elif key in PERCENT_FIELDS and v > 100:
                errors.append(f"{label} must be between 0 and 100")
            elif key == "claim_year" and not 1000 <= v <= 9999:
                errors.append(f"{label} must be a year such as {datetime.now().year}")
            elif typ is int:
                if not float(v).is_integer():
                    errors.append(f"{label} must be a whole number")
                else:
                    f.value = int(v)
            else:
                f.value = float(v)
        if errors:
            raise ValueError("; ".join(errors))
        return self


# ---------------------------------------------------------------------------
# Calculation
# ---------------------------------------------------------------------------


class CostScenario(BaseModel):
    """Outcome if all unconfirmed AI estimates turn out to be right. Never part of the claim figures."""

    eligible_costs: float
    cap_applied: bool
    sme_status: SmeStatus
    rate: float | None
    tax_credit: float | None
    tax_credit_if_sme: float
    tax_credit_if_not_sme: float


class CostCalculation(BaseModel):
    """Headline figures use only consultant-entered and extracted values.

    Unconfirmed AI estimates are excluded (treated like missing values) and only feed ``scenario``.
    """

    personnel_costs: float
    contractor_costs: float
    contractor_eligible: float  # 70 % of contractor costs
    depreciation: float
    eligible_before_cap: float
    cap: float
    cap_applied: bool
    eligible_costs: float
    sme_status: SmeStatus
    rate: float | None  # fraction (0.25 / 0.35); None when SME status is unknown
    tax_credit: float | None  # None when SME status is unknown
    tax_credit_if_sme: float  # 35 %
    tax_credit_if_not_sme: float  # 25 %
    # Missing calc-relevant field keys: cost fields (counted as 0) and, only when SME status is
    # unknown, employees / annual_revenue_eur (which make SME status undeterminable).
    missing_inputs: list[str]
    # Calc-relevant fields holding *unconfirmed* AI estimates. They are excluded from the headline
    # figures above (costs counted as 0, size figures ignored) and only used in ``scenario``.
    estimated_inputs: list[str]
    scenario: CostScenario | None = None  # present iff estimated_inputs is non-empty
    warnings: list[str]
    confidence: Confidence
    confidence_reason: str
    # Years before claim_year_min block drafting. Years after claim_year_max get a planning note.
    claim_year_status: ClaimYearStatus = "missing"
    claim_year_message: str | None = None
    claim_year_min: int = Field(default_factory=lambda: claim_year_window()[0])
    claim_year_max: int = Field(default_factory=lambda: claim_year_window()[1])


# ---------------------------------------------------------------------------
# LLM output schemas (structured outputs)
# ---------------------------------------------------------------------------


# Properties are *required* (but nullable) and ``value`` comes first: with an optional
# ``estimate_note`` the constrained decoder lets the model skip the key, and Haiku then tends to
# smuggle it into the value string (``"Acme GmbH','estimate_note':null}"``).
_VALUE_DESC = "null if not available"
_EXCERPT_DESC = (
    "Short verbatim quote (copied exactly, max ~200 characters) from the source that states or "
    "implies the value. null if the value is null."
)
_NOTE_DESC = (
    "null if the value is stated in the source. If the value was estimated or converted "
    "(units, currency, rounding), explain briefly what was estimated and how."
)


class ExtractedStr(BaseModel):
    value: str | None = Field(description=_VALUE_DESC)
    source_excerpt: str | None = Field(description=_EXCERPT_DESC)
    estimate_note: str | None = Field(description=_NOTE_DESC)


class ExtractedInt(BaseModel):
    value: int | None = Field(description=_VALUE_DESC)
    source_excerpt: str | None = Field(description=_EXCERPT_DESC)
    estimate_note: str | None = Field(description=_NOTE_DESC)


class ExtractedFloat(BaseModel):
    value: float | None = Field(description=_VALUE_DESC)
    source_excerpt: str | None = Field(description=_EXCERPT_DESC)
    estimate_note: str | None = Field(description=_NOTE_DESC)


class ExtractedBool(BaseModel):
    value: bool | None = Field(description=_VALUE_DESC)
    source_excerpt: str | None = Field(description=_EXCERPT_DESC)
    estimate_note: str | None = Field(description=_NOTE_DESC)


class LLMExtraction(BaseModel):
    """Extraction or estimate output: every field, each with value, quote and note."""

    company_name: ExtractedStr
    registered_in_germany: ExtractedBool
    company_activity: ExtractedStr
    employees: ExtractedInt
    annual_revenue_eur: ExtractedFloat
    project_description: ExtractedStr
    project_headcount: ExtractedInt
    project_time_share_pct: ExtractedFloat
    personnel_costs_eur: ExtractedFloat
    contractor_costs_eur: ExtractedFloat
    depreciation_eur: ExtractedFloat
    claim_year: ExtractedInt


class LLMSection(BaseModel):
    """A text section of the draft with the model's confidence in it."""

    content: str
    confidence: Confidence
    confidence_reason: str


class RDActivity(BaseModel):
    """One work package in the R&D activities table."""

    activity: str = Field(description="Short name of the qualifying R&D activity")
    description: str = Field(description="What is done and why it is systematic, novel work")
    maps_to: str = Field(description="Which part of the project description this activity addresses")


class LLMActivities(BaseModel):
    """The work packages with one confidence for the whole section."""

    items: list[RDActivity] = Field(
        description="Only activities that genuinely qualify as R&D. May be empty if none qualify."
    )
    confidence: Confidence
    confidence_reason: str


class LLMRDAssessment(BaseModel):
    """First LLM step: is this R&D at all? Decides between a claim draft and an assessment memo."""

    genuine_rd: TriState = Field(
        description="yes: genuine R&D; no: routine engineering / customisation / known solutions; "
        "unsure: the facts are too thin to tell"
    )
    reasoning: str = Field(description="2-4 sentences, specific to this project")


class LLMDraftOutput(BaseModel):
    """Claim draft (assessment was yes / unsure)."""

    project_title: str
    project_summary: LLMSection
    technical_uncertainty: LLMSection
    rd_activities: LLMActivities
    notes: list[str] = Field(description="Things the consultant should verify: vague or unclear descriptions, gaps, risks")


class LLMAssessmentMemo(BaseModel):
    """Assessment memo (the project does not support a claim)."""

    project_title: str
    project_summary: str = Field(description="Neutral 1-paragraph summary of the described project")
    why_not_rd: str = Field(description="Short explanation why the facts do not support an R&D claim")
    what_would_change: list[str] = Field(
        description="Concrete facts or project aspects that, if present, could change the assessment. May be empty."
    )
    notes: list[str] = Field(description="Other points the consultant should check")


# ---------------------------------------------------------------------------
# Draft (what the frontend shows / edits / exports)
# ---------------------------------------------------------------------------


class Eligibility(BaseModel):
    """Combined eligibility check (see ``calc.combine_eligibility``)."""

    verdict: EligibilityVerdict
    registered_in_germany: TriState
    genuine_rd: TriState
    reasoning: str


class Note(BaseModel):
    """A note for the consultant. ``system`` notes come from code, ``llm`` notes from the model."""

    origin: Literal["system", "llm"]
    severity: Literal["info", "warning"] = "info"
    text: str


def _now() -> str:
    """Current UTC time as an ISO 8601 string."""
    return datetime.now(timezone.utc).isoformat()


class AssessmentMemo(BaseModel):
    """Memo-specific content of a ``Draft`` of kind ``"assessment"``."""

    why_not_rd: str
    what_would_change: list[str]


DraftKind = Literal["claim", "assessment"]
ExportMode = Literal["review", "clean"]


class Draft(BaseModel):
    """A generated document.

    ``kind == "claim"``: technical_uncertainty, rd_activities and calculation are set, assessment is None.
    ``kind == "assessment"`` (not eligible): assessment is set; technical_uncertainty, rd_activities and
    calculation are None — no claim content and no cost figures.
    """

    id: str = Field(default_factory=lambda: uuid4().hex)
    created_at: str = Field(default_factory=_now)
    kind: DraftKind = "claim"
    language: Language = "en"
    profile: CompanyProfile
    project_title: str
    project_summary: LLMSection
    technical_uncertainty: LLMSection | None = None
    rd_activities: LLMActivities | None = None
    calculation: CostCalculation | None = None
    assessment: AssessmentMemo | None = None
    eligibility: Eligibility
    notes: list[Note]


# ---------------------------------------------------------------------------
# API request / response
# ---------------------------------------------------------------------------


class ExtractResponse(BaseModel):
    """Result of ``/api/extract`` and ``/api/estimate``."""

    profile: CompanyProfile
    filled_fields: list[str]  # fields that were filled by this call


class ProfileRequest(BaseModel):
    """Body of ``/api/estimate`` and ``/api/calculate``."""

    profile: CompanyProfile


class DraftRequest(BaseModel):
    """Body of ``/api/draft``."""

    profile: CompanyProfile
    language: Language = "en"
