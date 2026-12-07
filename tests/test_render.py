from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document

from fzulg.models import RDActivity
from fzulg.render import export_filename, render_docx, render_html, render_pdf
from fzulg.render.formatting import fmt_eur, fmt_pct, fmt_rate, text_blocks
from fzulg.render.labels import DE, EN

from .render_samples import sample_assessment, sample_draft

NB = " "  # amounts and units are joined with a non-breaking space


def _draft(kind: str, language: str):
    return sample_assessment(language=language) if kind == "assessment" else sample_draft(language=language)


# ---------------------------------------------------------------------------
# Formatting / labels / filenames
# ---------------------------------------------------------------------------


def test_eur_formatting():
    assert fmt_eur(1_234_567, "en") == f"EUR{NB}1,234,567"
    assert fmt_eur(1_234_567.4, "de") == f"1.234.567{NB}€"
    assert fmt_eur(None, "en") == "—"
    assert fmt_rate(0.35, "en") == "35%"
    assert fmt_rate(0.25, "de") == f"25{NB}%"
    assert fmt_pct(62.5, "de") == f"62,5{NB}%"


def test_text_blocks():
    blocks = text_blocks("Para one\nline two\n\nIntro:\n- a\n- b")
    assert blocks == [
        {"type": "p", "lines": ["Para one", "line two"]},
        {"type": "p", "lines": ["Intro:"]},
        {"type": "ul", "items": ["a", "b"]},
    ]
    assert text_blocks("") == []


def test_labels_complete_in_both_languages():
    assert EN.keys() == DE.keys()
    assert all(v.strip() for v in DE.values())


def test_export_filename():
    d = sample_draft()
    assert export_filename(d, "pdf") == "FZulG-Draft_Beispiel-Robotik-GmbH_2026-12-07_review.pdf"
    assert export_filename(d, "docx", "clean") == "FZulG-Draft_Beispiel-Robotik-GmbH_2026-12-07_clean.docx"
    d.profile.company_name.value = 'Müller & Söhne / "Test" GmbH'
    assert export_filename(d, ".docx") == "FZulG-Draft_Mueller-Soehne-Test-GmbH_2026-12-07_review.docx"
    d.profile.company_name.value = None
    assert export_filename(d, "pdf").startswith("FZulG-Draft_Unknown-Company_")
    assert export_filename(sample_assessment(), "pdf", "clean") == (
        "FZulG-Assessment_Beispiel-Robotik-GmbH_2026-12-07_clean.pdf"
    )


# ---------------------------------------------------------------------------
# HTML: modes x kinds x languages
# ---------------------------------------------------------------------------

REVIEW_ONLY = {
    # label key -> must appear only in the review copy
    "en": ["Review copy", "Internal review — not part of the application", "Consultant notes", "Input data"],
    "de": ["Prüffassung", "Interne Prüfung — nicht Teil des Antrags", "Hinweise für die Beratung", "Eingabedaten"],
}
NOTE_TEXT = "The state of the art should be documented with references."  # a claim note
MEMO_NOTE_TEXT = "Ask whether any custom algorithms are planned beyond the CMS setup."


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("kind", ["claim", "assessment"])
@pytest.mark.parametrize("mode", ["review", "clean"])
def test_html_matrix(mode, kind, language):
    d = _draft(kind, language)
    L = EN if language == "en" else DE
    html = render_html(d, mode)
    assert html.startswith("<!doctype html>")
    assert f'lang="{language}"' in html
    assert d.project_title in html
    assert "Beispiel Robotik GmbH" in html
    assert ("7 December 2026" if language == "en" else "7. Dezember 2026") in html
    assert L["footer_disclaimer"] in html
    # No filler: no "Project title" label, no helper sentences
    assert "Project title" not in html and "Projekttitel" not in html

    if kind == "claim":
        assert L["eyebrow_claim"] in html
        for key in ("sec_summary", "sec_uncertainty", "sec_costs"):
            assert L[key] in html, key
        assert "Polarisation imaging pipeline" in html
        assert 'class="calc"' in html
        assert ("589,000" if language == "en" else "589.000") in html
        assert ("206,150" if language == "en" else "206.150") in html
    else:
        assert L["eyebrow_assessment"] in html
        for key in ("sec_summary", "sec_assessment", "sec_what_would_change"):
            assert L[key] in html, key
        assert "commercially available technology" in html
        assert "<li>Evidence of systematic experimentation" in html
        # memo: no claim content, no cost figures
        assert 'class="calc"' not in html
        assert 'class="activities"' not in html
        assert L["sec_costs"] not in html and L["sec_activities"] not in html
        assert L["row_eligible"] not in html

    note_text = NOTE_TEXT if kind == "claim" else MEMO_NOTE_TEXT
    reason = d.project_summary.confidence_reason
    if mode == "review":
        for text in REVIEW_ONLY[language]:
            assert text in html, text
        # memos are not scored: no confidence notes
        assert ('class="note note-' in html) == (kind == "claim")
        assert (reason in html) == (kind == "claim")
        assert note_text in html
        assert 'id="review"' in html
        assert (L["sub_eligibility"] in html) == (kind == "claim")
    else:
        for text in REVIEW_ONLY[language]:
            assert text not in html, text
        assert 'class="note' not in html
        assert reason not in html
        assert note_text not in html
        assert 'id="review"' not in html
        assert L["sub_eligibility"] not in html
        for level in ("conf_strong", "conf_needs_review", "conf_weak"):
            assert f"</span>{L[level]}</p>" not in html


def test_html_claim_confidence_notes():
    html = render_html(sample_draft(), "review")
    assert 'class="note note-strong"' in html
    assert 'class="note note-needs_review"' in html
    assert "The accuracy target is stated, but the state of the art is not referenced." in html
    # warnings first in the consultant notes
    assert html.index(NOTE_TEXT) < html.index("Depreciation is assumed to relate only to project equipment.")


def test_html_sme_unknown_german():
    html = render_html(sample_draft(language="de", sme_unknown=True), "review")
    for text in (
        "Antragsjahr 2023",
        "claim for the 2023 tax year",  # verbatim source quote in the input appendix
        "Voraussichtliche Forschungszulage als KMU (35" + NB + "%)",
        "168.000",  # 35 % of 480,000 (estimate + missing excluded)
        "120.000",  # 25 %
        "Der KMU-Status ließ sich nicht bestimmen",
        "Fehlt, mit 0 angesetzt: Kosten für Auftragsforschung.",
        "KMU-Status unbekannt — es fehlt: Anzahl Beschäftigte, Jahresumsatz.",
        "Ohne 1 unbestätigte KI-Schätzung: Abschreibungen auf FuE-Wirtschaftsgüter.",
        f"Falls bestätigt: Forschungszulage 176.750{NB}€ (KMU) oder 126.250{NB}€ (kein KMU).",
        'class="note note-weak"',
        "FuE-Charakter unklar",
        "KI-Schätzung",
        "Fehlt",
    ):
        assert text in html, text


def test_html_estimates_and_scenario():
    d = sample_draft(estimates=True)
    review = render_html(d, "review")
    clean = render_html(d, "clean")
    # headline figures exclude the unconfirmed estimates in both copies
    for html in (review, clean):
        assert "480,000" in html and "168,000" in html
        assert "Contractor costs (70% eligible)" in html
    remark = "Excludes 2 unconfirmed AI estimates: Contractor costs, Depreciation of R&amp;D equipment."
    scenario = f"If confirmed: tax credit EUR{NB}206,150 (eligible costs EUR{NB}589,000)."
    assert remark in review and scenario in review
    assert "Excludes" not in clean and "206,150" not in clean and "589,000" not in clean
    # formula footnote in both copies
    assert "Eligible costs = personnel costs" in review and "Eligible costs = personnel costs" in clean


def test_html_zero_activities():
    for lang, text in (("en", "No qualifying activities identified."), ("de", "Keine förderfähigen Tätigkeiten identifiziert.")):
        d = sample_draft(language=lang, no_activities=True)
        for mode in ("review", "clean"):
            html = render_html(d, mode)
            assert text in html
            assert 'class="activities"' not in html


def test_html_rd_unsure_callout_review_only():
    d = sample_draft(rd_unsure=True)
    assert "R&amp;D character uncertain" in render_html(d, "review")
    assert "R&amp;D character uncertain" not in render_html(d, "clean")
    assert "R&amp;D character uncertain" not in render_html(sample_draft(), "review")


def test_html_memo_not_registered():
    html = render_html(sample_assessment(language="de", registered=False), "clean")
    assert "Das Unternehmen ist nicht in Deutschland ansässig." in html
    assert "nicht in Deutschland ansässig" not in render_html(sample_assessment(language="de"), "clean")


def test_html_cap_applied():
    d = sample_draft()
    c = d.calculation
    c.personnel_costs = c.eligible_before_cap = 15_000_000.0
    c.eligible_costs, c.cap_applied = 12_000_000.0, True
    c.tax_credit = 4_200_000.0
    html = render_html(d, "clean")
    assert "Annual cap of EUR" in html and "12,000,000" in html and "−3,000,000" in html


def test_html_escapes_user_text():
    d = sample_draft()
    d.rd_activities.items.append(
        RDActivity(activity="<script>alert(1)</script>", description="a < b & c", maps_to='"quoted"')
    )
    d.profile.company_name.value = "Evil <b>Corp</b>"
    html = render_html(d)
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "a &lt; b &amp; c" in html
    assert "Evil &lt;b&gt;Corp&lt;/b&gt;" in html
    assert "<b>Corp</b>" not in html


def test_html_handles_empty_content():
    d = sample_draft()
    d.notes = []
    d.project_summary.content = ""
    html = render_html(d)
    assert "No content." in html
    assert "No notes." in html


def test_unknown_mode_falls_back_to_review():
    assert 'id="review"' in render_html(sample_draft(), "bogus")  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------


def _docx(data: bytes):
    assert data[:2] == b"PK"
    doc = Document(io.BytesIO(data))
    paras = [p.text for p in doc.paragraphs]
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith(("Heading", "Title"))]
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    return doc, "\n".join(paras + cells), headings


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("kind", ["claim", "assessment"])
@pytest.mark.parametrize("mode", ["review", "clean"])
def test_docx_matrix(mode, kind, language):
    d = _draft(kind, language)
    L = EN if language == "en" else DE
    doc, text, headings = _docx(render_docx(d, mode))
    assert d.project_title in headings
    assert any(L["sec_summary"] in h for h in headings)
    assert L["footer_disclaimer"] in doc.sections[0].footer.paragraphs[0].text
    comments = list(doc.comments)
    tables_by_header = [t.rows[0].cells[0].text for t in doc.tables]

    if kind == "claim":
        assert any(L["sec_costs"] in h for h in headings)
        assert L["col_item"] in tables_by_header
        activities = [t for t in doc.tables if t.rows[0].cells[0].text == L["col_activity"]]
        assert len(activities) == 1 and len(activities[0].rows) == 4
        assert activities[0].rows[1].cells[0].text == "Polarisation imaging pipeline"
        assert ("206,150" if language == "en" else "206.150") in text
    else:
        assert any(L["sec_what_would_change"] in h for h in headings)
        assert L["col_item"] not in tables_by_header  # no cost table
        assert L["col_activity"] not in tables_by_header
        assert L["sec_costs"] not in text

    if mode == "review":
        assert L["appendix_title"] in text
        assert any(L["sub_inputs"] in h for h in headings)
        n_scored = 4 if kind == "claim" else 0  # memos are not scored
        assert len(comments) == n_scored
        assert all(c.author == L["comment_author"] for c in comments)
        if comments:
            assert comments[0].text.startswith(f"{L['conf_strong']} — ")
    else:
        assert comments == []
        assert L["appendix_title"] not in text
        assert not any(L["sub_inputs"] in h for h in headings)
        assert (NOTE_TEXT if kind == "claim" else MEMO_NOTE_TEXT) not in text
        assert L["col_field"] not in tables_by_header


def test_docx_cost_comment_has_estimate_remarks():
    doc, text, _ = _docx(render_docx(sample_draft(estimates=True), "review"))
    cost_comment = list(doc.comments)[-1].text
    assert cost_comment.startswith("Weak — ")
    assert "Excludes 2 unconfirmed AI estimates" in cost_comment
    assert f"EUR{NB}206,150" in cost_comment
    assert "206,150" not in text  # scenario only lives in the comment
    clean_doc, clean_text, _ = _docx(render_docx(sample_draft(estimates=True), "clean"))
    assert list(clean_doc.comments) == [] and "206,150" not in clean_text


def test_docx_zero_activities_and_unsure_callout():
    doc, text, _ = _docx(render_docx(sample_draft(no_activities=True, rd_unsure=True), "review"))
    assert "No qualifying activities identified." in text
    assert "R&D character uncertain" in text
    assert not any(t.rows[0].cells[0].text == "Activity" for t in doc.tables)
    _, clean_text, _ = _docx(render_docx(sample_draft(rd_unsure=True), "clean"))
    assert "R&D character uncertain" not in clean_text


# ---------------------------------------------------------------------------
# PDF
# ---------------------------------------------------------------------------


def _chromium_available() -> bool:
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as p:
            return Path(p.chromium.executable_path).exists()
    except Exception:
        return False


@pytest.mark.skipif(not _chromium_available(), reason="Playwright chromium not installed")
@pytest.mark.parametrize(
    ("draft", "mode"),
    [
        (lambda: sample_draft(language="de", sme_unknown=True), "review"),
        (lambda: sample_assessment(), "clean"),
    ],
    ids=["claim-de-review", "memo-en-clean"],
)
def test_pdf_renders(draft, mode):
    data = render_pdf(draft(), mode)
    assert data.startswith(b"%PDF")
    assert len(data) > 10_000
