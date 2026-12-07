"""Static text for the rendered draft, in English and German.

Every heading, label and fixed sentence of the exported document lives here so the
HTML and DOCX renderers stay language-agnostic. ``labels(lang)`` returns the dictionary
for ``draft.language`` (falling back to English for anything unexpected).
"""

from __future__ import annotations

from fzulg.models import FIELD_SPECS

EN: dict[str, str] = {
    # Header
    "doc_title": "BSFZ Application Draft",
    "doc_subtitle": "Research allowance (Forschungszulagengesetz, FZulG)",
    "company": "Company",
    "claim_year": "Claim year",
    "claim_year_current": "Current year",
    "claim_year_past": "Previous year (within last 4 years)",
    "generated": "Generated on",
    "disclaimer_title": "Draft — not tax advice",
    "disclaimer": (
        "This draft was generated with AI assistance. It is not tax advice. All content, "
        "figures and assessments must be verified by a qualified consultant before "
        "submission to the BSFZ."
    ),
    "review_hint": (
        "Internal review copy: the confidence ratings next to the section headings are for "
        "the consultant and are not part of the application."
    ),
    # Sections
    "sec_summary": "Project title and summary",
    "sec_uncertainty": "Statement of technical uncertainty",
    "sec_activities": "Qualifying R&D activities",
    "sec_costs": "Estimated eligible costs and indicative tax credit",
    "sec_eligibility": "Eligibility assessment",
    "sec_notes": "Notes for the consultant",
    "sec_appendix": "Appendix: Input data",
    "project_title": "Project title",
    "no_content": "No content.",
    # Confidence
    "confidence": "Confidence",
    "conf_strong": "Strong",
    "conf_needs_review": "Needs review",
    "conf_weak": "Weak",
    # Activities
    "col_activity": "Activity",
    "col_description": "Description",
    "col_maps_to": "Maps to",
    "no_activities": "No R&D activities were identified.",
    # Costs
    "col_item": "Item",
    "col_amount": "Amount",
    "row_personnel": "R&D personnel costs",
    "row_contractor": "Contractor costs",
    "row_contractor_eligible": "Eligible share of contractor costs (70%)",
    "row_depreciation": "Depreciation of R&D equipment",
    "row_before_cap": "Eligible costs before cap",
    "row_cap": "Cap (maximum assessment basis per year)",
    "cap_applied": "applied",
    "cap_not_applied": "not applied",
    "row_eligible": "Eligible costs (assessment basis)",
    "row_sme": "SME status",
    "sme_sme": "SME",
    "sme_not_sme": "Not an SME",
    "sme_unknown": "Unknown",
    "row_rate": "Funding rate",
    "row_credit": "Indicative tax credit",
    "row_credit_if_sme": "Indicative tax credit if SME (35%)",
    "row_credit_if_not_sme": "Indicative tax credit if not an SME (25%)",
    "rate_unknown": "25% or 35% (see below)",
    "sme_unknown_note": (
        "SME status could not be determined from the available data (an SME has fewer than "
        "250 employees and annual revenue of at most EUR 50 million). Both possible results "
        "are shown."
    ),
    "formula_label": "Formula",
    "formula": (
        "Eligible costs = personnel costs + 70% × contractor costs + depreciation, capped at "
        "EUR 12,000,000 per year. Tax credit = 25% of eligible costs (35% for SMEs)."
    ),
    "missing_title": "Missing inputs",
    "missing_intro": "The following inputs are missing and were counted as 0:",
    "estimated_title": "Estimated inputs",
    "estimated_intro": "The following inputs are estimates, not confirmed figures:",
    "calc_warnings_title": "Calculation warnings",
    # Eligibility
    "eligibility_hint": (
        "Naive preliminary assessment, combining registration in Germany with an AI judgement "
        "of whether the project is genuine R&D rather than routine engineering. It does not "
        "replace a review against the FZulG criteria."
    ),
    "verdict": "Preliminary verdict",
    "verdict_eligible": "Likely eligible",
    "verdict_not_eligible": "Likely not eligible",
    "verdict_unsure": "Unclear",
    "registered_in_germany": "Registered in Germany",
    "genuine_rd": "Genuine R&D (not routine engineering)",
    "reasoning": "Reasoning",
    "tri_yes": "Yes",
    "tri_no": "No",
    "tri_unsure": "Unsure",
    # Notes
    "no_notes": "No notes.",
    "note_warning": "Warning",
    "note_info": "Info",
    "origin_system": "System",
    "origin_llm": "AI",
    # Appendix
    "col_field": "Field",
    "col_value": "Value",
    "col_source": "Source",
    "col_note": "Estimate note",
    "src_user": "Entered by user",
    "src_extracted": "Extracted from document",
    "src_estimated": "Estimated",
    "src_missing": "Missing",
    "yes": "Yes",
    "no": "No",
    # Footer
    "page": "Page",
    "of": "of",
}

DE: dict[str, str] = {
    "doc_title": "Entwurf BSFZ-Antrag",
    "doc_subtitle": "Forschungszulage (Forschungszulagengesetz, FZulG)",
    "company": "Unternehmen",
    "claim_year": "Antragsjahr",
    "claim_year_current": "Laufendes Jahr",
    "claim_year_past": "Vorjahr (innerhalb der letzten 4 Jahre)",
    "generated": "Erstellt am",
    "disclaimer_title": "Entwurf — keine Steuerberatung",
    "disclaimer": (
        "Dieser Entwurf wurde mit KI-Unterstützung erstellt. Er stellt keine Steuerberatung "
        "dar. Alle Inhalte, Zahlen und Einschätzungen müssen vor der Einreichung bei der BSFZ "
        "von einer fachkundigen Beraterin bzw. einem fachkundigen Berater geprüft werden."
    ),
    "review_hint": (
        "Interne Prüffassung: Die Konfidenzbewertungen neben den Abschnittsüberschriften "
        "dienen der Beratung und sind nicht Teil des Antrags."
    ),
    "sec_summary": "Projekttitel und Zusammenfassung",
    "sec_uncertainty": "Darstellung der technischen Unsicherheit",
    "sec_activities": "Förderfähige FuE-Tätigkeiten",
    "sec_costs": "Geschätzte förderfähige Kosten und voraussichtliche Forschungszulage",
    "sec_eligibility": "Einschätzung der Förderfähigkeit",
    "sec_notes": "Hinweise für die Beratung",
    "sec_appendix": "Anhang: Eingabedaten",
    "project_title": "Projekttitel",
    "no_content": "Kein Inhalt.",
    "confidence": "Konfidenz",
    "conf_strong": "Belastbar",
    "conf_needs_review": "Prüfen",
    "conf_weak": "Schwach",
    "col_activity": "Tätigkeit",
    "col_description": "Beschreibung",
    "col_maps_to": "Bezug zum Projekt",
    "no_activities": "Es wurden keine FuE-Tätigkeiten identifiziert.",
    "col_item": "Position",
    "col_amount": "Betrag",
    "row_personnel": "FuE-Personalkosten",
    "row_contractor": "Kosten für Auftragsforschung",
    "row_contractor_eligible": "Förderfähiger Anteil Auftragsforschung (70 %)",
    "row_depreciation": "Abschreibungen auf FuE-Wirtschaftsgüter",
    "row_before_cap": "Förderfähige Kosten vor Höchstbetrag",
    "row_cap": "Höchstbetrag der Bemessungsgrundlage pro Jahr",
    "cap_applied": "angewendet",
    "cap_not_applied": "nicht angewendet",
    "row_eligible": "Förderfähige Kosten (Bemessungsgrundlage)",
    "row_sme": "KMU-Status",
    "sme_sme": "KMU",
    "sme_not_sme": "Kein KMU",
    "sme_unknown": "Unbekannt",
    "row_rate": "Fördersatz",
    "row_credit": "Voraussichtliche Forschungszulage",
    "row_credit_if_sme": "Voraussichtliche Forschungszulage als KMU (35 %)",
    "row_credit_if_not_sme": "Voraussichtliche Forschungszulage ohne KMU-Status (25 %)",
    "rate_unknown": "25 % oder 35 % (siehe unten)",
    "sme_unknown_note": (
        "Der KMU-Status konnte aus den vorliegenden Daten nicht bestimmt werden (KMU: weniger "
        "als 250 Beschäftigte und Jahresumsatz von höchstens 50 Mio. €). Beide möglichen "
        "Ergebnisse werden angezeigt."
    ),
    "formula_label": "Formel",
    "formula": (
        "Förderfähige Kosten = Personalkosten + 70 % × Auftragsforschung + Abschreibungen, "
        "höchstens 12.000.000 € pro Jahr. Forschungszulage = 25 % der förderfähigen Kosten "
        "(35 % für KMU)."
    ),
    "missing_title": "Fehlende Angaben",
    "missing_intro": "Folgende Angaben fehlen und wurden mit 0 angesetzt:",
    "estimated_title": "Geschätzte Angaben",
    "estimated_intro": "Folgende Angaben sind Schätzungen, keine bestätigten Werte:",
    "calc_warnings_title": "Hinweise zur Berechnung",
    "eligibility_hint": (
        "Vereinfachte vorläufige Einschätzung auf Basis des Sitzes in Deutschland und einer "
        "KI-Einschätzung, ob es sich um echte FuE statt Routineentwicklung handelt. Sie ersetzt "
        "keine Prüfung anhand der Kriterien des FZulG."
    ),
    "verdict": "Vorläufiges Ergebnis",
    "verdict_eligible": "Voraussichtlich förderfähig",
    "verdict_not_eligible": "Voraussichtlich nicht förderfähig",
    "verdict_unsure": "Unklar",
    "registered_in_germany": "In Deutschland registriert",
    "genuine_rd": "Echte FuE (keine Routineentwicklung)",
    "reasoning": "Begründung",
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
    "col_note": "Hinweis zur Schätzung",
    "src_user": "Nutzereingabe",
    "src_extracted": "Aus Dokument übernommen",
    "src_estimated": "Geschätzt",
    "src_missing": "Fehlt",
    "yes": "Ja",
    "no": "Nein",
    "page": "Seite",
    "of": "von",
}

assert EN.keys() == DE.keys(), "en/de label sets must match"

FIELD_LABELS: dict[str, dict[str, str]] = {
    "en": {key: label for key, (_type, label) in FIELD_SPECS.items()},
    "de": {
        "company_name": "Name des Unternehmens",
        "registered_in_germany": "In Deutschland registriert",
        "company_activity": "Tätigkeit des Unternehmens",
        "employees": "Anzahl Beschäftigte",
        "annual_revenue_eur": "Jahresumsatz (EUR)",
        "project_description": "Beschreibung des FuE-Projekts",
        "project_headcount": "Am Projekt beteiligte Personen",
        "project_time_share_pct": "Anteil der Arbeitszeit am Projekt (%)",
        "personnel_costs_eur": "FuE-Personalkosten (EUR)",
        "contractor_costs_eur": "Kosten für Auftragsforschung (EUR)",
        "depreciation_eur": "Abschreibungen auf FuE-Wirtschaftsgüter (EUR)",
    },
}


def labels(lang: str) -> dict[str, str]:
    return DE if lang == "de" else EN


def field_label(key: str, lang: str) -> str:
    """Human label for a profile field key; unknown keys are shown prettified."""
    table = FIELD_LABELS["de" if lang == "de" else "en"]
    return table.get(key) or FIELD_LABELS["en"].get(key) or key.replace("_", " ").capitalize()
