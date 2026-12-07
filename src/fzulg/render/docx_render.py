"""Draft → DOCX (python-docx), following docs/DOCUMENT_DESIGN.md.

Cambria body, Calibri headings/tables, numbered sections with hairline rules, tables without
vertical rules. In the review copy the margin notes become real Word comments anchored on the
section headings, and the internal review appendix starts on a new page; the clean copy has
neither.
"""

from __future__ import annotations

import io
from typing import Any

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor, Twips
from docx.table import Table, _Cell, _Row
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from fzulg.models import Draft, ExportMode

from .context import build_context

SERIF = "Cambria"
SANS = "Calibri"

INK = RGBColor(0x1B, 0x1F, 0x27)
INK2 = RGBColor(0x47, 0x4E, 0x5C)
INK3 = RGBColor(0x73, 0x7A, 0x87)
HEX_RULE = "D3D7DE"
HEX_RULE_STRONG = "8A909B"
HEX_INK = "1B1F27"
LEVEL_COLOR = {
    "strong": RGBColor(0x23, 0x78, 0x4A),
    "needs_review": RGBColor(0xA5, 0x65, 0x0A),
    "weak": RGBColor(0xB3, 0x32, 0x2A),
}
HEX_AMBER = "A5650A"
SOURCE_COLOR = {"estimated": LEVEL_COLOR["needs_review"], "missing": LEVEL_COLOR["weak"]}

PAGE_W, MARGIN_X = 210, 28
TEXT_W = PAGE_W - 2 * MARGIN_X  # 154 mm
LANG_TAG = {"en": "en-GB", "de": "de-DE"}


# ---------------------------------------------------------------------------
# Low-level helpers
# ---------------------------------------------------------------------------


def _el(tag: str, **attrs: str) -> OxmlElement:
    """Create an OOXML element, e.g. ``_el("w:spacing", val="14")``; attributes get the ``w:`` prefix."""
    el = OxmlElement(tag)
    for k, v in attrs.items():
        el.set(qn(f"w:{k}"), v)
    return el


_TBLPR_ORDER = ("tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
                "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook")
_RPR_ORDER = ("rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline",
              "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing",
              "w", "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText",
              "vertAlign", "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath")


def _insert(parent, child, order: tuple[str, ...]) -> None:
    """Insert ``child`` into ``parent`` respecting the OOXML schema sequence ``order`` (Word is strict).

    An existing element with the same tag is replaced.
    """
    name = child.tag.split("}")[1]
    for old in parent.findall(child.tag):
        parent.remove(old)
    later = set(order[order.index(name) + 1:])
    for existing in parent:
        if existing.tag.split("}")[1] in later:
            existing.addprevious(child)
            return
    parent.append(child)


def _set_fonts(rpr_owner, font: str) -> None:
    """Set all four rFonts slots (and drop theme fonts) on a style or run."""
    rpr = rpr_owner.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = _el("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("ascii", "hAnsi", "eastAsia", "cs"):
        rfonts.set(qn(f"w:{attr}"), font)
    for attr in ("asciiTheme", "hAnsiTheme", "eastAsiaTheme", "cstheme"):
        rfonts.attrib.pop(qn(f"w:{attr}"), None)


def _run(
    par: Paragraph,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    size: float | None = None,
    color: RGBColor | None = None,
    font: str | None = None,
    caps: bool = False,
    spacing: float | None = None,
) -> Run:
    """Add a formatted run of text to a paragraph.

    Args:
        par: Paragraph to add to.
        text: Run text.
        bold: Bold.
        italic: Italic.
        size: Font size in pt; None inherits from the style.
        color: Text colour; None inherits.
        font: Font name; None inherits.
        caps: All caps.
        spacing: Letter spacing in pt.

    Returns:
        The new run.
    """
    run = par.add_run(text)
    if bold:
        run.bold = True
    if italic:
        run.italic = True
    if size:
        run.font.size = Pt(size)
    if color is not None:
        run.font.color.rgb = color
    if font:
        _set_fonts(run._r, font)
    if caps:
        run.font.all_caps = True
    if spacing is not None:  # character spacing (letter-spacing) in pt
        _insert(run._r.get_or_add_rPr(), _el("w:spacing", val=str(int(spacing * 20))), _RPR_ORDER)
    return run


def _fmt(par: Paragraph, before: float = 0, after: float = 0, line: float | None = None, keep_next: bool = False) -> Paragraph:
    """Set paragraph spacing (pt before/after, line multiple) and keep-with-next; returns ``par``."""
    pf = par.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    if line is not None:
        pf.line_spacing = line
    if keep_next:
        pf.keep_with_next = True
    return par


def _border(par: Paragraph, edge: str, *, sz: int = 4, color: str = HEX_RULE, space: int = 0) -> None:
    """Add a paragraph border.

    Args:
        par: Paragraph.
        edge: ``"top"``, ``"bottom"``, ``"left"`` or ``"right"``.
        sz: Line width in eighths of a point.
        color: Hex colour without ``#``.
        space: Gap between border and text in points.
    """
    ppr = par._p.get_or_add_pPr()
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = _el("w:pBdr")
        # pBdr must precede shd/tabs/spacing/ind/jc etc.; inserting right after pStyle/keepNext is valid enough
        anchor = None
        for tag in ("w:shd", "w:tabs", "w:suppressAutoHyphens", "w:spacing", "w:ind", "w:jc", "w:rPr"):
            anchor = ppr.find(qn(tag))
            if anchor is not None:
                break
        if anchor is not None:
            anchor.addprevious(pbdr)
        else:
            ppr.append(pbdr)
    pbdr.append(_el(f"w:{edge}", val="single", sz=str(sz), space=str(space), color=color))


def _cell_border(cell: _Cell, edge: str, *, sz: int, color: str) -> None:
    """Add a border to one table cell (``edge`` as in ``_border``)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = _el("w:tcBorders")
        tc_pr.append(borders)
    borders.append(_el(f"w:{edge}", val="single", sz=str(sz), space="0", color=color))


def _table_borders(table: Table) -> None:
    """Hairline horizontal rules only; no vertical rules, no outer box."""
    tbl_pr = table._tbl.tblPr
    borders = _el("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):  # schema order
        if edge in ("bottom", "insideH"):
            borders.append(_el(f"w:{edge}", val="single", sz="4", space="0", color=HEX_RULE))
        else:
            borders.append(_el(f"w:{edge}", val="nil"))
    _insert(tbl_pr, borders, _TBLPR_ORDER)
    mar = _el("w:tblCellMar")
    for edge, mm in (("top", 1.0), ("left", 0.0), ("bottom", 1.0), ("right", 2.8)):
        mar.append(_el(f"w:{edge}", w=str(int(mm * 56.7)), type="dxa"))
    _insert(tbl_pr, mar, _TBLPR_ORDER)
    _insert(tbl_pr, _el("w:tblInd", w="0", type="dxa"), _TBLPR_ORDER)


def _set_widths(table: Table, widths_mm: list[float]) -> None:
    """Fix the table layout and set each column's width in millimetres."""
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    _insert(tbl_pr, _el("w:tblLayout", type="fixed"), _TBLPR_ORDER)
    grid = table._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_mm):
        gc.set(qn("w:w"), str(int(w * 56.7)))
    for row in table.rows:
        for cell, w in zip(row.cells, widths_mm):
            cell.width = Mm(w)


def _row_flags(row: _Row, *, header: bool = False, cant_split: bool = True) -> None:
    """Mark a row as a repeating header row and/or as not splitting across pages."""
    tr_pr = row._tr.get_or_add_trPr()
    if cant_split:
        tr_pr.append(_el("w:cantSplit"))
    if header:
        tr_pr.append(_el("w:tblHeader"))


def _cell_par(cell: _Cell, *, align: WD_ALIGN_PARAGRAPH | None = None, first: bool = True) -> Paragraph:
    """Return the cell's first paragraph (``first=True``) or a new one, formatted for table text."""
    par = cell.paragraphs[0] if first else cell.add_paragraph()
    _fmt(par, 0, 0, 1.15)
    if align is not None:
        par.alignment = align
    return par


def _cell_text(
    cell: _Cell,
    text: str,
    *,
    bold: bool = False,
    color: RGBColor | None = None,
    size: float = 9,
    align: WD_ALIGN_PARAGRAPH | None = None,
    font: str = SANS,
) -> Paragraph:
    """Write a single run of text into a cell's first paragraph and return that paragraph."""
    par = _cell_par(cell, align=align)
    _run(par, text, bold=bold, color=color, size=size, font=font)
    return par


def _cell_blocks(cell: _Cell, blocks: list[dict[str, Any]], *, size: float = 9, color: RGBColor | None = None) -> None:
    """Write ``text_blocks`` output into a cell (bullets as ``•`` lines, since cells have no list style)."""
    first = True
    for b in blocks:
        lines = [f"• {it}" for it in b["items"]] if b["type"] == "ul" else ["\n".join(b["lines"])]
        for text in lines:
            par = _cell_par(cell, first=first)
            if not first:
                par.paragraph_format.space_before = Pt(2.5)
            first = False
            parts = text.split("\n")
            for i, line in enumerate(parts):
                r = _run(par, line, size=size, color=color, font=SANS)
                if i < len(parts) - 1:
                    r.add_break()


def _header_row(table: Table, headers: list[str], *, right: frozenset[int] | set[int] = frozenset()) -> None:
    """Fill the first row with bold headers; columns whose index is in ``right`` are right-aligned."""
    row = table.rows[0]
    _row_flags(row, header=True)
    for i, (cell, text) in enumerate(zip(row.cells, headers)):
        par = _cell_text(cell, text, bold=True, color=INK2, size=8,
                         align=WD_ALIGN_PARAGRAPH.RIGHT if i in right else None)
        par.paragraph_format.keep_with_next = True
        _cell_border(cell, "bottom", sz=6, color=HEX_RULE_STRONG)


def _new_table(doc: DocxDocument, headers: list[str] | None, widths: list[float], *, right: frozenset[int] | set[int] = frozenset()) -> Table:
    """Add a table in the document style.

    Args:
        doc: Document.
        headers: Header texts, or None for a table without a header row.
        widths: Column widths in mm; also sets the column count.
        right: Indexes of right-aligned header columns.
    """
    table = doc.add_table(rows=1 if headers else 0, cols=len(widths))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    _table_borders(table)
    if headers:
        _header_row(table, headers, right=right)
    return table


def _keep_together(table: Table) -> None:
    """Keep all rows of a table on one page."""
    for row in table.rows[:-1]:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.keep_with_next = True


# ---------------------------------------------------------------------------
# Document setup
# ---------------------------------------------------------------------------


def _style(doc: DocxDocument, name: str, *, font: str, size: float, color: RGBColor = INK, bold: bool | None = None,
           before: float = 0, after: float = 0, line: float | None = None, keep_next: bool = False) -> None:
    """Restyle a built-in Word style (font, size in pt, colour, spacing) and drop its theme borders."""
    st = doc.styles[name]
    st.font.size = Pt(size)
    st.font.color.rgb = color
    st.font.bold = bold
    st.font.italic = False
    _set_fonts(st.element, font)
    pf = st.paragraph_format
    pf.space_before, pf.space_after = Pt(before), Pt(after)
    if line is not None:
        pf.line_spacing = line
    pf.keep_with_next = keep_next or None
    # The default template's Title has a bottom border; headings have theme colours. Drop both.
    ppr = st.element.pPr
    if ppr is not None:
        for b in ppr.findall(qn("w:pBdr")):
            ppr.remove(b)


def _setup(doc: DocxDocument, ctx: dict[str, Any]) -> None:
    """Set A4 page size, margins, styles, document language and file properties."""
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(PAGE_W), Mm(297)
    section.left_margin = section.right_margin = Mm(MARGIN_X)
    section.top_margin, section.bottom_margin = Mm(22), Mm(22)
    section.footer_distance = Mm(10)

    _style(doc, "Normal", font=SERIF, size=10.5, before=0, after=6, line=1.2)
    _insert(doc.styles["Normal"].element.get_or_add_rPr(), _el("w:lang", val=LANG_TAG[ctx["lang"]]), _RPR_ORDER)
    _style(doc, "Title", font=SANS, size=19, bold=True, after=5, line=1.05)
    _style(doc, "Heading 1", font=SANS, size=12.5, bold=True, before=20, after=6, line=1.1, keep_next=True)
    _style(doc, "Heading 2", font=SANS, size=10.5, bold=True, before=16, after=5, line=1.1, keep_next=True)
    _style(doc, "List Bullet", font=SERIF, size=10.5, after=3, line=1.2)
    _style(doc, "Footer", font=SANS, size=7, color=INK3)
    for name in ("Title", "Heading 1", "Heading 2"):  # no theme spacing/kerning quirks
        st = doc.styles[name]
        rpr = st.element.get_or_add_rPr()
        for tag in ("w:spacing", "w:kern"):
            for el in rpr.findall(qn(tag)):
                rpr.remove(el)

    props = doc.core_properties
    props.title = ctx["title"]
    props.subject = ctx["doc_label"]
    props.author = "FZulG Draft Assistant"
    props.language = LANG_TAG[ctx["lang"]]


def _footer(doc: DocxDocument, ctx: dict[str, Any]) -> None:
    """Add the footer: disclaimer on the left, "Page X of Y" on the right."""
    L = ctx["L"]
    par = doc.sections[0].footer.paragraphs[0]
    _fmt(par, 0, 0)
    _border(par, "top", sz=4, color=HEX_RULE, space=4)
    tabs = par.paragraph_format.tab_stops
    for pos in (4680, 9360):  # the default Footer style's centre/right tabs (twips) would catch our tab
        tabs.add_tab_stop(Twips(pos), WD_TAB_ALIGNMENT.CLEAR)
    tabs.add_tab_stop(Mm(TEXT_W), WD_TAB_ALIGNMENT.RIGHT)
    _run(par, ctx["footer"], size=7, color=INK3)
    _run(par, f"\t{L['page']} ", size=7, color=INK3)
    _field(par, "PAGE")
    _run(par, f" {L['of']} ", size=7, color=INK3)
    _field(par, "NUMPAGES")


def _field(par: Paragraph, instr: str) -> None:
    """Append a Word field such as ``PAGE`` or ``NUMPAGES`` (Word updates the value when opened)."""
    fld = _el("w:fldSimple", instr=instr)
    r = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rpr.append(_el("w:color", val="737A87"))
    rpr.append(_el("w:sz", val="14"))
    r.append(rpr)
    t = OxmlElement("w:t")
    t.text = "1"
    r.append(t)
    fld.append(r)
    par._p.append(fld)


# ---------------------------------------------------------------------------
# Content
# ---------------------------------------------------------------------------


def _eyebrow(doc: DocxDocument, text: str, *, after: float = 4) -> Paragraph:
    """Add a small all-caps label line, e.g. "BSFZ APPLICATION DRAFT · REVIEW COPY"."""
    par = _fmt(doc.add_paragraph(), 0, after, 1.0)
    _run(par, text, bold=True, size=7.5, color=INK3, font=SANS, caps=True, spacing=0.7)
    return par


def _heading(doc: DocxDocument, s: dict[str, Any], first: bool) -> Paragraph:
    """Add a numbered section heading; every heading but the first gets a rule above it."""
    h = doc.add_heading(level=1)
    h.paragraph_format.tab_stops.add_tab_stop(Mm(7))
    if first:
        h.paragraph_format.space_before = Pt(0)
    else:
        _border(h, "top", sz=4, color=HEX_RULE, space=10)
    _run(h, s["num"], color=INK3)
    _run(h, "\t" + s["title"])
    return h


def _comment(doc: DocxDocument, heading: Paragraph, note: dict[str, Any], L: dict[str, str]) -> None:
    """Attach a margin note to a section heading as a Word comment."""
    text = note["label"] + (f" — {note['reason']}" if note["reason"] else "")
    comment = doc.add_comment(heading.runs, text=text, author=L["comment_author"], initials="AI")
    for remark in note["remarks"]:
        comment.add_paragraph(remark)


def _body_blocks(doc: DocxDocument, blocks: list[dict[str, Any]], *, size: float | None = None) -> None:
    """Write ``text_blocks`` output as body paragraphs and bulleted lists."""
    for b in blocks:
        if b["type"] == "ul":
            for item in b["items"]:
                par = doc.add_paragraph(style="List Bullet")
                _run(par, item, size=size)
        else:
            par = doc.add_paragraph()
            for i, line in enumerate(b["lines"]):
                r = _run(par, line, size=size)
                if i < len(b["lines"]) - 1:
                    r.add_break()
    # last paragraph of a section: no trailing space (the next heading brings its own)


def _empty(doc: DocxDocument, text: str) -> None:
    """Add a grey italic placeholder for an empty section."""
    _run(doc.add_paragraph(), text, italic=True, color=INK3)


def _activities(doc: DocxDocument, s: dict[str, Any]) -> None:
    """Add the work-packages table (activity, description, what it addresses)."""
    if not s["items"]:
        _empty(doc, s["empty"])
        return
    widths = [38, TEXT_W - 38 - 40, 40]
    table = _new_table(doc, s["cols"], widths)
    for a in s["items"]:
        row = table.add_row()
        _row_flags(row)
        c = row.cells
        _cell_text(c[0], a["activity"], bold=True, size=9)
        _cell_blocks(c[1], a["description_blocks"], size=9)
        _cell_text(c[2], a["maps_to"], color=INK2, size=9)
    _set_widths(table, widths)
    _spacer(doc)


def _costs(doc: DocxDocument, calc: dict[str, Any]) -> None:
    """Add the cost table and its footnotes, kept together on one page."""
    widths = [TEXT_W - 34, 34]
    table = _new_table(doc, [calc["col_item"], calc["col_amount"]], widths, right={1})
    for r in calc["rows"]:
        row = table.add_row()
        _row_flags(row)
        kind = r["kind"]
        bold = kind in ("total", "result", "result2")
        for i, cell in enumerate(row.cells):
            _cell_text(cell, r["label"] if i == 0 else r["value"], bold=bold, size=9,
                       align=WD_ALIGN_PARAGRAPH.RIGHT if i == 1 else None)
            if kind in ("total", "result"):
                _cell_border(cell, "top", sz=6, color=HEX_INK)
            elif kind == "subtotal":
                _cell_border(cell, "top", sz=4, color=HEX_RULE_STRONG)
    for cell in table.rows[-1].cells:
        _cell_border(cell, "bottom", sz=6, color=HEX_INK)
    _set_widths(table, widths)
    # table + footnotes form one block: every row keeps with the next, the last row with the footnotes
    for row in table.rows:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.keep_with_next = True
    notes = calc["footnotes"]
    for i, f in enumerate(notes):
        par = _fmt(doc.add_paragraph(), 5 if i == 0 else 0, 2, 1.1, keep_next=i < len(notes) - 1)
        _run(par, f, size=7.5, color=INK3, font=SANS)


def _spacer(doc: DocxDocument) -> None:
    """Tiny paragraph after a table so a following heading/table doesn't collide with it."""
    par = _fmt(doc.add_paragraph(), 0, 0)
    par.paragraph_format.line_spacing = Pt(4)


def _appendix(doc: DocxDocument, ctx: dict[str, Any]) -> None:
    """Add the review appendix on a new page: eligibility (claims only), notes and intake data."""
    L, a = ctx["L"], ctx["appendix"]
    brk = doc.add_paragraph()
    _fmt(brk, 0, 0).add_run().add_break(WD_BREAK.PAGE)
    title = _eyebrow(doc, a["title"], after=12)
    title.paragraph_format.space_before = Pt(0)
    _border(title, "bottom", sz=6, color=HEX_RULE_STRONG, space=5)
    first = True

    def sub(text: str) -> None:
        nonlocal first
        h = doc.add_heading(text, level=2)
        if first:
            h.paragraph_format.space_before = Pt(0)
            first = False

    if a["eligibility"]:
        sub(a["subs"]["eligibility"])
        el = a["eligibility"]
        widths = [64, TEXT_W - 64]
        table = _new_table(doc, None, widths)
        for r in el["rows"]:
            row = table.add_row()
            _row_flags(row)
            _cell_text(row.cells[0], r["label"], color=INK2, size=9)
            par = _cell_par(row.cells[1])
            prefix = "● " if r.get("strong") else ""
            _run(par, prefix + r["value"], bold=True, size=9, font=SANS, color=LEVEL_COLOR.get(r["level"]))
        _set_widths(table, widths)
        _keep_together(table)
        _spacer(doc)
        _body_blocks(doc, el["reasoning_blocks"], size=10)

    sub(a["subs"]["notes"])
    if a["notes"]:
        for n in a["notes"]:
            par = _fmt(doc.add_paragraph(), 0, 4, 1.15)
            pf = par.paragraph_format
            pf.left_indent, pf.first_line_indent = Mm(20), Mm(-20)
            pf.tab_stops.add_tab_stop(Mm(20))
            color = LEVEL_COLOR["needs_review"] if n["severity"] == "warning" else INK3
            _run(par, n["severity_label"], bold=True, size=7, color=color, font=SANS, caps=True, spacing=0.4)
            _run(par, "\t" + n["text"], size=10)
            _run(par, f"  · {n['origin_label']}", size=7.5, color=INK3, font=SANS)
    else:
        _empty(doc, L["no_notes"])

    sub(a["subs"]["inputs"])
    widths = [44, TEXT_W - 44 - 24, 24]
    table = _new_table(doc, [L["col_field"], L["col_value"], L["col_source"]], widths)
    for f in a["inputs"]:
        row = table.add_row()
        _row_flags(row, cant_split=not f["blocks"])
        c = row.cells
        _cell_text(c[0], f["label"], color=INK2, size=9)
        if f["blocks"]:
            _cell_blocks(c[1], f["blocks"], size=9)
        else:
            _cell_text(c[1], f["value"], size=9, color=SOURCE_COLOR.get("missing") if f["source"] == "missing" else None)
        if f["excerpt"]:
            par = _cell_par(c[1], first=False)
            par.paragraph_format.space_before = Pt(2)
            _run(par, f"{L['source_quote']}: “{f['excerpt']}”", size=7.5, color=INK2, font=SANS)
        if f["note"]:
            par = _cell_par(c[1], first=False)
            par.paragraph_format.space_before = Pt(2)
            _run(par, f"{f['note_label']}: {f['note']}", italic=True, size=7.5, color=INK3, font=SANS)
        _cell_text(c[2], f["source_label"], bold=True, size=7.5, color=SOURCE_COLOR.get(f["source"], INK3))
    _set_widths(table, widths)


# ---------------------------------------------------------------------------
# Document
# ---------------------------------------------------------------------------


def render_docx(draft: Draft, mode: ExportMode = "review") -> bytes:
    """Render the draft as a Word document.

    Args:
        draft: Draft to render.
        mode: ``"review"`` adds section confidence notes as Word comments and the review appendix;
            ``"clean"`` gives the application text only.

    Returns:
        The .docx bytes.
    """
    ctx = build_context(draft, mode)
    L = ctx["L"]
    doc = Document()
    _setup(doc, ctx)
    _footer(doc, ctx)

    # Header block
    _eyebrow(doc, ctx["eyebrow"])
    doc.add_heading(ctx["title"], level=0)
    meta = _fmt(doc.add_paragraph(), 0, 0, 1.1)
    for i, m in enumerate(ctx["meta"]):
        if i:
            _run(meta, "  ·  ", size=8.5, color=INK3, font=SANS)
        _run(meta, m, size=8.5, color=INK3, font=SANS)
    if ctx["rd_unsure"]:
        par = _fmt(doc.add_paragraph(), 12, 0, 1.15)
        par.paragraph_format.left_indent = Mm(3)
        _border(par, "left", sz=16, color=HEX_AMBER, space=6)
        _run(par, L["rd_unsure_title"], bold=True, size=9, color=LEVEL_COLOR["needs_review"], font=SANS)
        _run(par, f" — {L['rd_unsure_text']}", size=9, color=INK2, font=SANS)
    _fmt(doc.add_paragraph(), 0, 0, 1.0).paragraph_format.line_spacing = Pt(14)  # header → first section

    for i, s in enumerate(ctx["sections"]):
        h = _heading(doc, s, first=i == 0)
        if s["note"]:
            _comment(doc, h, s["note"], L)
        if s["type"] == "text":
            if s["blocks"]:
                _body_blocks(doc, s["blocks"])
            else:
                _empty(doc, s["empty"])
        elif s["type"] == "bullets":
            if s["items"]:
                for item in s["items"]:
                    _run(doc.add_paragraph(style="List Bullet"), item)
            else:
                _empty(doc, s["empty"])
        elif s["type"] == "activities":
            _activities(doc, s)
        elif s["type"] == "costs":
            _costs(doc, s["calc"])

    if ctx["appendix"]:
        _appendix(doc, ctx)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
