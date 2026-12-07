"""Deterministic FZulG cost / tax-credit calculation and eligibility combination.

Nothing in here touches the LLM. Rules (simplified, as specified for this tool):

* eligible costs = personnel + 70 % of contractor costs + depreciation
  (depreciation of equipment used exclusively for the project)
* eligible costs are capped at EUR 12M per year
* tax credit = 25 % of eligible costs, 35 % for SMEs
* SME <=> fewer than 250 employees AND annual revenue <= EUR 50M
"""

from __future__ import annotations

from .models import (
    COST_FIELDS,
    FIELD_SPECS,
    CompanyProfile,
    CostCalculation,
    Eligibility,
    EligibilityVerdict,
    Language,
    SmeStatus,
    TriState,
)

CONTRACTOR_SHARE = 0.70
ELIGIBLE_COST_CAP = 12_000_000.0
RATE_STANDARD = 0.25
RATE_SME = 0.35
SME_MAX_EMPLOYEES_EXCLUSIVE = 250
SME_MAX_REVENUE = 50_000_000.0

SME_FIELDS = ("employees", "annual_revenue_eur")


def _num(profile: CompanyProfile, key: str) -> float | None:
    v = profile.value(key)
    if v is None or isinstance(v, bool):
        return None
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


def calculate(profile: CompanyProfile) -> CostCalculation:
    values = {k: _num(profile, k) for k in COST_FIELDS}
    personnel = values["personnel_costs_eur"] or 0.0
    contractors = values["contractor_costs_eur"] or 0.0
    depreciation = values["depreciation_eur"] or 0.0

    contractor_eligible = contractors * CONTRACTOR_SHARE
    before_cap = personnel + contractor_eligible + depreciation
    cap_applied = before_cap > ELIGIBLE_COST_CAP
    eligible = min(before_cap, ELIGIBLE_COST_CAP)

    status = sme_status(_num(profile, "employees"), _num(profile, "annual_revenue_eur"))
    rate = {"sme": RATE_SME, "not_sme": RATE_STANDARD}.get(status)

    missing = [k for k in COST_FIELDS if values[k] is None]
    if status == "unknown":
        missing += [k for k in SME_FIELDS if _num(profile, k) is None]

    relevant = (*COST_FIELDS, *SME_FIELDS)
    estimated = [k for k in profile.estimated_fields() if k in relevant]

    warnings: list[str] = []
    if cap_applied:
        warnings.append(
            f"Eligible costs of EUR {before_cap:,.0f} exceed the annual cap; capped at EUR {ELIGIBLE_COST_CAP:,.0f}."
        )
    if status == "unknown":
        warnings.append("SME status could not be determined; both the 25% and 35% outcomes are shown.")
    missing_costs = [k for k in COST_FIELDS if values[k] is None]
    if missing_costs:
        labels = ", ".join(FIELD_SPECS[k][1] for k in missing_costs)
        warnings.append(f"Missing cost inputs counted as 0: {labels}.")
    if eligible == 0:
        warnings.append("Eligible costs are zero — no tax credit can be computed.")

    if missing_costs:
        confidence, reason = "weak", "One or more cost components are missing and were counted as 0."
    elif estimated or status == "unknown":
        parts = []
        if estimated:
            parts.append("some inputs are AI estimates")
        if status == "unknown":
            parts.append("SME status is undetermined")
        confidence, reason = "needs_review", "Calculation is complete, but " + " and ".join(parts) + "."
    else:
        confidence, reason = "strong", "All inputs were provided or extracted from source documents."

    return CostCalculation(
        personnel_costs=personnel,
        contractor_costs=contractors,
        contractor_eligible=contractor_eligible,
        depreciation=depreciation,
        eligible_before_cap=before_cap,
        cap=ELIGIBLE_COST_CAP,
        cap_applied=cap_applied,
        eligible_costs=eligible,
        sme_status=status,
        rate=rate,
        tax_credit=eligible * rate if rate is not None else None,
        tax_credit_if_sme=eligible * RATE_SME,
        tax_credit_if_not_sme=eligible * RATE_STANDARD,
        missing_inputs=missing,
        estimated_inputs=estimated,
        warnings=warnings,
        confidence=confidence,
        confidence_reason=reason,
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
