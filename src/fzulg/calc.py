"""Deterministic FZulG cost / tax-credit calculation and eligibility combination.

Nothing in here touches the LLM. Rules (simplified, as specified for this tool):

* eligible costs = personnel + 70 % of contractor costs + depreciation
  (depreciation of equipment used exclusively for the project)
* eligible costs are capped at EUR 12M per year
* tax credit = 25 % of eligible costs, 35 % for SMEs
* SME <=> fewer than 250 employees AND annual revenue <= EUR 50M
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from .models import (
    COST_FIELDS,
    FIELD_SPECS,
    CompanyProfile,
    CostCalculation,
    ClaimYearStatus,
    CostScenario,
    Eligibility,
    EligibilityVerdict,
    Language,
    SmeStatus,
    Source,
    TriState,
)

CONTRACTOR_SHARE = 0.70
ELIGIBLE_COST_CAP = 12_000_000.0
RATE_STANDARD = 0.25
RATE_SME = 0.35
SME_MAX_EMPLOYEES_EXCLUSIVE = 250
SME_MAX_REVENUE = 50_000_000.0

SME_FIELDS = ("employees", "annual_revenue_eur")

FZULG_FIRST_YEAR = 2020  # the FZulG applies to R&D costs incurred from 1 January 2020
RETROACTIVE_YEARS = 4  # a claim can go back up to four years


def claim_year_window(today: date | None = None) -> tuple[int, int]:
    """Oldest and newest year that can currently be claimed."""
    current = (today or date.today()).year
    return max(FZULG_FIRST_YEAR, current - RETROACTIVE_YEARS), current


def check_claim_year(year: int | None, today: date | None = None) -> tuple[ClaimYearStatus, str | None]:
    """Classify the claim year. ``out_of_window`` years cannot be claimed and block drafting."""
    lo, hi = claim_year_window(today)
    if year is None:
        return "missing", "No claim year given; the window for a claim is currently " + f"{lo}-{hi}."
    if year < FZULG_FIRST_YEAR:
        return "out_of_window", f"{year} cannot be claimed: the FZulG only covers R&D costs from {FZULG_FIRST_YEAR}."
    if year < lo:
        return "out_of_window", (
            f"{year} is more than {RETROACTIVE_YEARS} years back and can no longer be claimed "
            f"(claimable years: {lo}-{hi})."
        )
    if year > hi:
        return "future", (
            f"{year} is a future year. The BSFZ can certify the project in advance, but the credit can "
            "only be claimed with the tax return after that year has ended."
        )
    if year < hi:
        return "past", (
            f"Retroactive claim for {year}. This draft applies the current rules (70% contractor share, "
            "EUR 12M cap, 25%/35% rates); verify the figures that applied in that year."
        )
    return "ok", None


def _num(profile: CompanyProfile, key: str, *, include_estimates: bool) -> float | None:
    v = profile.value(key)
    if v is None or isinstance(v, bool):
        return None
    if not include_estimates and profile.field(key).source == Source.estimated:
        return None  # unconfirmed AI estimate: not part of the headline figures
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def sme_status(employees: float | None, revenue: float | None) -> SmeStatus:
    """SME if employees < 250 and revenue <= 50M. A single known disqualifier decides it."""
    if employees is not None and employees >= SME_MAX_EMPLOYEES_EXCLUSIVE:
        return "not_sme"
    if revenue is not None and revenue > SME_MAX_REVENUE:
        return "not_sme"
    if employees is None or revenue is None:
        return "unknown"
    return "sme"


@dataclass(frozen=True)
class _Figures:
    personnel: float
    contractors: float
    depreciation: float
    contractor_eligible: float
    before_cap: float
    cap_applied: bool
    eligible: float
    status: SmeStatus
    rate: float | None

    @property
    def tax_credit(self) -> float | None:
        return self.eligible * self.rate if self.rate is not None else None


def _figures(profile: CompanyProfile, *, include_estimates: bool) -> _Figures:
    def num(key: str) -> float | None:
        return _num(profile, key, include_estimates=include_estimates)

    personnel = num("personnel_costs_eur") or 0.0
    contractors = num("contractor_costs_eur") or 0.0
    depreciation = num("depreciation_eur") or 0.0
    contractor_eligible = contractors * CONTRACTOR_SHARE
    before_cap = personnel + contractor_eligible + depreciation
    status = sme_status(num("employees"), num("annual_revenue_eur"))
    return _Figures(
        personnel=personnel,
        contractors=contractors,
        depreciation=depreciation,
        contractor_eligible=contractor_eligible,
        before_cap=before_cap,
        cap_applied=before_cap > ELIGIBLE_COST_CAP,
        eligible=min(before_cap, ELIGIBLE_COST_CAP),
        status=status,
        rate={"sme": RATE_SME, "not_sme": RATE_STANDARD}.get(status),
    )


def _labels(keys: list[str]) -> str:
    return ", ".join(FIELD_SPECS[k][1] for k in keys)


def calculate(profile: CompanyProfile, today: date | None = None) -> CostCalculation:
    """Headline figures from confirmed values only; unconfirmed AI estimates feed ``scenario``."""
    f = _figures(profile, include_estimates=False)

    relevant = (*COST_FIELDS, *SME_FIELDS)
    estimated = [k for k in profile.estimated_fields() if k in relevant]
    missing_costs = [k for k in COST_FIELDS if profile.field(k).missing]
    missing = list(missing_costs)
    if f.status == "unknown":
        missing += [k for k in SME_FIELDS if profile.field(k).missing]

    scenario = None
    if estimated:
        s = _figures(profile, include_estimates=True)
        scenario = CostScenario(
            eligible_costs=s.eligible,
            cap_applied=s.cap_applied,
            sme_status=s.status,
            rate=s.rate,
            tax_credit=s.tax_credit,
            tax_credit_if_sme=s.eligible * RATE_SME,
            tax_credit_if_not_sme=s.eligible * RATE_STANDARD,
        )

    warnings: list[str] = []
    if f.cap_applied:
        warnings.append(
            f"Eligible costs of EUR {f.before_cap:,.0f} exceed the annual cap; capped at EUR {ELIGIBLE_COST_CAP:,.0f}."
        )
    if f.status == "unknown":
        warnings.append("SME status could not be determined; both the 25% and 35% outcomes are shown.")
    if missing_costs:
        warnings.append(f"Missing cost inputs counted as 0: {_labels(missing_costs)}.")
    if estimated:
        warnings.append(
            f"Unconfirmed AI estimates are excluded from the figures until confirmed: {_labels(estimated)}."
        )
    if f.eligible == 0:
        warnings.append("Eligible costs are zero — no tax credit can be computed.")

    year = profile.value("claim_year")
    year_status, year_message = check_claim_year(int(year) if year is not None else None, today)
    year_lo, year_hi = claim_year_window(today)
    if year_status == "out_of_window":
        warnings.append(year_message)

    if missing_costs:
        confidence, reason = "weak", "One or more cost components are missing and were counted as 0."
    elif any(k in COST_FIELDS for k in estimated):
        confidence, reason = "weak", "Some cost components are unconfirmed AI estimates and are not yet counted."
    elif estimated or f.status == "unknown":
        confidence, reason = "needs_review", "Costs are complete, but SME status depends on unconfirmed or missing figures."
    else:
        confidence, reason = "strong", "All inputs were provided by the consultant or stated in source documents."

    return CostCalculation(
        personnel_costs=f.personnel,
        contractor_costs=f.contractors,
        contractor_eligible=f.contractor_eligible,
        depreciation=f.depreciation,
        eligible_before_cap=f.before_cap,
        cap=ELIGIBLE_COST_CAP,
        cap_applied=f.cap_applied,
        eligible_costs=f.eligible,
        sme_status=f.status,
        rate=f.rate,
        tax_credit=f.tax_credit,
        tax_credit_if_sme=f.eligible * RATE_SME,
        tax_credit_if_not_sme=f.eligible * RATE_STANDARD,
        missing_inputs=missing,
        estimated_inputs=estimated,
        scenario=scenario,
        warnings=warnings,
        confidence=confidence,
        confidence_reason=reason,
        claim_year_status=year_status,
        claim_year_message=year_message,
        claim_year_min=year_lo,
        claim_year_max=year_hi,
    )


_REG_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "yes": "The company is registered in Germany.",
        "no": "The company is not registered in Germany, which FZulG requires (German tax liability).",
        "unsure": "It is unknown whether the company is registered in Germany.",
    },
    "de": {
        "yes": "Das Unternehmen ist in Deutschland ansässig.",
        "no": "Das Unternehmen ist nicht in Deutschland ansässig; das FZulG setzt eine deutsche Steuerpflicht voraus.",
        "unsure": "Es ist unbekannt, ob das Unternehmen in Deutschland ansässig ist.",
    },
}


def combine_eligibility(
    registered_in_germany: bool | None,
    genuine_rd: TriState,
    rd_reasoning: str,
    language: Language = "en",
) -> Eligibility:
    """Naive verdict: any 'no' -> not eligible; all 'yes' -> eligible; otherwise unsure."""
    reg: TriState = "unsure" if registered_in_germany is None else ("yes" if registered_in_germany else "no")
    checks = (reg, genuine_rd)
    verdict: EligibilityVerdict
    if "no" in checks:
        verdict = "not_eligible"
    elif all(c == "yes" for c in checks):
        verdict = "eligible"
    else:
        verdict = "unsure"

    reg_text = _REG_TEXT[language][reg]
    return Eligibility(
        verdict=verdict,
        registered_in_germany=reg,
        genuine_rd=genuine_rd,
        reasoning=f"{reg_text} {rd_reasoning}".strip(),
    )
