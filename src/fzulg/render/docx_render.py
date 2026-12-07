"""Draft → DOCX (python-docx), mirroring the HTML structure."""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from docx.table import Table, _Cell
from docx.text.paragraph import Paragraph

from fzulg.models import Draft

from .context import build_context

INK = RGBColor(0x1D, 0x23, 0x30)
INK2 = RGBColor(0x4A, 0x52, 0x63)
INK3 = RGBColor(0x7A, 0x82, 0x93)
ACCENT = RGBColor(0x1F, 0x4F, 0x82)
LEVEL_COLOR = {
    "strong": RGBColor(0x1E, 0x7A, 0x46),
    "eligible": RGBColor(0x1E, 0x7A, 0x46),
    "yes": RGBColor(0x1E, 0x7A, 0x46),
    "needs_review": RGBColor(0x9A, 0x62, 0x00),
    "unsure": RGBColor(0x9A, 0x62, 0x00),
    "warning": RGBColor(0x9A, 0x62, 0x00),
    "estimated": RGBColor(0x9A, 0x62, 0x00),
    "weak": RGBColor(0xB3, 0x26, 0x1E),
    "not_eligible": RGBColor(0xB3, 0x26, 0x1E),
    "no": RGBColor(0xB3, 0x26, 0x1E),
    "missing": RGBColor(0xB3, 0x26, 0x1E),
    "extracted": ACCENT,
    "user": INK2,
}
FILL_SOFT = "F4F6F9"
FILL_ACCENT = "E8EFF8"
FILL_AMBER = "FDF1DC"
FILL_RED = "FBE6E4"


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


def _shade(cell: _Cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    tc_pr.append(shd)


def _repeat_header(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:tblHeader")
    el.set(qn("w:val"), "true")
    tr_pr.append(el)


def _cell_margins(table: Table, top: float = 1.2, side: float = 2.0) -> None:
    """Default cell padding (mm) for the whole table."""
    tbl_pr = table._tbl.tblPr
    mar = OxmlElement("w:tblCellMar")
    for edge, mm in (("top", top), ("bottom", top), ("left", side), ("right", side)):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:w"), str(int(mm * 56.7)))  # twips
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tbl_pr.append(mar)


def _keep_together(table: Table) -> None:
    """Keep a (short) table on one page: every row keeps with the next."""
    for row in table.rows[:-1]:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.keep_with_next = True


def _no_split(row) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))


def _run(par: Paragraph, text: str, *, bold=False, italic=False, size=None, color=None):
    run = par.add_run(text)
    run.bold = bold or None
    run.italic = italic or None
    if size:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    return run


def _space(par: Paragraph, before: float = 0, after: float = 4) -> Paragraph:
    par.paragraph_format.space_before = Pt(before)
    par.paragraph_format.space_after = Pt(after)
    return par


def _cell_text(cell: _Cell, text: str, *, bold=False, color=None, size=None, align=None) -> Paragraph:
    par = cell.paragraphs[0]
    _run(par, text, bold=bold, color=color, size=size)
    if align is not None:
        par.alignment = align
    _space(par, 0, 0)
    return par


def _add_blocks(container, blocks: list[dict[str, Any]], *, size: float | None = None, first_par=None) -> None:
    """Render text blocks into a Document or table cell."""
    first = first_par
    for b in blocks:
        if b["type"] == "ul":
            for item in b["items"]:
                if first is not None:
                    par, first = first, None
                    _run(par, "• ")
                else:
                    par = container.add_paragraph(style="List Bullet")
                _run(par, item, size=size)
                _space(par, 0, 2)
        else:
            par, first = (first, None) if first is not None else (container.add_paragraph(), None)
            for i, line in enumerate(b["lines"]):
                r = _run(par, line, size=size)
                if i < len(b["lines"]) - 1:
                    r.add_break()
            _space(par, 0, 4)


def _table(doc: DocxDocument, headers: list[str], widths_mm: list[float]) -> Table:
    table = doc.add_table(rows=1, cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _cell_margins(table)
    hdr = table.rows[0]
    _repeat_header(hdr)
    for cell, text in zip(hdr.cells, headers):
        _cell_text(cell, text, bold=True, color=INK2, size=9)
        _shade(cell, FILL_SOFT)
    _set_widths(table, widths_mm)
    return table


def _set_widths(table: Table, widths_mm: list[float]) -> None:
    table.autofit = False
    for row in table.rows:
        for cell, w in zip(row.cells, widths_mm):
            cell.width = Mm(w)


def _callout(doc: DocxDocument, title: str | None, intro: str | None, items: list[str], fill: str, color) -> None:
    table = doc.add_table(rows=1, cols=1)
    table.style = "Table Grid"
    _cell_margins(table, top=1.8, side=2.8)
    cell = table.rows[0].cells[0]
    _shade(cell, fill)
    par = cell.paragraphs[0]
    _space(par, 0, 2)
    if title:
        _run(par, title, bold=True, color=color, size=9.5)
        if intro:
            _run(par, "\n")
    if intro:
        _run(par, intro, size=9)
    for item in items:
        p = cell.add_paragraph()
        _space(p, 0, 1)
        _run(p, "• " + item, size=9)
    _set_widths(table, [180])
    _space(doc.add_paragraph(), 0, 0)


def _section_heading(doc: DocxDocument, num: str, title: str, badge: dict[str, str] | None, L) -> None:
    h = doc.add_heading(level=1)
    _run(h, f"{num}  ", color=INK3)
    _run(h, title)
    if badge:
        par = _space(doc.add_paragraph(), 0, 6)
        color = LEVEL_COLOR[badge["level"]]
        _run(par, f"● {L['confidence']}: {badge['label']}", bold=True, size=9, color=color)
        if badge["reason"]:
            _run(par, f" — {badge['reason']}", italic=True, size=8.5, color=INK3)


def _page_number_footer(doc: DocxDocument, left: str, L) -> None:
    footer_style = doc.styles["Footer"]
    footer_style.font.size = Pt(8)
    footer_style.font.color.rgb = INK3
    footer = doc.sections[0].footer
    par = footer.paragraphs[0]
    par.alignment = WD_ALIGN_PARAGRAPH.LEFT
    _run(par, f"{left}    {L['page']} ", size=8, color=INK3)
    for instr in ("PAGE", None, "NUMPAGES"):
        if instr is None:
            _run(par, f" {L['of']} ", size=8, color=INK3)
            continue
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), instr)
        r = OxmlElement("w:r")
        rpr = OxmlElement("w:rPr")
        sz = OxmlElement("w:sz")
        sz.set(qn("w:val"), "16")
        rpr.append(sz)
        t = OxmlElement("w:t")
        t.text = "1"
        r.append(rpr)
        r.append(t)
        fld.append(r)
        par._p.append(fld)


def _setup(doc: DocxDocument, ctx: dict[str, Any]) -> None:
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(15)
    section.top_margin, section.bottom_margin = Mm(16), Mm(18)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    normal.font.color.rgb = INK
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for name, size, color in (("Title", 22, INK), ("Heading 1", 13, ACCENT), ("Heading 2", 10.5, INK)):
        st = doc.styles[name]
        st.font.name = "Calibri"
        st.font.size = Pt(size)
        st.font.color.rgb = color
        st.font.bold = True
        rfonts = st.element.rPr.rFonts
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
            rfonts.set(qn(attr), "Calibri")
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if rfonts.get(qn(attr)) is not None:
                del rfonts.attrib[qn(attr)]
    doc.styles["Heading 1"].paragraph_format.space_before = Pt(14)
    doc.styles["Heading 1"].paragraph_format.space_after = Pt(2)

    props = doc.core_properties
    props.title = f"{ctx['L']['doc_title']} — {ctx['company']}"
    props.author = "FZulG Draft Assistant"
    props.language = ctx["lang"]


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


def render_docx(draft: Draft) -> bytes:
    """Render the draft as a Word document and return the .docx bytes."""
    ctx = build_context(draft)
    L = ctx["L"]
    doc = Document()
    _setup(doc, ctx)
    _page_number_footer(doc, f"{L['doc_title']} · {ctx['company']}", L)

    # Header
    _run(_space(doc.add_paragraph(), 0, 0), L["doc_subtitle"].upper(), bold=True, size=8.5, color=ACCENT)
    doc.add_heading(L["doc_title"], level=0)
    meta = doc.add_table(rows=0, cols=2)
    for label, value in ((L["company"], ctx["company"]), (L["claim_year"], ctx["claim_year"]), (L["generated"], ctx["generated"])):
        cells = meta.add_row().cells
        _cell_text(cells[0], label, color=INK3, size=9.5)
        _cell_text(cells[1], value, bold=True, size=9.5)
    _set_widths(meta, [35, 145])
    _space(doc.add_paragraph(), 0, 0)
    _callout(doc, L["disclaimer_title"], L["disclaimer"], [], FILL_AMBER, LEVEL_COLOR["warning"])
    _run(_space(doc.add_paragraph(), 0, 4), L["review_hint"], italic=True, size=8.5, color=INK3)

    # 1 Summary
    _section_heading(doc, "1", L["sec_summary"], ctx["summary"]["badge"], L)
    par = _space(doc.add_paragraph(), 2, 4)
    _run(par, L["project_title"].upper() + "\n", bold=True, size=8, color=INK3)
    _run(par, ctx["project_title"], bold=True, size=12.5)
    _blocks_or_empty(doc, ctx["summary"]["blocks"], L["no_content"])

    # 2 Technical uncertainty
    _section_heading(doc, "2", L["sec_uncertainty"], ctx["uncertainty"]["badge"], L)
    _blocks_or_empty(doc, ctx["uncertainty"]["blocks"], L["no_content"])

    # 3 Activities
    acts = ctx["activities"]
    _section_heading(doc, "3", L["sec_activities"], acts["badge"], L)
    if acts["items"]:
        table = _table(doc, [L["col_activity"], L["col_description"], L["col_maps_to"]], [42, 90, 48])
        for a in acts["items"]:
            row = table.add_row()
            _no_split(row)
            c = row.cells
            _cell_text(c[0], a["activity"], bold=True, size=9)
            _add_blocks(c[1], a["description_blocks"], size=9, first_par=c[1].paragraphs[0])
            _cell_text(c[2], a["maps_to"], color=INK2, size=9)
        _set_widths(table, [42, 90, 48])
    else:
        _empty(doc, L["no_activities"])

    # 4 Costs
    calc = ctx["calc"]
    _section_heading(doc, "4", L["sec_costs"], calc["badge"], L)
    if calc["missing"]:
        _callout(doc, L["missing_title"], L["missing_intro"], calc["missing"], FILL_RED, LEVEL_COLOR["weak"])
    table = _table(doc, [L["col_item"], L["col_amount"]], [125, 55])
    table.rows[0].cells[1].paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
    for r in calc["rows"]:
        row = table.add_row()
        bold = bool(r.get("total") or r.get("result"))
        color = ACCENT if r.get("result") else INK3 if r.get("muted") else None
        _cell_text(row.cells[0], r["label"], bold=bold, color=color, size=9.5)
        vcolor = LEVEL_COLOR["warning"] if r.get("flag") else color
        _cell_text(row.cells[1], r["value"], bold=bold, color=vcolor, size=9.5, align=WD_ALIGN_PARAGRAPH.RIGHT)
        if r.get("result"):
            for cell in row.cells:
                _shade(cell, FILL_ACCENT)
    _set_widths(table, [125, 55])
    _keep_together(table)
    par = _space(doc.add_paragraph(), 6, 6)
    _run(par, f"{L['formula_label']}: ", bold=True, size=9)
    _run(par, L["formula"], size=9, color=INK2)
    if calc["sme_unknown"]:
        _callout(doc, None, L["sme_unknown_note"], [], FILL_AMBER, LEVEL_COLOR["warning"])
    if calc["estimated"]:
        _callout(doc, L["estimated_title"], L["estimated_intro"], calc["estimated"], FILL_AMBER, LEVEL_COLOR["warning"])
    if calc["warnings"]:
        _callout(doc, L["calc_warnings_title"], None, calc["warnings"], FILL_SOFT, INK2)

    # 5 Eligibility
    el = ctx["eligibility"]
    _section_heading(doc, "5", L["sec_eligibility"], None, L)
    _run(_space(doc.add_paragraph(), 0, 6), L["eligibility_hint"], italic=True, size=8.5, color=INK3)
    kv = doc.add_table(rows=0, cols=2)
    kv.style = "Table Grid"
    _cell_margins(kv)
    for i, (label, text, level) in enumerate(
        (
            (L["verdict"], el["verdict_label"], el["verdict"]),
            (L["registered_in_germany"], el["registered_label"], el["registered"]),
            (L["genuine_rd"], el["genuine_rd_label"], el["genuine_rd"]),
        )
    ):
        cells = kv.add_row().cells
        _cell_text(cells[0], label, color=INK2, size=9.5)
        _cell_text(cells[1], text, bold=True, color=LEVEL_COLOR.get(level), size=11 if i == 0 else 9.5)
    _set_widths(kv, [75, 105])
    _keep_together(kv)
    doc.add_heading(L["reasoning"], level=2)
    _blocks_or_empty(doc, el["reasoning_blocks"], L["no_content"])

    # 6 Notes
    _section_heading(doc, "6", L["sec_notes"], None, L)
    if ctx["notes"]:
        for n in ctx["notes"]:
            par = _space(doc.add_paragraph(style="List Bullet"), 0, 3)
            warn = n["severity"] == "warning"
            _run(par, f"{n['severity_label'].upper()} ", bold=True, size=8, color=LEVEL_COLOR["warning"] if warn else INK3)
            _run(par, f"[{n['origin_label']}] ", size=8, color=INK3)
            _run(par, n["text"], size=9.5)
    else:
        _empty(doc, L["no_notes"])

    # Appendix
    doc.add_page_break()
    _section_heading(doc, "A", L["sec_appendix"], None, L)
    table = _table(doc, [L["col_field"], L["col_value"], L["col_source"]], [50, 95, 35])
    for f in ctx["appendix"]:
        row = table.add_row()
        c = row.cells
        _cell_text(c[0], f["label"], color=INK2, size=9)
        if f["blocks"]:
            _add_blocks(c[1], f["blocks"], size=9, first_par=c[1].paragraphs[0])
        else:
            _cell_text(c[1], f["value"], size=9, color=LEVEL_COLOR["missing"] if f["source"] == "missing" else None)
        if f["note"]:
            p = c[1].add_paragraph()
            _space(p, 2, 0)
            _run(p, f"{L['col_note']}: {f['note']}", italic=True, size=8, color=INK3)
        _cell_text(c[2], f["source_label"], bold=True, size=8, color=LEVEL_COLOR.get(f["source"], INK2))
    _set_widths(table, [50, 95, 35])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _empty(doc: DocxDocument, text: str) -> None:
    _run(doc.add_paragraph(), text, italic=True, color=INK3)


def _blocks_or_empty(doc: DocxDocument, blocks: list[dict[str, Any]], empty_text: str) -> None:
    if blocks:
        _add_blocks(doc, blocks)
    else:
        _empty(doc, empty_text)
