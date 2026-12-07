"""Build a language- and mode-specific, fully formatted view model of a ``Draft``.

Both the HTML template and the DOCX renderer consume this dictionary, so every formatting,
label and "what is shown in which mode" decision is made exactly once, here.

Shape (abridged)::

    {
      "lang", "L", "mode", "review", "kind",
      "eyebrow", "title", "meta": [str, ...], "footer": str, "rd_unsure": bool,
      "sections": [
        {"id", "num", "title", "type": "text" | "activities" | "costs" | "bullets",
         "blocks" | "items" | "calc", "empty",
         "note": None | {"level", "label", "reason", "remarks": [str, ...]}},
      ],
      "appendix": None | {"title", "eligibility": dict | None, "notes": [...], "inputs": [...],
                          "subs": {"eligibility": "A.1 ...", ...}},
    }

``note`` is only ever set in review mode, ``appendix`` is None in clean mode.
"""

from __future__ import annotations

import re
from typing import Any

from fzulg.models import FIELD_SPECS, COST_FIELDS, CostCalculation, Draft, ExportMode, FieldValue, Source

from .formatting import MISSING, fmt_date, fmt_eur, fmt_number, fmt_pct, fmt_rate, text_blocks
from .labels import field_label, labels

LEVELS = ("strong", "needs_review", "weak")


def normalise_mode(mode: str | None) -> ExportMode:
    """Return ``"clean"`` for ``"clean"`` and ``"review"`` for anything else."""
    return "clean" if mode == "clean" else "review"


def short_field_label(key: str, lang: str) -> str:
    """Field label without a trailing unit, e.g. ``Contractor costs`` instead of ``Contractor costs (EUR)``.

    Args:
        key: Field key.
        lang: ``"en"`` or ``"de"``.
    """
    return re.sub(r"\s*\((EUR|%)\)$", "", field_label(key, lang))


def _to_number(value: Any) -> float | None:
    """Parse a number from an int, float or string in English (``1,234.5``) or German (``1.234,5``) style.

    Returns:
        The number, or None for booleans and unparseable values.
    """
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
    """Display string for a profile field value.

    Args:
        key: Field key; decides the format (yes/no, EUR amount, percentage, year, plain number or text).
        fv: The field.
        lang: ``"en"`` or ``"de"``.

    Returns:
        The formatted value, or ``—`` when missing.
    """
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
        if key == "claim_year":
            return str(int(num))
        if key.endswith("_eur"):
            return fmt_eur(num, lang)
        if key.endswith("_pct"):
            return fmt_pct(num, lang)
        return fmt_number(num, lang, 0 if abs(num - round(num)) < 1e-9 else 1)
    return str(value)


def _source(fv: FieldValue) -> str:
    """Return the provenance key shown in the appendix: ``user``, ``extracted``, ``estimated`` or ``missing``."""
    if fv.missing:
        return "missing"
    if isinstance(fv.source, Source):
        return fv.source.value
    return fv.source or "user"


def _note(level: str, reason: str, L: dict[str, str], remarks: list[str] | None = None) -> dict[str, Any]:
    """Build a review-copy margin note.

    Args:
        level: ``"strong"``, ``"needs_review"`` or ``"weak"`` (anything else becomes ``needs_review``).
        reason: One-sentence reason for the level.
        L: Label table for the document language.
        remarks: Extra lines shown under the reason, e.g. excluded estimates.

    Returns:
        ``{"level", "label", "reason", "remarks"}``.
    """
    level = level if level in LEVELS else "needs_review"
    return {
        "level": level,
        "label": L[f"conf_{level}"],
        "reason": (reason or "").strip(),
        "remarks": [r for r in (remarks or []) if r],
    }


# ---------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------


def _calc_view(c: CostCalculation, lang: str, L: dict[str, str], review: bool) -> dict[str, Any]:
    """Build the cost table, its footnotes and (review copy only) its margin note.

    Args:
        c: The calculation.
        lang: ``"en"`` or ``"de"``.
        L: Label table for ``lang``.
        review: Whether to build the margin note.

    Returns:
        ``{"rows", "col_item", "col_amount", "footnotes", "sme_unknown", "note"}``. Each row is
        ``{"label", "value", "kind"}`` where ``kind`` drives the rule above it in the table.
    """
    num = lambda v: fmt_number(round(v), lang)  # noqa: E731  (amount column is headed "EUR" / "€")
    eur = lambda v: fmt_eur(v, lang)  # noqa: E731
    sme_unknown = c.sme_status == "unknown" or c.tax_credit is None or c.rate is None

    contractor_label = (
        L["row_contractor_of"].format(amount=eur(c.contractor_costs)) if c.contractor_costs else L["row_contractor"]
    )
    rows: list[dict[str, Any]] = [
        {"label": L["row_personnel"], "value": num(c.personnel_costs)},
        {"label": contractor_label, "value": num(c.contractor_eligible)},
        {"label": L["row_depreciation"], "value": num(c.depreciation)},
    ]
    if c.cap_applied:
        rows += [
            {"label": L["row_before_cap"], "value": num(c.eligible_before_cap), "kind": "subtotal"},
            {"label": L["row_cap"].format(cap=eur(c.cap)), "value": "−" + num(c.eligible_before_cap - c.eligible_costs)},
        ]
    rows.append({"label": L["row_eligible"], "value": num(c.eligible_costs), "kind": "total"})
    if sme_unknown:
        rows += [
            {"label": L["row_rate_plain"], "value": L["rate_unknown"]},
            {"label": L["row_credit_if_sme"], "value": num(c.tax_credit_if_sme), "kind": "result"},
            {"label": L["row_credit_if_not_sme"], "value": num(c.tax_credit_if_not_sme), "kind": "result2"},
        ]
    else:
        rows += [
            {"label": L["row_rate"].format(sme=L[f"sme_{c.sme_status}"]), "value": fmt_rate(c.rate, lang)},
            {"label": L["row_credit"], "value": num(c.tax_credit), "kind": "result"},
        ]
    for r in rows:
        r.setdefault("kind", "")

    footnotes = [L["formula"]]
    if sme_unknown:
        footnotes.append(L["sme_unknown_note"])

    note = None
    if review:
        remarks: list[str] = []
        est = list(c.estimated_inputs)
        if est:
            fields = ", ".join(short_field_label(k, lang) for k in est)
            key = "est_excluded_one" if len(est) == 1 else "est_excluded_many"
            remarks.append(L[key].format(n=len(est), fields=fields))
            s = c.scenario
            if s is not None:
                if s.tax_credit is not None and s.sme_status != "unknown":
                    remarks.append(L["scenario"].format(credit=eur(s.tax_credit), eligible=eur(s.eligible_costs)))
                else:
                    remarks.append(
                        L["scenario_unknown"].format(
                            sme=eur(s.tax_credit_if_sme), not_sme=eur(s.tax_credit_if_not_sme)
                        )
                    )
        missing_costs = [k for k in c.missing_inputs if k in COST_FIELDS]
        if missing_costs:
            remarks.append(L["missing_costs"].format(fields=", ".join(short_field_label(k, lang) for k in missing_costs)))
        missing_size = [k for k in c.missing_inputs if k not in COST_FIELDS]
        if missing_size:
            remarks.append(L["sme_missing"].format(fields=", ".join(short_field_label(k, lang) for k in missing_size)))
        note = _note(c.confidence, c.confidence_reason, L, remarks)

    return {
        "rows": rows,
        "col_item": L["col_item"],
        "col_amount": L["col_amount"],
        "footnotes": footnotes,
        "sme_unknown": sme_unknown,
        "note": note,
    }


# ---------------------------------------------------------------------------
# Review appendix
# ---------------------------------------------------------------------------


def _inputs(draft: Draft, lang: str, L: dict[str, str]) -> list[dict[str, Any]]:
    """Build the appendix table of every intake field with its value, source, quote and note."""
    rows = []
    for key in FIELD_SPECS:
        fv = draft.profile.field(key)
        src = _source(fv)
        value = format_field_value(key, fv, lang)
        rows.append(
            {
                "key": key,
                "label": field_label(key, lang),
                "value": value,
                "blocks": text_blocks(value) if FIELD_SPECS[key][0] is str and value != MISSING else [],
                "source": src,
                "source_label": L.get(f"src_{src}", src),
                "note": (fv.estimate_note or "").strip(),
                # conversion notes on extracted values are not estimates
                "note_label": L["estimate_note"] if src == "estimated" else L["conversion_note"],
                "excerpt": (fv.source_excerpt or "").strip() if src == "extracted" else "",
            }
        )
    return rows


def _notes(draft: Draft, L: dict[str, str]) -> list[dict[str, Any]]:
    """Build the appendix list of consultant notes, warnings first."""
    return [
        {
            "text": n.text.strip(),
            "severity": n.severity,
            "severity_label": L["note_warning"] if n.severity == "warning" else L["note_info"],
            "origin": n.origin,
            "origin_label": L["origin_system"] if n.origin == "system" else L["origin_llm"],
        }
        # warnings first, original order otherwise (sorted() is stable)
        for n in sorted(draft.notes, key=lambda n: 0 if n.severity == "warning" else 1)
        if n.text and n.text.strip()
    ]


def _eligibility(draft: Draft, L: dict[str, str]) -> dict[str, Any]:
    """Build the appendix eligibility table (verdict and both checks) and the reasoning blocks."""
    e = draft.eligibility
    tri = lambda v: L.get(f"tri_{v}", v)  # noqa: E731
    tri_level = {"yes": "strong", "no": "weak", "unsure": "needs_review"}
    verdict_level = {"eligible": "strong", "not_eligible": "weak", "unsure": "needs_review"}
    return {
        "rows": [
            {"label": L["verdict"], "value": L.get(f"verdict_{e.verdict}", e.verdict),
             "level": verdict_level.get(e.verdict, "needs_review"), "strong": True},
            {"label": L["registered_in_germany"], "value": tri(e.registered_in_germany),
             "level": tri_level.get(e.registered_in_germany, "needs_review"), "strong": False},
            {"label": L["genuine_rd"], "value": tri(e.genuine_rd), "level": tri_level.get(e.genuine_rd, "needs_review"),
             "strong": False},
        ],
        "reasoning_blocks": text_blocks(e.reasoning),
    }


# ---------------------------------------------------------------------------
# Whole document
# ---------------------------------------------------------------------------


def _claim_year(draft: Draft, L: dict[str, str]) -> str:
    """Return the claim-year line for the document header."""
    year = draft.profile.value("claim_year")
    return L["claim_year"].format(year=int(year)) if year is not None else L["claim_year_missing"]


def build_context(draft: Draft, mode: ExportMode = "review") -> dict[str, Any]:
    """Build the view model both renderers use (shape in the module docstring).

    Args:
        draft: Draft to render. Its ``language`` selects the labels and number formats.
        mode: ``"review"`` adds margin notes and the appendix; ``"clean"`` leaves them out.

    Returns:
        The view model dictionary.
    """
    lang = draft.language if draft.language in ("en", "de") else "en"
    mode = normalise_mode(mode)
    review = mode == "review"
    L = labels(lang)
    p = draft.profile
    kind = "assessment" if draft.kind == "assessment" else "claim"

    company = p.value("company_name")
    company = str(company).strip() if company is not None else MISSING

    def scored(section) -> dict[str, Any] | None:
        return _note(section.confidence, section.confidence_reason, L) if review and section else None

    sections: list[dict[str, Any]] = [
        {
            "id": "summary",
            "title": L["sec_summary"],
            "type": "text",
            "blocks": text_blocks(draft.project_summary.content),
            "empty": L["no_content"],
            # memos are not scored: the summary is a neutral restatement
            "note": scored(draft.project_summary) if kind == "claim" else None,
        }
    ]

    if kind == "claim":
        tu = draft.technical_uncertainty
        sections.append(
            {
                "id": "uncertainty",
                "title": L["sec_uncertainty"],
                "type": "text",
                "blocks": text_blocks(tu.content if tu else ""),
                "empty": L["no_content"],
                "note": scored(tu),
            }
        )
        acts = draft.rd_activities
        sections.append(
            {
                "id": "activities",
                "title": L["sec_activities"],
                "type": "activities",
                "items": [
                    {
                        "activity": a.activity,
                        "description_blocks": text_blocks(a.description),
                        "maps_to": a.maps_to,
                    }
                    for a in (acts.items if acts else [])
                ],
                "empty": L["no_activities"],
                "cols": [L["col_activity"], L["col_description"], L["col_maps_to"]],
                "note": scored(acts),
            }
        )
        if draft.calculation is not None:
            calc = _calc_view(draft.calculation, lang, L, review)
            sections.append(
                {
                    "id": "costs",
                    "title": L["sec_costs"],
                    "type": "costs",
                    "calc": calc,
                    "empty": "",
                    "note": calc["note"],
                }
            )
    else:
        memo = draft.assessment
        blocks = text_blocks(memo.why_not_rd if memo else "")
        if draft.eligibility.registered_in_germany == "no":
            blocks = [{"type": "p", "lines": [L["not_registered"]]}] + blocks
        sections.append(
            {
                "id": "assessment",
                "title": L["sec_assessment"],
                "type": "text",
                "blocks": blocks,
                "empty": L["no_content"],
                "note": None,
            }
        )
        sections.append(
            {
                "id": "what_would_change",
                "title": L["sec_what_would_change"],
                "type": "bullets",
                "items": [s.strip() for s in (memo.what_would_change if memo else []) if s and s.strip()],
                "empty": L["no_change_items"],
                "note": None,
            }
        )

    for i, s in enumerate(sections, start=1):
        s["num"] = str(i)

    appendix = None
    if review:
        parts = (["eligibility"] if kind == "claim" else []) + ["notes", "inputs"]
        subs = {part: f"A.{i}  {L['sub_' + part]}" for i, part in enumerate(parts, start=1)}
        appendix = {
            "title": L["appendix_title"],
            "subs": subs,
            "eligibility": _eligibility(draft, L) if kind == "claim" else None,
            "notes": _notes(draft, L),
            "inputs": _inputs(draft, lang, L),
        }

    eyebrow = L["eyebrow_assessment"] if kind == "assessment" else L["eyebrow_claim"]
    if review:
        eyebrow = f"{eyebrow} · {L['review_copy']}"

    return {
        "lang": lang,
        "L": L,
        "mode": mode,
        "review": review,
        "kind": kind,
        "company": company,
        "eyebrow": eyebrow,
        "doc_label": L["eyebrow_assessment"] if kind == "assessment" else L["eyebrow_claim"],
        "title": (draft.project_title or "").strip() or MISSING,
        "meta": [company, _claim_year(draft, L), fmt_date(draft.created_at, lang)],
        "footer": L["footer_disclaimer"],
        "rd_unsure": review and kind == "claim" and draft.eligibility.genuine_rd == "unsure",
        "sections": sections,
        "appendix": appendix,
    }
