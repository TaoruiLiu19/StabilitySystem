"""Render each recorded CalcStep in solver order."""
import math
import re
from docx.shared import Pt
from app.presentation import professional_text
from .report_style import _font, _h, _p


MATH_MARKS = re.compile(r'(?<=[A-Za-zΑ-ω])(?:_([A-Za-z0-9]+)|\^([+-]?\d+))')


def _calculation_line(doc, label, text, math_text=False, bold=False):
    para = doc.add_paragraph()
    fmt = para.paragraph_format
    fmt.left_indent = Pt(34)
    fmt.first_line_indent = Pt(-34)
    fmt.tab_stops.add_tab_stop(Pt(34))
    fmt.space_after = Pt(2)
    fmt.keep_together = True
    _font(para.add_run(label + '\t'), 10, True, color='38516D')
    if not math_text:
        _font(para.add_run(text), 10.5, bold)
        return para
    start = 0
    for match in MATH_MARKS.finditer(text):
        if match.start() > start:
            _font(para.add_run(text[start:match.start()]), 10.5, latin='Cambria Math')
        token = para.add_run(match[1] if match[1] is not None else match[2])
        _font(token, 10.5, latin='Cambria Math')
        if match[1] is not None:
            token.font.subscript = True
        else:
            token.font.superscript = True
        start = match.end()
    if start < len(text):
        _font(para.add_run(text[start:]), 10.5, latin='Cambria Math')
    return para


def _calculation_steps(doc, steps):
    current = None
    for step in steps:
        block = professional_text(step.block or '其他计算')
        if block != current:
            _h(doc, block, 12)
            current = block
        name = f'{step.title}　式 {step.sid}' if step.sid and step.sid != '—' else step.title
        title = _p(doc, professional_text(name), 10.5, True)
        title.paragraph_format.space_before = Pt(6)
        title.paragraph_format.space_after = Pt(2)
        paragraphs = [title]
        if step.formula:
            paragraphs.append(_calculation_line(doc, '公式', professional_text(step.formula), math_text=True))
        if step.substituted:
            paragraphs.append(_calculation_line(doc, '代入', professional_text(step.substituted), math_text=True))
        if step.value is not None:
            value = f'{step.value} {step.unit}'.rstrip() if math.isfinite(step.value) else '—'
            paragraphs.append(_calculation_line(doc, '结果', value, bold=True))
        if step.note:
            paragraphs.append(_calculation_line(doc, '说明', professional_text(step.note)))
        for paragraph in paragraphs[:-1]:
            paragraph.paragraph_format.keep_with_next = True
