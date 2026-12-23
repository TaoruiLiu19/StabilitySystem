"""Canonical drawing kinds and presentation names, independent of the solver.

The desktop and Word names are presentation. Archive stems remain separately
defined so display changes cannot silently rename an established ZIP member.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Drawing:
    kind: str
    label: str
    caption: str
    desktop_stem: str
    word_caption: str
    archive_stem: str
    cad: bool
    scope: str
    word_media_name: str | None = None


BASE_DRAWINGS = (
    Drawing('support', '编点图', '预览由本次 DXF 图纸渲染；车体外框为示意，不代表实际外形尺寸。',
            '编点图', '编点图', '编点图', True, 'base', 'support.png'),
    Drawing('geometry', '几何校核图', '从水平重心投影校核支承边线；逐悬架结果另标出给定坡面投影及余量。',
            '几何校核图', '几何校核图', '几何校核图', False, 'base'),
    Drawing('forces', '受力与载荷图', '各回路的水平初始单悬架法向荷载，红色虚线为本次校核限值。',
            '受力图', '受力与载荷图 · 水平回路静载', '稳定性受力图', False, 'base', 'forces.png'),
)
ROAD_DRAWING = Drawing(
    'route_forces', '道路工况图', '对照各道路工况的单悬架荷载及合力落点；支承范围外不画反力。',
    '道路工况图', '道路工况图 · 给定坡面', '给定坡面-力学工况图', False, 'road', 'current-road.png',
)
FAULT_DRAWINGS = (
    Drawing('failure', '失压筛查图', '蓝线标出移除失压回路后用于筛查的支承范围，红十字标出坡面重心投影。',
            '失压筛查图', '单回路失压后三点支承筛查', '失压筛查图', True, 'fault', 'failure.png'),
    Drawing('collapse', '塌点接触图', '紫虚线标出转轴，方框标出首触限位。限位编号依次为轴线和纵列。',
            '塌点接触图', '机械限位首触', '塌点接触图', True, 'fault', 'collapse.png'),
    Drawing('settled', '失压后静载图', '方框标出承压限位。图中列出各处法向静载和限位压缩量。',
            '失压后静载图', '完全失压后支承静载', '失压后静载图', True, 'fault', 'settled.png'),
)
BEAM_DRAWINGS = (
    Drawing('loading', '装载布置图', '', '装载布置图', '装载布置', '装载布置图', True, 'beam'),
    Drawing('beam_forces', '纵梁受力简图', '', '纵梁受力简图', '纵梁受力简图', '纵梁受力简图', True, 'beam'),
    Drawing('moment', '弯矩图', '', '弯矩图', '弯矩', '弯矩图', True, 'beam'),
    Drawing('shear', '切向力图', '', '切向力图', '切向力', '切向力图', True, 'beam'),
    Drawing('deflection', '变形图', '', '变形图', '变形', '变形图', True, 'beam'),
)
DRAWINGS = (*BASE_DRAWINGS, ROAD_DRAWING, *FAULT_DRAWINGS, *BEAM_DRAWINGS)
DRAWINGS_BY_KIND = {item.kind: item for item in DRAWINGS}
# Older ZIPs stored the contact drawing before failure screening. The viewer's
# button order and the on-disk review member order are intentionally distinct.
ARCHIVE_OPTIONAL_DRAWINGS = (
    *(DRAWINGS_BY_KIND[kind] for kind in ('collapse', 'failure', 'settled')),
    *BEAM_DRAWINGS,
)


def drawing_catalog_payload():
    """Client-facing metadata; never add this to the raw calculation/ZIP JSON."""
    return [
        {'kind': item.kind, 'label': item.label, 'caption': item.caption,
         'desktop_stem': item.desktop_stem, 'cad': item.cad, 'scope': item.scope}
        for item in DRAWINGS
    ]


def archive_member(drawing, extension='png', *, section=None):
    if drawing is ROAD_DRAWING and section is not None:
        return f'图纸/路段{section:02d}-力学工况图.{extension}'
    return f'图纸/{drawing.archive_stem}.{extension}'


def route_section_caption(index, name):
    return f'第 {index} 路段 · {name} · 力学工况图'


def governing_route_sections(route):
    """Word and ZIP include only the control sections, in model order."""
    if not route:
        return ()
    names = {row['section'] for key in ('geometry', 'load', 'adhesion')
             if (row := route['summary'][key]) is not None}
    return tuple((index, row['name']) for index, row in enumerate(route['sections'], 1)
                 if row['name'] in names)


def available_faults(hydraulic):
    collapse = hydraulic.get('collapse', ())
    return {
        'failure': bool(hydraulic.get('failure_cases')),
        'collapse': bool(collapse),
        'settled': any('support_m' in case.get('settled', {}) for case in collapse),
    }


def report_drawings(results):
    """Report render order. Per-section route figures keep their own indices."""
    yield from BASE_DRAWINGS
    hydraulic = results.get('hydraulic', {})
    faults = available_faults(hydraulic)
    yield from (item for item in FAULT_DRAWINGS if faults[item.kind])
    if results.get('structural'):
        yield from BEAM_DRAWINGS
    if hydraulic.get('road_loads'):
        yield ROAD_DRAWING
