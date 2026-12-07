"""Build a language-specific, fully formatted view model of a ``Draft``.

Both the HTML template and the DOCX renderer consume this dictionary, so all formatting
and label decisions are made exactly once.
"""

from __future__ import annotations

import re
from typing import Any

from fzulg.models import FIELD_SPECS, CostCalculation, Draft, FieldValue, Source

from .formatting import MISSING, fmt_date, fmt_eur, fmt_number, fmt_pct, fmt_rate, text_blocks
from .labels import field_label, labels


def _badge(level: str, reason: str, L: dict[str, str]) -> dict[str, str]:
    level = level if level in ("strong", "needs_review", "weak") else "needs_review"
    return {"level": level, "label": L[f"conf_{level}"], "reason": reason or ""}


def _to_number(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = re.sub(r"[^\d,.\-]", "", value)
        if not s:
            return None
        # Accept both "1,234.5" and "1.234,5"
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".") if s.rfind(",") > s.rfind(".") else s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".") if len(s.split(",")[-1]) != 3 else s.replace(",", "")
        try:
            return float(s)
        except ValueError:
            return None
    return None


def format_field_value(key: str, fv: FieldValue, lang: str) -> str:
    """Display string for a profile field value (``—`` when missing)."""
    if fv.missing:
        return MISSING
    L = labels(lang)
    value = fv.value
    py_type = FIELD_SPECS.get(key, (str, ""))[0]
    if py_type is bool:
        if isinstance(value, str):
            low = value.strip().lower()
            if low in ("true", "yes", "ja", "1"):
                return L["yes"]
            if low in ("false", "no", "nein", "0"):
                return L["no"]
            return value
        return L["yes"] if value else L["no"]
    if py_type in (int, float):
        num = _to_number(value)
        if num is None:
            return str(value)
        if key.endswith("_eur"):
            return fmt_eur(num, lang)
        if key.endswith("_pct"):
            return fmt_pct(num, lang)
        return fmt_number(num, lang, 0 if abs(num - round(num)) < 1e-9 else 1)
    return str(value)


def _source(fv: FieldValue) -> str:
    if fv.missing:
        return "missing"
    if isinstance(fv.source, Source):
        return fv.source.value
    return fv.source or "user"


def _calc_context(c: CostCalculation, lang: str, L: dict[str, str]) -> dict[str, Any]:
    eur = lambda v: fmt_eur(v, lang)  # noqa: E731
    sme_unknown = c.sme_status == "unknown"
    cap_state = L["cap_applied"] if c.cap_applied else L["cap_not_applied"]
    rows: list[dict[str, Any]] = [
        {"label": L["row_personnel"], "value": eur(c.personnel_costs)},
        {"label": L["row_contractor"], "value": eur(c.contractor_costs), "muted": True},
        {"label": L["row_contractor_eligible"], "value": eur(c.contractor_eligible)},
        {"label": L["row_depreciation"], "value": eur(c.depreciation)},
        {"label": L["row_before_cap"], "value": eur(c.eligible_before_cap), "subtotal": True},
        {
            "label": L["row_cap"],
            "value": f"{eur(c.cap)} ({cap_state})",
            "flag": c.cap_applied,
        },
        {"label": L["row_eligible"], "value": eur(c.eligible_costs), "total": True},
        {"label": L["row_sme"], "value": L[f"sme_{c.sme_status}"], "flag": sme_unknown},
    ]
    if sme_unknown or c.tax_credit is None:
        rows += [
            {"label": L["row_rate"], "value": L["rate_unknown"]},
            {"label": L["row_credit_if_sme"], "value": eur(c.tax_credit_if_sme), "result": True},
            {"label": L["row_credit_if_not_sme"], "value": eur(c.tax_credit_if_not_sme), "result": True},
        ]
    else:
        rows += [
            {"label": L["row_rate"], "value": fmt_rate(c.rate, lang)},
            {"label": L["row_credit"], "value": eur(c.tax_credit), "result": True},
        ]
    for r in rows:
        r["cls"] = " ".join(k for k in ("muted", "subtotal", "total", "result", "flag") if r.get(k))
    return {
        "rows": rows,
        "sme_unknown": sme_unknown or c.tax_credit is None,
        "missing": [field_label(k, lang) for k in c.missing_inputs],
        "estimated": [field_label(k, lang) for k in c.estimated_inputs],
        "warnings": [w for w in c.warnings if w and w.strip()],
        "badge": _badge(c.confidence, c.confidence_reason, L),
    }


def build_context(draft: Draft) -> dict[str, Any]:
    lang = draft.language if draft.language in ("en", "de") else "en"
    L = labels(lang)
    p = draft.profile

    company = p.value("company_name")
    company = str(company).strip() if company is not None else MISSING

    elig = draft.eligibility
    tri = lambda v: L.get(f"tri_{v}", v)  # noqa: E731

    appendix = []
    for key in FIELD_SPECS:
        fv = p.field(key)
        src = _source(fv)
        value = format_field_value(key, fv, lang)
        appendix.append(
            {
                "key": key,
                "label": field_label(key, lang),
                "value": value,
                "blocks": text_blocks(value) if FIELD_SPECS[key][0] is str and value != MISSING else [],
                "source": src,
                "source_label": L.get(f"src_{src}", src),
                "note": fv.estimate_note or "",
            }
        )

    return {
        "lang": lang,
        "L": L,
        "company": company,
        "claim_year": L["claim_year_past"] if p.claim_year == "past" else L["claim_year_current"],
        "generated": fmt_date(draft.created_at, lang),
        "project_title": (draft.project_title or "").strip() or MISSING,
        "summary": {
            "blocks": text_blocks(draft.project_summary.content),
            "badge": _badge(draft.project_summary.confidence, draft.project_summary.confidence_reason, L),
        },
        "uncertainty": {
            "blocks": text_blocks(draft.technical_uncertainty.content),
            "badge": _badge(
                draft.technical_uncertainty.confidence, draft.technical_uncertainty.confidence_reason, L
            ),
        },
        "activities": {
            "items": [
                {
                    "activity": a.activity,
                    "description": a.description,
                    "description_blocks": text_blocks(a.description),
                    "maps_to": a.maps_to,
                }
                for a in draft.rd_activities.items
            ],
            "badge": _badge(draft.rd_activities.confidence, draft.rd_activities.confidence_reason, L),
        },
        "calc": _calc_context(draft.calculation, lang, L),
        "eligibility": {
            "verdict": elig.verdict,
            "verdict_label": L.get(f"verdict_{elig.verdict}", elig.verdict),
            "registered": elig.registered_in_germany,
            "registered_label": tri(elig.registered_in_germany),
            "genuine_rd": elig.genuine_rd,
            "genuine_rd_label": tri(elig.genuine_rd),
            "reasoning_blocks": text_blocks(elig.reasoning),
        },
        "notes": [
            {
                "text": n.text,
                "severity": n.severity,
                "severity_label": L["note_warning"] if n.severity == "warning" else L["note_info"],
                "origin": n.origin,
                "origin_label": L["origin_system"] if n.origin == "system" else L["origin_llm"],
            }
            # warnings first, original order otherwise
            for n in sorted(draft.notes, key=lambda n: 0 if n.severity == "warning" else 1)
            if n.text and n.text.strip()
        ],
        "appendix": appendix,
    }
