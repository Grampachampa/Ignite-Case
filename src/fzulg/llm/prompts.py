"""Prompt text for the three LLM tasks. Kept separate so it can be reviewed and tuned in one place."""

from __future__ import annotations

import json

from ..models import FIELD_KEYS, FIELD_SPECS, CompanyProfile, CostCalculation, Language

LANGUAGE_NAMES: dict[str, str] = {"en": "English", "de": "German"}

FIELD_GUIDE = """\
Fields:
- company_name: legal or trading name of the company.
- registered_in_germany: true if the company is registered / tax-resident in Germany (e.g. GmbH, AG, UG, \
German address or Handelsregister entry), false if clearly registered elsewhere.
- company_activity: one or two sentences on what the company does.
- employees: total number of employees (headcount) of the company.
- annual_revenue_eur: annual revenue in EUR.
- project_description: the R&D project in natural language — what problem is being solved, what makes it \
technically uncertain, what is new. Keep all concrete technical facts from the source.
- project_headcount: number of people working on the R&D project.
- project_time_share_pct: average share (0-100) of the project workers' working time spent on the project.
- personnel_costs_eur: annual R&D personnel costs for the project in EUR.
- contractor_costs_eur: annual costs for R&D contractors / commissioned research in EUR (full amount, \
before any eligibility percentage).
- depreciation_eur: annual depreciation of equipment used exclusively for the project, in EUR.
"""

EXTRACT_SYSTEM = f"""\
You extract structured company and R&D project data from source material for a German R&D tax credit \
(Forschungszulage / FZulG) application prepared by a tax consultant.

{FIELD_GUIDE}
Rules:
- Use only facts from the provided sources. Do not invent anything.
- If a value is stated in the source, return it with estimate_note = null.
- If you convert units or currency (e.g. "€2.5M" -> 2500000, "$3M" -> EUR), or derive a value by simple \
arithmetic from stated facts, return the value and explain the conversion in estimate_note.
- If a value is not in the source, return value = null. Do not guess in this task.
- Monetary values are plain numbers in EUR (no thousands separators).
- project_description: you may restructure and phrase the facts clearly, but never add technical claims, \
goals or results that are not in the source. If the source describes no R&D project, return null.
- Write text values (including estimate_note) in the same language as the source material: an English \
source gives English values, a German source gives German values. Do not translate.
"""

ESTIMATE_SYSTEM = f"""\
You help a tax consultant complete a German R&D tax credit (FZulG) application form. Some fields are \
already known; others are missing. Provide reasonable estimates for the missing fields based only on the \
known information (industry, company size, project scope, team size, typical salary levels in Germany).

{FIELD_GUIDE}
Rules:
- Return every field. For fields that are already known, return value = null and estimate_note = null \
(they will be ignored).
- For a missing field you can reasonably estimate, return the value and an estimate_note that states \
clearly what was estimated and how (assumptions, figures used). Every estimate MUST have an estimate_note.
- If there is no reasonable basis for an estimate, return value = null.
- NEVER invent a project_description, company_name or company_activity. Return null for those if missing.
- registered_in_germany may only be estimated from strong evidence (e.g. a German legal form such as GmbH).
- Monetary values are plain numbers in EUR.
- Write every estimate_note in English (it is shown in the English-language app), even if field values are German.
"""

DRAFT_SYSTEM = """\
You are an experienced German R&D tax credit consultant writing a draft application for the \
Bescheinigungsstelle Forschungszulage (BSFZ). The BSFZ checks whether a project is research and \
development in the sense of the Frascati manual: novel, creative, uncertain in outcome, systematic, and \
transferable/reproducible. The statement of technical uncertainty is what the BSFZ evaluates most closely, \
so it must be specific and convincing: name the concrete technical unknowns, why the state of the art \
does not solve them, and what hypotheses or approaches are being tested.

Rules:
- Base everything strictly on the provided facts. Frame them well, but do not invent technical details, \
results, partners or numbers. Where the facts are thin, write what can be supported and flag the gap in \
notes and through a lower confidence score.
- Never compute or restate tax credit amounts; the cost calculation is done separately.
- project_summary: 1-2 short paragraphs.
- technical_uncertainty: 2-4 paragraphs, concrete and technical.
- rd_activities: 3-6 qualifying activities, each mapped to a part of the project description.
- confidence per section: "strong" if well supported by specific facts, "needs_review" if plausible but \
partly generic or based on estimated inputs, "weak" if the facts are too thin or vague. Give a one-sentence reason.
- rd_assessment.genuine_rd: "yes" if this looks like genuine R&D, "no" if it looks like routine engineering, \
customisation, or application of known solutions, "unsure" otherwise. Give brief reasoning.
- notes: concrete points the consultant should verify before submitting (vague descriptions, missing \
information, estimated inputs, risks for the BSFZ assessment). Do not repeat the general disclaimer.
"""


def profile_facts(profile: CompanyProfile, *, only_known: bool = True) -> str:
    """Serialise the profile as JSON for the prompt, including provenance."""
    data: dict[str, object] = {}
    for key in FIELD_KEYS:
        f = profile.field(key)
        if f.missing:
            if not only_known:
                data[key] = None
            continue
        entry: dict[str, object] = {"value": f.value}
        if f.source is not None:
            entry["source"] = f.source.value
        if f.estimate_note:
            entry["estimate_note"] = f.estimate_note
        data[key] = entry
    return json.dumps(data, ensure_ascii=False, indent=2)


def extract_user_text(text: str | None, known: CompanyProfile | None) -> str:
    parts = []
    if known is not None:
        missing = known.missing_fields()
        parts.append(
            "Some fields are already filled in; they are listed below for context only. Focus on finding the "
            f"missing fields: {', '.join(missing) or 'none'}.\n\nAlready known:\n{profile_facts(known)}"
        )
    if text and text.strip():
        parts.append(f"<pasted_text>\n{text.strip()}\n</pasted_text>")
    parts.append("Extract the fields from the source material provided above.")
    return "\n\n".join(parts)


def estimate_user_text(profile: CompanyProfile) -> str:
    missing = profile.missing_fields()
    return (
        f"Known fields:\n{profile_facts(profile)}\n\n"
        f"Missing fields to estimate where reasonable: {', '.join(missing)}"
    )


def draft_user_text(profile: CompanyProfile, calculation: CostCalculation, language: Language) -> str:
    labels = {k: FIELD_SPECS[k][1] for k in FIELD_KEYS}
    missing = [labels[k] for k in profile.missing_fields()]
    estimated = [labels[k] for k in profile.estimated_fields()]
    claim = "the current year" if profile.claim_year == "current" else "one of the previous four years"
    calc_summary = {
        "eligible_costs_eur": round(calculation.eligible_costs, 2),
        "sme_status": calculation.sme_status,
        "missing_cost_inputs": calculation.missing_inputs,
    }
    return (
        f"Company and project facts (with provenance):\n{profile_facts(profile)}\n\n"
        f"Missing fields: {', '.join(missing) or 'none'}\n"
        f"Estimated (not confirmed) fields: {', '.join(estimated) or 'none'}\n"
        f"The claim is for {claim}.\n"
        f"Cost calculation context (read-only, do not restate amounts): {json.dumps(calc_summary)}\n\n"
        f"Write all outputs in {LANGUAGE_NAMES[language]}."
    )
