from __future__ import annotations

import io
from pathlib import Path

import pytest
from docx import Document

from fzulg.models import RDActivity
from fzulg.render import export_filename, render_docx, render_html, render_pdf
from fzulg.render.formatting import fmt_eur, fmt_pct, fmt_rate, text_blocks

from .render_samples import sample_draft


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------


def test_eur_formatting():
    assert fmt_eur(1_234_567, "en") == "EUR 1,234,567"
    assert fmt_eur(1_234_567.4, "de") == "1.234.567 €"
    assert fmt_eur(None, "en") == "—"
    assert fmt_rate(0.35, "en") == "35%"
    assert fmt_rate(0.25, "de") == "25 %"
    assert fmt_pct(62.5, "de") == "62,5 %"


def test_text_blocks():
    blocks = text_blocks("Para one\nline two\n\nIntro:\n- a\n- b")
    assert blocks == [
        {"type": "p", "lines": ["Para one", "line two"]},
        {"type": "p", "lines": ["Intro:"]},
        {"type": "ul", "items": ["a", "b"]},
    ]
    assert text_blocks("") == []


def test_export_filename():
    d = sample_draft()
    assert export_filename(d, "pdf") == "FZulG-Draft_Beispiel-Robotik-GmbH_2026-12-07.pdf"
    d.profile.company_name.value = 'Müller & Söhne / "Test" GmbH'
    assert export_filename(d, ".docx") == "FZulG-Draft_Mueller-Soehne-Test-GmbH_2026-12-07.docx"
    d.profile.company_name.value = None
    assert export_filename(d, "pdf").startswith("FZulG-Draft_Unknown-Company_")


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------


def test_html_english():
    html = render_html(sample_draft(language="en"))
    assert html.startswith("<!doctype html>")
    for text in (
        "BSFZ Application Draft",
        "Beispiel Robotik GmbH",
        "Current year",
        "7 December 2026",
        "not tax advice",
        "Project title and summary",
        "Statement of technical uncertainty",
        "Qualifying R&amp;D activities",
        "Polarisation imaging pipeline",
        "Estimated eligible costs and indicative tax credit",
        "EUR 589,000",  # 480k + 70% of 120k + 25k
        "EUR 206,150",  # 35%
        "Eligibility assessment",
        "Likely eligible",
        "Notes for the consultant",
        "Appendix: Input data",
        "badge-strong",
        "badge-needs_review",
        "<li>polarisation cameras</li>",
        "Assumed 5-year straight-line depreciation",
    ):
        assert text in html, text
    assert "Missing inputs" not in html


def test_html_german_sme_unknown():
    html = render_html(sample_draft(language="de", sme_unknown=True))
    for text in (
        'lang="de"',
        "Entwurf BSFZ-Antrag",
        "Vorjahr (innerhalb der letzten 4 Jahre)",
        "7. Dezember 2026",
        "Förderfähige FuE-Tätigkeiten",
        "Fehlende Angaben",
        "Kosten für Auftragsforschung (EUR)",  # German label of a missing input
        "Anzahl Beschäftigte",
        "Der KMU-Status konnte",
        "Voraussichtliche Forschungszulage als KMU (35 %)",
        "176.750 €",  # 35% of 505,000
        "126.250 €",  # 25%
        "Unklar",
        "Geschätzte Angaben",
        "badge-weak",
        "Fehlt",
    ):
        assert text in html, text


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


def test_html_handles_empty_sections():
    d = sample_draft()
    d.rd_activities.items = []
    d.notes = []
    d.project_summary.content = ""
    html = render_html(d)
    assert "No R&amp;D activities were identified." in html
    assert "No notes." in html


# ---------------------------------------------------------------------------
# DOCX
# ---------------------------------------------------------------------------


def _docx_text(data: bytes):
    doc = Document(io.BytesIO(data))
    paras = [p.text for p in doc.paragraphs]
    headings = [p.text for p in doc.paragraphs if p.style.name.startswith(("Heading", "Title"))]
    return doc, paras, headings


@pytest.mark.parametrize("language", ["en", "de"])
def test_docx_structure(language):
    data = render_docx(sample_draft(language=language, sme_unknown=language == "de"))
    assert data[:2] == b"PK"
    doc, paras, headings = _docx_text(data)
    expected = (
        ["BSFZ Application Draft", "Project title and summary", "Qualifying R&D activities", "Appendix: Input data"]
        if language == "en"
        else ["Entwurf BSFZ-Antrag", "Projekttitel und Zusammenfassung", "Förderfähige FuE-Tätigkeiten"]
    )
    for h in expected:
        assert any(h in x for x in headings), (h, headings)

    activities = [t for t in doc.tables if t.rows[0].cells[0].text in ("Activity", "Tätigkeit")]
    assert len(activities) == 1
    table = activities[0]
    assert len(table.rows) == 4  # header + 3 activities
    assert table.rows[1].cells[0].text == "Polarisation imaging pipeline"

    all_text = "\n".join(paras + [c.text for t in doc.tables for r in t.rows for c in r.cells])
    if language == "en":
        assert "EUR 589,000" in all_text
        assert "Confidence: Strong" in all_text
    else:
        assert "176.750 €" in all_text
        assert "Fehlende Angaben" in all_text
        assert "Konfidenz: Schwach" in all_text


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
def test_pdf_renders():
    data = render_pdf(sample_draft(language="de", sme_unknown=True))
    assert data.startswith(b"%PDF")
    assert len(data) > 10_000
