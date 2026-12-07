"""Static text for the rendered draft, in English and German.

Every heading, label and fixed sentence of the exported document lives here so the
HTML and DOCX renderers stay language-agnostic. ``labels(lang)`` returns the dictionary
for ``draft.language`` (falling back to English for anything unexpected). Values with
``{placeholders}`` are filled with ``str.format`` in ``context.py``.
"""

from __future__ import annotations

import re

from fzulg.models import FIELD_SPECS

EN: dict[str, str] = {
    # Header / footer
    "eyebrow_claim": "BSFZ application draft",
    "eyebrow_assessment": "Preliminary assessment",
    "review_copy": "Review copy",
    "claim_year": "Claim year {year}",
    "claim_year_missing": "Claim year not specified",
    "footer_disclaimer": "Draft prepared with AI assistance — not tax advice",
    "page": "Page",
    "of": "of",
    "comment_author": "FZulG Assistant",
    "rd_unsure_title": "R&D character uncertain",
    "rd_unsure_text": "The facts are too thin to judge whether this is R&D. See review notes.",
    # Sections
    "sec_summary": "Project summary",
    "sec_uncertainty": "Statement of technical uncertainty",
    "sec_activities": "Proposed R&D activities",
    "sec_costs": "Eligible costs and indicative tax credit",
    "sec_assessment": "Assessment",
    "sec_what_would_change": "What could change the assessment",
    "no_content": "No content.",
    "no_activities": "No qualifying activities identified.",
    "no_change_items": "No specific points identified.",
    "not_registered": (
        "The company is not registered in Germany. The research allowance requires the applicant "
        "to be taxable in Germany."
    ),
    # Confidence
    "conf_strong": "Strong",
    "conf_needs_review": "Needs review",
    "conf_weak": "Weak",
    # Activities
    "col_activity": "Activity",
    "col_description": "Description",
    "col_maps_to": "Addresses",
    # Costs
    "col_item": "Item",
    "col_amount": "EUR",
    "row_personnel": "R&D personnel costs",
    "row_contractor": "Contractor costs (70% eligible)",
    "row_contractor_of": "Contractor costs: 70% of {amount}",
    "row_depreciation": "Depreciation of R&D equipment",
    "row_before_cap": "Eligible costs before cap",
    "row_cap": "Annual cap of {cap} applied",
    "row_eligible": "Eligible costs",
    "row_rate": "Funding rate ({sme})",
    "row_rate_plain": "Funding rate",
    "sme_sme": "SME",
    "sme_not_sme": "non-SME",
    "sme_unknown": "SME status unknown",
    "rate_unknown": "25% or 35%",
    "row_credit": "Indicative tax credit",
    "row_credit_if_sme": "Indicative tax credit if SME (35%)",
    "row_credit_if_not_sme": "Indicative tax credit if non-SME (25%)",
    "formula": (
        "Eligible costs = personnel costs + 70% × contractor costs + depreciation, capped at "
        "EUR 12,000,000 per year. Tax credit = 25% of eligible costs, 35% for SMEs."
    ),
    "sme_unknown_note": (
        "SME status could not be determined (SME: fewer than 250 employees and annual revenue of "
        "at most EUR 50 million), so both rates are shown."
    ),
    # Cost margin remarks (review copy only)
    "est_excluded_one": "Excludes 1 unconfirmed AI estimate: {fields}.",
    "est_excluded_many": "Excludes {n} unconfirmed AI estimates: {fields}.",
    "scenario": "If confirmed: tax credit {credit} (eligible costs {eligible}).",
    "scenario_unknown": "If confirmed: tax credit {sme} (SME) or {not_sme} (non-SME).",
    "missing_costs": "Missing, counted as 0: {fields}.",
    "sme_missing": "SME status unknown — missing: {fields}.",
    # Review appendix
    "appendix_title": "Internal review — not part of the application",
    "sub_eligibility": "Preliminary eligibility assessment",
    "sub_notes": "Consultant notes",
    "sub_inputs": "Input data",
    "verdict": "Preliminary verdict",
    "verdict_eligible": "Likely eligible",
    "verdict_not_eligible": "Likely not eligible",
    "verdict_unsure": "Unclear",
    "registered_in_germany": "Registered in Germany",
    "genuine_rd": "Genuine R&D (not routine engineering)",
    "tri_yes": "Yes",
    "tri_no": "No",
    "tri_unsure": "Unsure",
    "no_notes": "No notes.",
    "note_warning": "Warning",
    "note_info": "Info",
    "origin_system": "System",
    "origin_llm": "AI",
    "col_field": "Field",
    "col_value": "Value",
    "col_source": "Source",
    "estimate_note": "Estimate",
    "conversion_note": "Note",
    "source_quote": "Source",
    "src_user": "Consultant",
    "src_extracted": "Document",
    "src_estimated": "AI estimate",
    "src_missing": "Missing",
    "yes": "Yes",
    "no": "No",
}

DE: dict[str, str] = {
    "eyebrow_claim": "Entwurf BSFZ-Antrag",
    "eyebrow_assessment": "Vorläufige Einschätzung",
    "review_copy": "Prüffassung",
    "claim_year": "Antragsjahr {year}",
    "claim_year_missing": "Antragsjahr nicht angegeben",
    "footer_disclaimer": "Mit KI-Unterstützung erstellter Entwurf — keine Steuerberatung",
    "page": "Seite",
    "of": "von",
    "comment_author": "FZulG-Assistent",
    "rd_unsure_title": "FuE-Charakter unklar",
    "rd_unsure_text": (
        "Die Angaben reichen nicht aus, um zu beurteilen, ob es sich um FuE handelt. "
        "Siehe Prüfhinweise."
    ),
    "sec_summary": "Projektzusammenfassung",
    "sec_uncertainty": "Darstellung der technischen Unsicherheit",
    "sec_activities": "Förderfähige FuE-Tätigkeiten",
    "sec_costs": "Förderfähige Kosten und voraussichtliche Forschungszulage",
    "sec_assessment": "Einschätzung",
    "sec_what_would_change": "Was die Einschätzung ändern könnte",
    "no_content": "Kein Inhalt.",
    "no_activities": "Keine förderfähigen Tätigkeiten identifiziert.",
    "no_change_items": "Keine konkreten Punkte identifiziert.",
    "not_registered": (
        "Das Unternehmen ist nicht in Deutschland ansässig. Die Forschungszulage setzt eine "
        "Steuerpflicht in Deutschland voraus."
    ),
    "conf_strong": "Belastbar",
    "conf_needs_review": "Prüfen",
    "conf_weak": "Schwach",
    "col_activity": "Tätigkeit",
    "col_description": "Beschreibung",
    "col_maps_to": "Bezug",
    "col_item": "Position",
    "col_amount": "€",
    "row_personnel": "FuE-Personalkosten",
    "row_contractor": "Auftragsforschung (zu 70 % förderfähig)",
    "row_contractor_of": "Auftragsforschung: 70 % von {amount}",
    "row_depreciation": "Abschreibungen auf FuE-Wirtschaftsgüter",
    "row_before_cap": "Förderfähige Kosten vor Höchstbetrag",
    "row_cap": "Höchstbetrag von {cap} angewendet",
    "row_eligible": "Förderfähige Kosten",
    "row_rate": "Fördersatz ({sme})",
    "row_rate_plain": "Fördersatz",
    "sme_sme": "KMU",
    "sme_not_sme": "kein KMU",
    "sme_unknown": "KMU-Status unbekannt",
    "rate_unknown": "25 % oder 35 %",
    "row_credit": "Voraussichtliche Forschungszulage",
    "row_credit_if_sme": "Voraussichtliche Forschungszulage als KMU (35 %)",
    "row_credit_if_not_sme": "Voraussichtliche Forschungszulage ohne KMU-Status (25 %)",
    "formula": (
        "Förderfähige Kosten = Personalkosten + 70 % × Auftragsforschung + Abschreibungen, "
        "höchstens 12.000.000 € pro Jahr. Forschungszulage = 25 % der förderfähigen Kosten, "
        "35 % für KMU."
    ),
    "sme_unknown_note": (
        "Der KMU-Status ließ sich nicht bestimmen (KMU: weniger als 250 Beschäftigte und "
        "Jahresumsatz von höchstens 50 Mio. €), daher werden beide Sätze gezeigt."
    ),
    "est_excluded_one": "Ohne 1 unbestätigte KI-Schätzung: {fields}.",
    "est_excluded_many": "Ohne {n} unbestätigte KI-Schätzungen: {fields}.",
    "scenario": "Falls bestätigt: Forschungszulage {credit} (förderfähige Kosten {eligible}).",
    "scenario_unknown": "Falls bestätigt: Forschungszulage {sme} (KMU) oder {not_sme} (kein KMU).",
    "missing_costs": "Fehlt, mit 0 angesetzt: {fields}.",
    "sme_missing": "KMU-Status unbekannt — es fehlt: {fields}.",
    "appendix_title": "Interne Prüfung — nicht Teil des Antrags",
    "sub_eligibility": "Einschätzung der Förderfähigkeit",
    "sub_notes": "Hinweise für die Beratung",
    "sub_inputs": "Eingabedaten",
    "verdict": "Vorläufiges Ergebnis",
    "verdict_eligible": "Voraussichtlich förderfähig",
    "verdict_not_eligible": "Voraussichtlich nicht förderfähig",
    "verdict_unsure": "Unklar",
    "registered_in_germany": "In Deutschland ansässig",
    "genuine_rd": "Echte FuE (keine Routineentwicklung)",
    "tri_yes": "Ja",
    "tri_no": "Nein",
    "tri_unsure": "Unklar",
    "no_notes": "Keine Hinweise.",
    "note_warning": "Warnung",
    "note_info": "Info",
    "origin_system": "System",
    "origin_llm": "KI",
    "col_field": "Feld",
    "col_value": "Wert",
    "col_source": "Quelle",
    "estimate_note": "Schätzung",
    "conversion_note": "Hinweis",
    "source_quote": "Quelle",
    "src_user": "Beratung",
    "src_extracted": "Dokument",
    "src_estimated": "KI-Schätzung",
    "src_missing": "Fehlt",
    "yes": "Ja",
    "no": "Nein",
}

assert EN.keys() == DE.keys(), "en/de label sets must match"


def _keep_units_together(table: dict[str, str]) -> dict[str, str]:
    """Non-breaking space between numbers and units ("25 %", "12.000.000 €", "EUR 12,000,000")."""
    out = {}
    for key, text in table.items():
        text = re.sub(r"(?<=\d) (?=%|€|Mio\.)", "\u00a0", text)
        text = re.sub(r"(?<=Mio\.) (?=€)", "\u00a0", text)
        out[key] = re.sub(r"EUR (?=\d)", "EUR\u00a0", text)
    return out


EN = _keep_units_together(EN)
DE = _keep_units_together(DE)

FIELD_LABELS: dict[str, dict[str, str]] = {
    "en": {key: label for key, (_type, label) in FIELD_SPECS.items()},
    "de": {
        "company_name": "Name des Unternehmens",
        "registered_in_germany": "In Deutschland ansässig",
        "company_activity": "Tätigkeit des Unternehmens",
        "employees": "Anzahl Beschäftigte",
        "annual_revenue_eur": "Jahresumsatz (EUR)",
        "project_description": "Beschreibung des FuE-Projekts",
        "project_headcount": "Am Projekt beteiligte Personen",
        "project_time_share_pct": "Anteil der Arbeitszeit am Projekt (%)",
        "personnel_costs_eur": "FuE-Personalkosten (EUR)",
        "contractor_costs_eur": "Kosten für Auftragsforschung (EUR)",
        "depreciation_eur": "Abschreibungen auf FuE-Wirtschaftsgüter (EUR)",
        "claim_year": "Antragsjahr",
    },
}


def labels(lang: str) -> dict[str, str]:
    """Return the label table for ``"de"``, or the English one for anything else."""
    return DE if lang == "de" else EN


def field_label(key: str, lang: str) -> str:
    """Human label for a profile field key; unknown keys are shown prettified.

    Args:
        key: Field key.
        lang: ``"en"`` or ``"de"``.
    """
    table = FIELD_LABELS["de" if lang == "de" else "en"]
    return table.get(key) or FIELD_LABELS["en"].get(key) or key.replace("_", " ").capitalize()
