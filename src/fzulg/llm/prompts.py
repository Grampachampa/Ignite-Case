"""System prompts and user-message builders for the five LLM tasks (extract, estimate, assess, draft, memo).

Kept in one place so the wording can be reviewed and tuned without touching the client code.
"""

from __future__ import annotations

import json

from ..models import FIELD_KEYS, FIELD_SPECS, CompanyProfile, CostCalculation, Language, LLMRDAssessment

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
- claim_year: the tax year the R&D tax credit is claimed for (e.g. 2026). Only if stated or unambiguous (e.g. "costs for 2026" when the claim is clearly for those costs).
"""

EXTRACT_SYSTEM = f"""\
You extract structured company and R&D project data from source material for a German R&D tax credit \
(Forschungszulage / FZulG) application prepared by a tax consultant.

{FIELD_GUIDE}
Rules:
- Use only facts from the provided sources. Do not invent anything.
- If a value is stated in the source, return it with estimate_note = null.
- source_excerpt: for every non-null value, copy the shortest passage from the source that states it, character for character (no paraphrasing, no ellipses, max ~200 characters). It is shown to the consultant as evidence and checked against the source. null when value is null.
- If you convert units or currency (e.g. "€2.5M" -> 2500000, "$3M" -> EUR), or derive a value by simple \
arithmetic from stated facts, return the value and explain the conversion in estimate_note.
- If a value is not in the source, return value = null. Do not guess in this task.
- Monetary values are plain numbers in EUR (no thousands separators).
- project_description: describe the project the source talks about (what is being built or changed, the \
problem, the approach, anything presented as new or uncertain), whether or not it looks like R&D. Do NOT \
judge whether it qualifies — a later step does that, and a routine project must still be captured. You may \
restructure and phrase the facts clearly, but never add technical claims, goals or results that are not in \
the source. Return null only if the source describes no project at all.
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
- NEVER invent a project_description, company_name, company_activity or claim_year. Return null for those if missing.
- source_excerpt is always null in this task (estimates have no source passage).
- registered_in_germany may only be estimated from strong evidence (e.g. a German legal form such as GmbH).
- Monetary values are plain numbers in EUR.
- Write every estimate_note in English (it is shown in the English-language app), even if field values are German.
"""

DRAFT_SYSTEM = """You are an experienced German R&D tax credit consultant writing a first draft of an application to the Bescheinigungsstelle Forschungszulage (BSFZ). The BSFZ checks whether a project is research and development in the sense of the Frascati manual: novel, creative, uncertain in outcome, systematic, and transferable/reproducible. The consultant reviews the draft with the client before anything is submitted, so a draft that develops the project into a convincing application is more useful than a minimal restatement, as long as the reader can tell what the client stated from what you propose.

Distinguish two kinds of content:
- Facts: company data, figures, dates, partners, specifications, what has been done, observed or achieved. Use only facts that are supplied. Never invent them, and never present a result as achieved.
- Drafting: how the project is framed and structured. You may develop the stated project into the form a BSFZ application needs: the technical sub-questions that follow from the stated problem, plausible hypotheses or approaches under investigation, and a breakdown of the stated work into work packages. Write these as the planned or ongoing approach ("investigates whether", "aims to determine"), never as results. Each must be a reasonable reading of what the client described. Example: a client says it is testing two coating processes for corrosion resistance. Work packages could be test design and specimen preparation, comparative corrosion testing, and evaluation with process adaptation, even if the client did not list them.
- Wherever you go beyond what the client stated, make it visible: set that section's confidence to "needs_review" with a reason naming what must be confirmed, and add a consultant note asking the client to confirm or supply the detail.

Rules:
- Never compute or restate tax credit amounts; the cost calculation is done separately.
- project_summary: 1-2 short paragraphs.
- technical_uncertainty: 2-3 paragraphs covering (1) the concrete technical unknown and the constraint that makes it hard; (2) why applying known solutions is not enough: use what the facts say, and where they say nothing, describe the kind of limitation that typically keeps such a problem open, as a point to be substantiated, without naming specific publications, products or figures; (3) the hypotheses or approaches being investigated and how success will be judged.
- rd_activities: 2-5 work packages covering the experimental work described or directly implied by it (for example building a test setup, comparing alternative methods, validating under the real constraints, research commissioned from third parties). Map each to the project facts it addresses. Leave out routine work such as administration, standard integration or deployment. Use an empty list only if the project contains no experimental work at all.
- confidence per section: "strong" if it rests on stated facts; "needs_review" if it includes proposed elaboration to confirm, or is partly generic, or relies on estimated inputs; "weak" if the facts are too thin to support it. Give a one-sentence reason.
- notes: up to three concrete questions for the client, prioritising what would most strengthen or change the R&D case and confirming your proposed elaboration. Combine related questions and leave out facts the client already supplied. The application adds its own notes about costs, claim years and estimates.
- A preliminary assessment of the R&D character is given in the input. If it is "unsure", write the draft cautiously and say in notes which facts are needed to settle it.
"""

ASSESS_SYSTEM = """\
You are an experienced German R&D tax credit consultant doing a first screening for the Forschungszulage \
(FZulG). The BSFZ only certifies research and development in the sense of the Frascati manual: novel, \
creative, uncertain in outcome, systematic, and transferable/reproducible. Typical non-qualifying work: \
routine software or web development, redesigns, applying known technologies or standard methods, \
configuration, customisation for a client, market research, design work without technical uncertainty.

Give a preliminary assessment based on the described project. State the basis for the screening and \
leave any unsupported technical explanation as an open question.
- genuine_rd = "yes": there is a concrete technical problem whose solution is not known in advance and the \
work is a systematic attempt to resolve it.
- genuine_rd = "no": the work applies known solutions or is routine development, even if it is demanding, \
valuable or new to the company.
- genuine_rd = "unsure": the description is too thin or vague to tell.
- reasoning: 2-4 sentences specific to this project; name the decisive facts.
"""

MEMO_SYSTEM = """\
You are an experienced German R&D tax credit consultant. A screening concluded that the described project \
does not support a Forschungszulage (FZulG) claim. Write a short internal assessment memo for the consultant \
instead of a claim draft.

Rules:
- Base everything strictly on the provided facts; do not invent details.
- project_title: a neutral descriptive title of the project.
- project_summary: one neutral paragraph describing the project.
- why_not_rd: 1-2 short paragraphs explaining why the facts do not support an R&D claim, with reference to \
the BSFZ criteria (novelty, technical uncertainty, systematic approach). Be clear and specific, not preachy.
- what_would_change: concrete facts that, if the client can show them, could change the assessment (e.g. a \
specific unsolved technical problem within the project). Only realistic points; may be empty.
- notes: other points the consultant should check (e.g. whether other projects of the company may qualify).
- Do not mention tax credit amounts.
"""


def profile_facts(profile: CompanyProfile, *, only_known: bool = True) -> str:
    """Serialise the profile as JSON for a prompt, with provenance and verified quotes.

    Args:
        profile: Intake to serialise.
        only_known: Leave out missing fields. If False, they appear as ``null``.

    Returns:
        Indented JSON mapping each field key to its value, source, estimate note and quote.
    """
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
        if f.source_excerpt:
            # verified verbatim quote: often carries facts the bare value drops (e.g. who the contractor is)
            entry["source_quote"] = f.source_excerpt
        data[key] = entry
    return json.dumps(data, ensure_ascii=False, indent=2)


def extract_user_text(text: str | None, known: CompanyProfile | None) -> str:
    """Build the user message for extraction (uploaded documents are sent as separate blocks).

    Args:
        text: Pasted text, or None.
        known: Fields already filled in, listed as context, or None for a new enquiry.

    Returns:
        The message text.
    """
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
    """Build the user message for estimating missing fields.

    Args:
        profile: Current intake; known fields are context, missing ones are listed for estimation.

    Returns:
        The message text.
    """
    missing = profile.missing_fields()
    return (
        f"Known fields:\n{profile_facts(profile)}\n\n"
        f"Missing fields to estimate where reasonable: {', '.join(missing)}"
    )


def draft_user_text(
    profile: CompanyProfile, calculation: CostCalculation, language: Language, assessment: LLMRDAssessment
) -> str:
    """Build the user message for the claim draft.

    Args:
        profile: Intake with provenance.
        calculation: Computed figures; only eligible costs, SME status and missing inputs are passed.
        language: Output language (``"en"`` or ``"de"``).
        assessment: Screening verdict and reasoning.

    Returns:
        The message text.
    """
    labels = {k: FIELD_SPECS[k][1] for k in FIELD_KEYS}
    missing = [labels[k] for k in profile.missing_fields()]
    estimated = [labels[k] for k in profile.estimated_fields()]
    year = profile.value("claim_year")
    claim = f"the tax year {year}" if year is not None else "a tax year that is not specified yet"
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
        f"Cost calculation context (read-only, do not restate amounts): {json.dumps(calc_summary)}\n"
        f"Preliminary assessment of the R&D character: {assessment.genuine_rd}. "
        f"Reasoning: {assessment.reasoning}\n\n"
        f"Write all outputs in {LANGUAGE_NAMES[language]}."
    )


def assess_user_text(profile: CompanyProfile, language: Language) -> str:
    """Build the user message for the R&D screening.

    Args:
        profile: Intake to screen.
        language: Language of the reasoning (``"en"`` or ``"de"``).

    Returns:
        The message text.
    """
    return (
        f"Company and project facts:\n{profile_facts(profile)}\n\n"
        f"Write the reasoning in {LANGUAGE_NAMES[language]}."
    )


def memo_user_text(profile: CompanyProfile, language: Language, reasons: list[str]) -> str:
    """Build the user message for the assessment memo.

    Args:
        profile: Intake that was screened.
        language: Output language (``"en"`` or ``"de"``).
        reasons: Why the screening found no claim.

    Returns:
        The message text.
    """
    reason_text = "\n".join(f"- {r}" for r in reasons)
    return (
        f"Company and project facts:\n{profile_facts(profile)}\n\n"
        f"Why the screening concluded that no claim is supported:\n{reason_text}\n\n"
        f"Write all outputs in {LANGUAGE_NAMES[language]}."
    )
