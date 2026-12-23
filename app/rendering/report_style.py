"""Document setup, text, tables and figure placement."""
import math
from io import BytesIO
from unicodedata import east_asian_width

from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor


BODY_FONT = 'Aptos'
CHINESE_FONT = 'Microsoft YaHei'
CONTENT_WIDTH = Mm(174)


def _font(target, size, bold=False, latin=BODY_FONT, color='000000'):
    target.font.name = latin
    target.font.size = Pt(size)
    target.font.bold = bold
    target.font.color.rgb = RGBColor.from_string(color)
    target._element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), CHINESE_FONT)


def _element(parent, name, **attrs):
    element = OxmlElement(name)
    for attribute, value in attrs.items():
        element.set(qn(f'w:{attribute}'), str(value))
    parent.append(element)
    return element


def _setup_document(doc, project):
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(210), Mm(297)
    section.left_margin = section.right_margin = Mm(18)
    section.top_margin, section.bottom_margin = Mm(17), Mm(17)
    section.footer_distance = Mm(8)
    for name, size, bold in (
        ('Normal', 10.5, False), ('Title', 20, True),
        ('Heading 1', 15, True), ('Heading 2', 12, True), ('Caption', 10, False),
    ):
        style = doc.styles[name]
        _font(style, size, bold)
        pf = style.paragraph_format
        pf.space_before = Pt(9 if name.startswith('Heading') else 0)
        pf.space_after = Pt(5)
        pf.line_spacing = 1.18
        bf = style.element.find(f'.//{qn("w:pBdr")}')
        if bf is not None:
            bf.getparent().remove(bf)
    title_format = doc.styles['Title'].paragraph_format
    title_format.keep_with_next = True
    doc.styles['Caption'].paragraph_format.keep_with_next = False

    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(footer.add_run(f'{project[:42]}　·　第 '), 9, color='526477')
    field = _element(footer._p, 'w:fldSimple', instr='PAGE')
    _element(_element(field, 'w:r'), 'w:t').text = '1'
    _font(footer.add_run(' 页'), 9, color='526477')


def _h(doc, text, size=14):
    p = doc.add_heading(text, level=1 if size >= 14 else 2)
    p.paragraph_format.keep_with_next = True
    return p


def _p(doc, text, size=10.5, bold=False, indent=0):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.left_indent = Pt(indent)
    _font(p.add_run(text), size, bold)
    return p


def _width_weight(items):
    length = max((sum(2 if east_asian_width(ch) in ('W', 'F') else 1 for ch in str(value))
                  for value in items), default=6)
    return min(3.0, max(0.8, length / 12))


def _table(doc, rows, header=None, widths=None):
    cells_data = [header, *rows] if header else rows
    count = len(cells_data[0])
    weights = widths or [_width_weight(column) for column in zip(*cells_data)]
    widths = [int(CONTENT_WIDTH * weight / sum(weights)) for weight in weights]
    table = doc.add_table(rows=0, cols=count)
    table.autofit = False
    for column, width in zip(table.columns, widths):
        column.width = width
    props = table._tbl.tblPr
    borders = _element(props, 'w:tblBorders')
    for line in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        _element(borders, f'w:{line}', val='single', sz=5, color='D9D9D9')
    cell_margins = _element(props, 'w:tblCellMar')
    for side, width in (('top', 70), ('bottom', 70), ('left', 100), ('right', 100)):
        _element(cell_margins, f'w:{side}', w=width, type='dxa')
    for index, values in enumerate(cells_data):
        row = table.add_row()
        header_row = header is not None and index == 0
        row_props = row._tr.get_or_add_trPr()
        _element(row_props, 'w:cantSplit')
        if header_row:
            _element(row_props, 'w:tblHeader', val='true')
        for cell, text, width in zip(row.cells, values, widths):
            cell.width = width
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            if header_row:
                _element(cell._tc.get_or_add_tcPr(), 'w:shd', val='clear', fill='E8EFF7')
            para = cell.paragraphs[0]
            para.paragraph_format.space_after = Pt(0)
            para.paragraph_format.line_spacing = 1.12
            para.paragraph_format.keep_with_next = header_row
            _font(para.add_run(str(text)), 10, header_row)
    return table


def _figure(doc, source, description, max_height=Mm(153), *, media_name=None):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.keep_with_next = True
    picture = paragraph.add_run().add_picture(source, width=Inches(6.15))
    if media_name is not None:
        # A BytesIO source normally becomes image.png in the drawing properties.
        picture._inline.graphic.graphicData.pic.nvPicPr.cNvPr.name = media_name
    if picture.height > max_height:
        picture.width = int(picture.width * max_height / picture.height)
        picture.height = max_height
    picture._inline.docPr.set('descr', description)
    caption = doc.add_paragraph(f'图 {len(doc.inline_shapes)}　{description}', style='Caption')
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _catalog_figures(doc, drawings, entries, **layout):
    for drawing in entries:
        if (image := drawings.get(drawing.kind)) is not None:
            _figure(doc, BytesIO(image), drawing.word_caption, media_name=drawing.word_media_name, **layout)


def _report_number(value, digits, unit, signed=False):
    if value is None or not math.isfinite(value):
        return '—'
    return f"{value:{'+' if signed else ''}.{digits}f}{unit}"
