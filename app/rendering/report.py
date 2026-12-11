"""Build the Word calculation report shared by desktop and CLI exports."""
import datetime
import math
import os
import re
from unicodedata import east_asian_width

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor

from app.core.route_loads import SUPPORT_OK
from app.service import CASE_DOCUMENT_FIELDS
from .settled_trace import settled_cases, settled_supports


BODY_FONT = 'Aptos'
CHINESE_FONT = 'Microsoft YaHei'
CONTENT_WIDTH = Mm(174)
MATH_MARKS = re.compile(r'(?<=[A-Za-zΑ-ω])(?:_([A-Za-z0-9]+)|\^([+-]?\d+))')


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


def _figure(doc, source, description, max_height=Mm(153)):
    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_before = Pt(6)
    paragraph.paragraph_format.keep_with_next = True
    picture = paragraph.add_run().add_picture(source, width=Inches(6.15))
    if picture.height > max_height:
        picture.width = int(picture.width * max_height / picture.height)
        picture.height = max_height
    picture._inline.docPr.set('descr', description)
    caption = doc.add_paragraph(f'图 {len(doc.inline_shapes)}　{description}', style='Caption')
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER


def _report_number(value, digits, unit, signed=False):
    if value is None or not math.isfinite(value):
        return '—'
    return f"{value:{'+' if signed else ''}.{digits}f}{unit}"


def _road_overview(hydraulic):
    route = hydraulic['route_sections']
    if route:
        summary = route['summary']
        geometry = summary['geometry']
        pending = f"{summary['alert_count']} 段需复核，{summary['unchecked_count']} 段附着待核"
        governing = f"{len(route['sections'])} 个路段，最小边线余量 {geometry['margin_m']*1000:+.1f} mm\n{geometry['section']} · {geometry['case']}"
        return ['多路段力学筛查', governing, pending if summary['alert_count'] or summary['unchecked_count'] else '所列工况通过静力筛查']
    road = hydraulic['road_loads']
    if not road:
        return None
    cases = road['cases']
    flagged = sum(case['support_state']!=SUPPORT_OK or case['adhesion_state']=='整体附着不足' for case in cases)
    notes = []
    if flagged:
        notes.append(f'{flagged} 个工况需复核')
    if road['adhesion'] is None:
        notes.append('附着待核')
    return ['给定坡面力学筛查', f"{len(cases)} 个工况，制动 {road['brake_mps2']:+.2f} m/s²，侧风 {road['wind_kN']:.2f} kN",
            '，'.join(notes) or '所列工况通过静力筛查']


def _rating_text(hydraulic):
    limits = hydraulic.get('circuit_limits_kN')
    if limits:
        return '，'.join(f'{group} 回路 {value:g} kN' for group,value in limits.items())
    return f"{hydraulic['limit_kN']:.2f} kN"


def _overview(doc, params, results):
    _h(doc, '校核摘要', 12)
    rows = []
    hydraulic = results.get('hydraulic')
    if hydraulic:
        rows.extend([
            ['水平静载', f"额定单悬架 {_rating_text(hydraulic)}", hydraulic['states']['level']],
            ['给定坡面静载', f"纵坡 {params['tan_gamma_pct']:+.2f}%，横坡 {params['tan_alpha_pct']:+.2f}%", hydraulic['states']['route']],
        ])
        if row := _road_overview(hydraulic):
            rows.append(row)
        overloads = [case['group'] for case in hydraulic['collapse']
                     if (case['state'] == '载荷转移完成，未触限位'
                         and case.get('remaining_state') == '剩余回路超载')
                     or case.get('settled', {}).get('overloaded_circuits')
                     or case.get('settled', {}).get('overloaded_stops')]
        if overloads:
            rows.append(['失压后静载', '、'.join(overloads)+' 回路失压', '存在超载'])
    else:
        status = {True: '满足', False: '不满足', None: '待核'}
        cross = _report_number(results.get('alpha_deg'),2,'°',signed=True)
        allowable = _report_number(results.get('ak_deg'),2,'°')
        rows.extend([
            ['给定横坡', f"给定 {params['tan_alpha_pct']:+.2f}%（{cross}），允许 {allowable}", status[results.get('lateral_ok')]],
            ['教材稳定性等级', f"评价边界采用{params['switches']['eval_boundary']}", results['level']],
            ['侧风校核', f"计算侧风 {results['Fw_kN']:.2f} kN，允许 {_report_number(results.get('Fw_allow_kN'),2,' kN')}", status[results.get('wind_ok')]],
            ['塌点校核', f"重心高出稳定面 {results['H_mm']:.0f} mm，临界 {_report_number(results.get('Hp_mm'),0,' mm')}", status[results.get('collapse_ok')]],
        ])
    structural = results.get('structural')
    if structural:
        states = tuple(structural['checks'].values())
        rows.append(['车架限值', f'{states.count(True)} 项满足，{states.count(None)} 项未校核',
                     f'{states.count(False)} 项不满足' if False in states else '待核' if None in states else '满足'])
    table = _table(doc, rows, header=['校核项','本次工况或控制值','判定'], widths=[1.15,3.45,1.65])
    for row in table.rows[1:]:
        cell = row.cells[-1]
        if any(flag in cell.text for flag in ('不满足','超载','支承范围外','需复核','待核')):
            _font(cell.paragraphs[0].runs[0], 10, True, color='8C392B')


def _project_sources(doc, case):
    sources = [(key,label) for key,label in CASE_DOCUMENT_FIELDS if key!='case_revision']
    recorded = any(key in case for key,_ in sources)
    if case.get('training') and not recorded:
        return
    _h(doc, '工程资料出处', 12)
    if recorded:
        rows = [[label,case.get(key,'未登记')] for key,label in sources]
        _table(doc, rows, header=['资料','名称、编号或版次'], widths=[1,3])
    else:
        _p(doc, '货物、车辆与限值、道路勘测资料均未登记。')


def build_report(params, out, img1, img2, structural_charts=(), contact_path=None, failure_path=None,
                 settled_path=None, *, route_figures=()):
    """构造稳定性计算报告并返回 Document 对象。"""
    R = out["results"]
    case = params.get("case", {})
    doc = Document()

    project = str(case.get('case_name') or '未命名项目')
    _setup_document(doc, project)
    name = '液压编点与支承静力计算报告' if 'hydraulic' in R else '公路大件运输稳定性计算报告'
    doc.core_properties.title = name
    doc.core_properties.author = str(case.get('case_author') or '')
    title = doc.add_paragraph(name, style='Title')
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    route = str(case.get('case_section') or '—')
    author = str(case.get('case_author') or '—')
    date = str(case.get('case_date') or '—')
    _p(doc, f'项目 {project}　路段 {route}', 11).alignment = WD_ALIGN_PARAGRAPH.CENTER
    _p(doc, f'编制人 {author}　编制日期 {date}', 10).alignment = WD_ALIGN_PARAGRAPH.CENTER
    if case.get('case_revision'):
        _p(doc, f"方案 {case['case_revision']}", 10).alignment = WD_ALIGN_PARAGRAPH.CENTER
    if case.get('training'):
        _p(doc, '练习资料 · 用于熟悉计算与出图流程', 11, True).alignment = WD_ALIGN_PARAGRAPH.CENTER
    _p(doc, f"生成时间 {datetime.datetime.now():%Y-%m-%d %H:%M:%S}", 9).alignment = WD_ALIGN_PARAGRAPH.CENTER
    _overview(doc, params, R)
    _project_sources(doc, case)

    if 'hydraulic' in R:
        _hydraulic_report(doc, params, out, img1, img2, contact_path, failure_path, settled_path, route_figures)
        _structural_section(doc, R.get('structural'), structural_charts, '五、挂车纵梁分析')
        return doc

    # 一、计算依据与口径声明
    _h(doc, '一、计算依据与适用范围')
    _p(doc, '标准三点编点采用《公路大件运输技术》第三章。几何稳定性参见式（3-1）至（3-9），力学校核参见式（3-10）至（3-37），稳定性分级采用表 3-1 和表 3-5。', 11)
    _p(doc, '侧风按教材式（3-15）和表 3-2 至 3-4 估算，其中风载系数沿用教材引用的历史版本。实际方案的横坡、车货参数和风荷载取值需逐项复核。', 11)
    _p(doc, '本报告用于车辆和挂车校核。路线空间、桥涵结构和许可评价按各自适用依据另行办理。', 11, True)
    sw = params.get("switches", {})
    _p(doc, f"允许横倾角中的轮胎变形角采用{sw.get('beta1_mode', '原书口径')}。", 11)

    # 二、基础参数
    _h(doc, "二、基础参数")
    _table(doc, [
        ["货物质量 m1", f"{params['m1_t']} t", "挂车质量 m2", f"{params['m2_t']} t"],
        ["货物长×宽×高",
         f"{params['cargo_L']}×{params['cargo_W']}×{params['cargo_H']} m",
         "截面形状", params["shape"]],
        ["货物重心高出车板 hg", f"{params['hg_m']} m",
         "货物重心离地高 H1", f"{R.get('Ha_mm', 0) and params['d_m'] + params['hg_m']:.3f} m"],
        ["车板上表面离地 d", f"{params['d_m']} m",
         "挂车重心离地 H2", f"{params['H2_m']} m"],
        ["稳定面高 H0", f"{params['H0_m']} m",
         "组合重心距稳定面高 H", f"{R['H_mm']:.1f} mm"],
        ["挂车轴数 n", str(params["n"]), "轴距 a", f"{params['a_m']} m"],
        ["纵列距 b", f"{params['b_m']} m", "编点方式", params["mode"]],
        ["一点轴数 n1", str(params["n1"]), "两点轴数 n2", str(params["n2"])],
        ["允许最大轴载 Nmax", f"{params['Nmax_kN']} kN",
         "单悬架轮胎数 q", str(int(params["q_tyre"]))],
        ["轮胎斜率 Kp", f"{params['Kp_mm_per_kN']} mm/kN",
         "储能器", "开启" if params["acc_on"] else "关闭"],
        ["制动力矩 Mj", f"{params['Mj_kNm']} kN·m",
         "附着系数 μ", str(params["mu_road"])],
        ["风力等级", f"{params['wind_level']} 级",
         "地面粗糙度", params["terrain"] + " 类"],
        ["道路纵坡 tanγ", f"{params['tan_gamma_pct']} %",
         "道路横坡 tanα", f"{params['tan_alpha_pct']} %"],
        ["装载压力误差 ε", f"{params['eps_pct']} %",
         "荷载系数 kc", str(params["kc"])],
        ["倾覆安全系数 k1", str(params["k1"]),
         "超载安全系数 k2", str(params["k2"])],
    ], header=["参数", "取值", "参数", "取值"])

    # 三、编点平面图
    _h(doc, "三、挂车液压支承编点平面图")
    if img1 and os.path.exists(img1):
        _figure(doc, img1, '挂车液压支承编点平面图')
    _p(doc, f"合力位置：A({R['xA_mm']:.0f}, {R['yA_mm']:.0f})　"
            f"B({R['xB_mm']:.0f}, {R['yB_mm']:.0f})　"
            f"C({R['xC_mm']:.0f}, {R['yC_mm']:.0f})　[mm]", 11)
    _p(doc, f"重心投影：M({R['xg_mm']:.0f}, {R['yg_mm']:.0f})　[mm]", 11)

    # 四、三维受力示意图
    _h(doc, "四、稳定性计算三维受力示意图")
    if img2 and os.path.exists(img2):
        _figure(doc, img2, '稳定性三维受力示意图')

    # 五、计算结果汇总
    _h(doc, "五、计算结果汇总")
    _table(doc, [
        ["组合重心距稳定面高 H", f"{R['H_mm']:.1f} mm", "式(3-2)"],
        ["稳定线 ME", f"{R['ME_mm']:.1f} mm", "式(3-3)"],
        ["静态几何稳定角 φ", f"{R['phi_deg']:.2f}°", "式(3-3)"],
        ["制动惯性力 Fj", f"{R['Fj_kN']:.2f} kN", "式(3-16)"],
        ["侧向风力 Fw", f"{R['Fw_kN']:.2f} kN", "式(3-15)"],
        ["装载误差角 β0", f"{R['beta0_deg']:.2f}°", "式(3-21)"],
        ["轮胎变形角 β1", f"{R['beta1_deg']:.2f}°", "式(3-12)"],
        ["储能器角 β2", f"{R['beta2_deg']:.2f}°", "式(3-14)"],
        ["倾覆允许横坡 αk1", f"{R['ak1_deg']:.2f}°", "式(3-25)"],
        ["超载允许横坡 αk2", f"{R['ak2_deg']:.2f}°", "式(3-29)"],
        ["允许横坡 αk", f"{R['ak_deg']:.2f}°", "式(3-30)"],
        ["车体允许横倾角 ψk", f"{R['psik_deg']:.2f}°", "式(3-31)"],
        ["允许道路纵坡 γk",
         (f"{R['gk_deg']:.2f}°" if R.get("gk_deg") == R.get("gk_deg")
          else "—（纵向不控制）"), "式(3-36)(3-37)"],
        ["允许风力 [Fw]", f"{R['Fw_allow_kN']:.2f} kN", "式(3-35)"],
        ["塌点临界重心高 Hp", f"{R['Hp_mm']:.1f} mm", "第三节"],
        ["稳定性级别", R["level"], "表3-5"],
    ], header=["项目", "结果", "依据"])

    # 六、结论与建议
    _h(doc, "六、结论与建议")
    _p(doc, f"稳定性级别：{R['level']}", 12, True)
    _p(doc, R["level_desc"], 11.5)
    _p(doc, "技术控制措施：", 11.5, True)
    for i, a in enumerate(R["level_advice"], 1):
        _p(doc, f"{i}. {a}", 11, indent=18)
    if out["warns"]:
        _p(doc, "告警与口径提示：", 11.5, True)
        for w in out["warns"]:
            _p(doc, "· " + w, 11, indent=18)

    # 七、完整计算过程
    _h(doc, "七、完整计算过程")
    _calculation_steps(doc, out["steps"])
    _structural_section(doc, R.get('structural'), structural_charts, '八、挂车纵梁分析')
    return doc


def _hydraulic_report(doc, params, out, img1, img2, contact_path, failure_path, settled_path, route_figures):
    h = out['results']['hydraulic']
    layout = params['hydraulic_layout']
    _h(doc, '一、工况与参数')
    _p(doc, '计算依据', 11, True)
    _p(doc, '轴载与车辆稳定性概念见《公路大件运输技术》第二、三章。按实际油路求回路合力位置，以竖向力和纵横向力矩平衡求解各支承反力。', 11)
    if layout.springs:
        _p(doc, '四回路增加整组等效刚度和相对支承高度，按竖向变形相容计算反力。出现卸载时按剩余承压支承复核。', 11)
    if h['road_loads']:
        _p(doc, '坡面校核按给定坡度、制动及侧风逐工况平衡。按风级估算时采用教材表 3-2 至 3-4。使用直接输入时，以本报告列出的侧风值和作用高为准。', 11)
    if h['collapse'] or h['failure_cases']:
        _p(doc, '失压与机械限位按剩余支承及接触位置做静力筛查。推导和独立算例见项目资料《多纵列计算调研》。', 11)
    for warning in out['warns']:
        _p(doc, warning, 11)
    _table(doc, [
        ['挂车布局', f"{params['n']} 条轴线 × {h['columns']} 纵列"],
        ['轴距', f"{params['a_m']:.3f} m"],
        ['货物 / 挂车质量', f"{params['m1_t']:g} / {params['m2_t']:g} t"],
        ['纵坡 / 横坡', f"{params['tan_gamma_pct']:+.2f}% / {params['tan_alpha_pct']:+.2f}%"],
        ['组合重心高出稳定面', f"{h['height_m']:.3f} m"],
        ['单悬架额定载荷', _rating_text(h)],
    ], header=['项目','输入或换算结果'])
    _h(doc, '二、悬架编点')
    _table(doc, [[str(i), *('停用' if c=='-' else c for c in row)] for i,row in enumerate(layout.grid,1)],
           header=['从前端起轴线', *(f'纵列 {i}' for i in range(1,h['columns']+1))])
    if layout.springs:
        _table(doc, [[key,f'{s.stiffness_kN_mm:g}',f'{s.rest_offset_mm:+g}'] for key,s in layout.springs.items()],
               header=['回路','整组刚度 / kN/mm','支承高度差 / mm'])
    _figure(doc, img1, '逐悬架编点与回路合力位置')
    _h(doc, '三、坡面静载与失压筛查')
    _p(doc, f"水平工况：{h['states']['level']}。给定坡面：{h['states']['route']}。", 11, True)
    def load(value, phase):
        return '—' if h['states'][phase]=='支承范围外' else f'{max(0.,value):.2f}'
    _table(doc, [[c['group'],c['count'],load(c['level_kN'],'level'),load(c['route_kN'],'route'),
                  load(c['route_per_suspension_kN'],'route')]
                 for c in h['circuits']], header=['回路','悬架数','水平反力 / kN','坡面反力 / kN','单悬架 / kN'])
    _report_axle_loads(doc,h['axle_loads'])
    if h['road_loads']:
        _report_route_loads(doc,h['road_loads'],[c['group'] for c in h['circuits']])
    _figure(doc, img2, '给定坡面 · 道路工况回路载荷' if h['road_loads'] else '液压回路静载')
    if h['route_sections']:
        _report_route_sections(doc,h['route_sections'])
        for index, name, source in route_figures:
            _figure(doc, str(source), f'第 {index} 路段 · {name} · 力学工况图')
    _table(doc, [[entry['direction'],f"{entry['angle_deg']:.2f}°" if entry['angle_deg'] is not None else '—',
                  entry['unloads'] or '—'] for entry in h['geometry']], header=['方向','几何临界角','首先卸载回路'])
    if h['failure_cases']:
        _h(doc, '单回路失压后的剩余三点筛查', 12)
        _p(doc, '载荷为剩余回路的单悬架法向荷载，单位 kN。', 11)
        rows = []
        for case in h['failure_cases']:
            values = [f'{case["per_suspension_kN"][key]:.2f}' if key in case['per_suspension_kN'] else '—' for key in layout.springs]
            rows.append([case['group'], *values, case['state']])
        _table(doc, rows, header=['失压回路', *layout.springs, '判定'])
        if failure_path is not None:
            _figure(doc, str(failure_path), '单回路失压后三点支承筛查')
    else:
        _table(doc, [[group,f'{distance*1000:.1f} mm'] for group,distance in h['loss_distance_m'].items()],
               header=['失压回路','坡面重心投影距剩余支承线段'])
    if h['collapse']:
        _h(doc, '塌点后首次机械接触', 12)
        limit = h['stop_limit_kN']
        _p(doc, f'单处机械限位允许载荷 {limit:.2f} kN。' if limit is not None else '单处机械限位承载力未填写。', 11)
        if h['failure_cases']:
            _p(doc, '绕轴工况的本表反力按首触支承位置和完全失压估算。载荷转移工况记录首触时的液压反力。', 11)
        rows = []
        for case in h['collapse']:
            angle = f"{case['angle_deg']:.3f}°" if 'angle_deg' in case else '—'
            contacts = '、'.join(f"{point['axle']}/{point['column']}" for point in case['contacts']) or '—'
            margin = f"{1000*case['margin_m']:+.1f}" if 'margin_m' in case else '—'
            force = f"{case['stop_kN']:.2f}" if 'stop_kN' in case else '—'
            state = case['state']
            if 'release_fraction' in case:
                stage = '开始绕轴时' if case['pivot'] else '载荷转移阶段'
                state += f"（{stage}已释放初始反力 {case['release_fraction']:.1%}）"
            rows.append([case['group'],angle,contacts,margin,force,state])
        _table(doc, rows, header=['失压回路','转角','限位轴线/纵列','边线余量 / mm','限位反力 / kN','判定'])
        if contact_path is not None:
            _figure(doc, str(contact_path), '机械限位首触')
        settled = list(settled_cases(h))
        if settled:
            _h(doc, '完全失压后的静态承载', 12)
            _p(doc, '未触限位的工况沿用剩余三点静载。载荷转移时触限位采用运输姿态，绕轴触限位采用首触姿态。', 11)
            if h['stop_stiffness_kN_mm'] is not None:
                _p(doc, f"首触后的局部静载采用单处限位等效刚度 {h['stop_stiffness_kN_mm']:g} kN/mm。", 11)
            for group, static in settled:
                _settled_report(doc,h,group,static)
            if settled_path is not None:
                _figure(doc, str(settled_path), '完全失压后支承静载')
    _h(doc, '四、计算过程')
    _calculation_steps(doc, out['steps'])


def _report_axle_loads(doc, data):
    _p(doc, '车货合计逐轴静载', 11, True).paragraph_format.keep_with_next = True
    _p(doc, '轴线从车头向后编号，坐标以首尾轴线中点为零，向前为正。停用悬架的载荷为零。额定值以单悬架比较。', 10.5)
    def display(value):
        return '—' if value is None else f'{value:.2f}'

    rows = [[row['axle'],f"{row['x_m']:+.3f}",row['enabled'],display(row['level']['force_kN']),display(row['route']['force_kN'])]
            for row in data['rows']]
    rows.append(['全车合计','—',sum(row['enabled'] for row in data['rows']),
                 display(data['total_kN']['level']),display(data['total_kN']['route'])])
    _table(doc,rows,header=['轴线','纵向坐标 / m','启用悬架数','水平面合计 / kN','给定坡面合计 / kN'])


def _settled_report(doc, hydraulic, group, result):
    heading = _p(doc, f"{group} 回路完全失压 · {result['state']}", 11, True)
    if 'per_suspension_kN' not in result:
        return
    heading.paragraph_format.keep_with_next = True
    supports = list(settled_supports(hydraulic,result))
    rows = [[row['name'],row['count'] if row['count'] is not None else '—',
             f"{row['unit_load_kN']:.2f}" if row['unit_load_kN'] is not None else '—',
             f"{row['force_kN']:.2f}", f"{row['compression_mm']:.2f}" if row['compression_mm'] is not None else '—',
             row['status']] for row in supports]
    _table(doc,rows,header=['支承位置','悬架数','单悬架 / kN','合力 / kN','限位压缩 / mm','状态'])
    total = math.fsum(row['force_kN'] for row in supports)
    _p(doc, f"法向力合计 {total:.2f} kN，目标法向力 {hydraulic['normal_kN']:.2f} kN。", 11)
    if 'support_m' in result:
        reference = '首触后附加转角' if result['reference']=='first_contact' else '相对运输姿态转角'
        _p(doc, f"限位合计 {result['total_stops_kN']:.2f} kN，最小边线余量 {result['margin_m']*1000:.1f} mm，"
                f"{reference} {result['tilt_deg']:.3f}°。求解力矩残差 {result['moment_residual_kNm']:.3g} kN·m。", 11)


def _report_route_loads(doc, road, groups):
    _p(doc, '坡面力学校核', 12, True)
    adhesion = f"{road['adhesion']:.3f}" if road['adhesion'] is not None else '未填写'
    _p(doc, f"制动减速度 {road['brake_mps2']:+.2f} m/s²，侧风合力 {road['wind_kN']:.2f} kN"
            f"（{road['wind_mode']}），风力作用点高出稳定面 {road['wind_height_m']:.2f} m。道路附着系数 {adhesion}。", 11)
    _p(doc, '回路各栏为单悬架法向载荷，单位 kN。', 10.5)
    rows = [[c['name'],*(f"{c['per_suspension_kN'][g]:.2f}" if c['support_state']!='支承范围外' else '—' for g in groups),c['support_state'],
             f"{c['adhesion_required']:.3f}",c['adhesion_state']] for c in road['cases']]
    _table(doc, rows, header=['工况',*groups,'支承判定','附着需求','整体附着'])
    if road['wind_thresholds']:
        _p(doc, '指定制动下侧风首次边界（未计安全系数）', 11, True)
        rows = [[e['direction'], f"{e['wind_kN']:.2f} kN" if e['wind_kN'] is not None else '—',e['reason']]
                for e in road['wind_thresholds']]
        _table(doc,rows,header=['风力方向','边界侧风','控制项'])


def _report_route_sections(doc, route):
    _p(doc,'多路段工况对比',12,True)
    summary = route['summary']
    _p(doc,f"按同一车货状态计算 {len(route['sections'])} 个勘测路段。{summary['alert_count']} 个路段需复核，"
           f"{summary['unchecked_count']} 个路段的附着待核。",11)
    rows = []
    conditions = []
    for section in route['sections']:
        result = section['summary']
        load, adhesion = result['load'],result['adhesion']
        alerts = list(result['alerts'])
        if adhesion is None:
            alerts.append('附着待核')
        rows.append([section['name'],f"{result['geometry']['margin_m']*1000:+.1f}",
                     f"{load['load_kN']:.2f}" if load else '—',f"{adhesion['ratio']:.1%}" if adhesion else '—',
                     '、'.join(alerts) or '静力筛查满足'])
        conditions.append([section['name'],f"{section['longitudinal_pct']:+.2f} / {section['cross_pct']:+.2f}",
                           f"{section['brake_mps2']:+.2f}",f"{section['wind_kN']:.2f} / {section['wind_height_m']:.2f}",
                           f"{section['adhesion']:.3f}" if section['adhesion'] is not None else '未测'])
    _table(doc,conditions,header=['路段','纵坡 / 横坡（%）','制动 / m/s²','侧风 kN / 作用高 m','附着系数'])
    _table(doc,rows,header=['路段','最小边线余量 / mm','控制悬架载荷 / kN','附着利用率','判定'])

    geometry, load, adhesion = (summary[key] for key in ('geometry','load','adhesion'))
    _p(doc,f"最小边线余量 {geometry['margin_m']*1000:+.1f} mm，{geometry['section']} · {geometry['case']}。",11)
    if load:
        rating = f" / 额定 {load['limit_kN']:g} kN" if 'limit_kN' in load else ''
        _p(doc,f"最高单悬架载荷利用率 {load['ratio']:.1%}，载荷 {load['load_kN']:.2f} kN{rating}。"
               f"{load['section']} · {load['case']} · {load['group']} 回路。",11)
    if adhesion:
        _p(doc,f"已填写附着系数的路段中，最高附着利用率 {adhesion['ratio']:.1%}，{adhesion['section']} · {adhesion['case']}。",11)
    _p(doc,'支承范围外的工况保留边线余量和附着需求，悬架峰值统计采用能建立支承平衡的工况。',11)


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
        block = step.block or '其他计算'
        if block != current:
            _h(doc, block, 12)
            current = block
        name = f'{step.title}　式 {step.sid}' if step.sid and step.sid != '—' else step.title
        title = _p(doc, name, 10.5, True)
        title.paragraph_format.space_before = Pt(6)
        title.paragraph_format.space_after = Pt(2)
        paragraphs = [title]
        if step.formula:
            paragraphs.append(_calculation_line(doc, '公式', step.formula, math_text=True))
        if step.substituted:
            paragraphs.append(_calculation_line(doc, '代入', step.substituted, math_text=True))
        if step.value is not None:
            value = f'{step.value} {step.unit}'.rstrip() if math.isfinite(step.value) else '—'
            paragraphs.append(_calculation_line(doc, '结果', value, bold=True))
        if step.note:
            paragraphs.append(_calculation_line(doc, '说明', step.note))
        for paragraph in paragraphs[:-1]:
            paragraph.paragraph_format.keep_with_next = True


def _structural_section(doc, structural, structural_charts, heading):
    if structural:
        _h(doc, heading).paragraph_format.page_break_before = True
        _p(doc, '货物静载下的整车纵梁结果。变形以车架两端连线为基准。', 11)
        _p(doc, '依据《公路大件运输技术》第四章分配横梁和托架载荷，按纵向力矩求弯矩、剪力并分段积分求变形。多托架按单向接触求分力，限值采用本次输入的车辆资料。', 10.5)
        checks = structural['checks']
        limits = structural['limits']
        status = {None: '未校核', True: '满足', False: '不满足'}
        extremes = structural['extremes']

        def positions(entries, include_zero=False):
            rows = []
            for entry in entries:
                if include_zero or abs(entry['value'])>1e-8:
                    rows.extend(f'{lo:.3f}–{hi:.3f}' if hi>lo else f'{lo:.3f}'
                                for lo,hi in entry.get('regions_m',[(entry['x_m'],entry['x_m'])]))
            return '、'.join(rows) or '—'

        governing_shear = [entry for entry in extremes['shear']
                           if abs(abs(entry['value'])-structural['shear_kN'])<=1e-8]
        def limit_text(key, unit, negative=False):
            value = limits[key+'_limit']
            if value is None:
                return '未填写'
            return f"{'≥ −' if negative else '≤ '}{value:.8g} {unit}"

        peak_rows = [
            ['最大正弯矩', f"{structural['positive_moment_kNm']:.2f} kN·m", positions(extremes['moment'][:1]),limit_text('positive','kN·m'),status[checks['positive']]],
            ['最小负弯矩', f"{structural['negative_moment_kNm']:.2f} kN·m", positions(extremes['moment'][1:]),limit_text('negative','kN·m',True),status[checks['negative']]],
            ['最大绝对剪力', f"{structural['shear_kN']:.2f} kN", positions(governing_shear),limit_text('shear','kN'),status[checks['shear']]],
            ['控制点变形', f"{structural['deflection_mm']:.2f} mm", positions(extremes['deflection']),limit_text('deflection','mm'),status[checks['deflection']]],
        ]
        for label, entry in zip(('线形最高点','线形最低点'),extremes.get('loaded_profile', ())):
            peak_rows.append([label, f"{entry['value']:+.3f} mm", positions([entry],include_zero=True), '—', '—'])
        _table(doc, peak_rows, header=['项目','计算结果','控制位置 / m','采用限值','判定'], widths=[1.05,1.1,1.6,1.05,.75])
        _p(doc, '剪力和弹性变形限值按绝对值比较。', 10.5)
        if 'loaded_profile' in extremes:
            _p(doc,'线形包含初始预拱。',10.5)
        _p(doc, '货物托架反力与间隙', 11, True)
        rows = []
        for index, support in enumerate(structural['supports'], 1):
            force, gap = support['force_kN'], support['gap_mm']
            state = '承载' if force > 1e-6 else '脱空' if gap > 1e-6 else '零载'
            rows.append([index, f"{support['x_m']:.3f}", f'{force:.2f}', f'{gap:.3f}', state])
        _table(doc, rows, header=['托架', '距前端 / m', '反力 / kN', '间隙 / mm', '状态'])
        if sections := structural.get('rigidity_sections'):
            _p(doc, '各区间采用的整车抗弯刚度', 11, True)
            _table(doc, [[f"{s['start_m']:.3f}", f"{s['end_m']:.3f}", f"{s['ei_kNm2']:.2f}"] for s in sections],
                   header=['距前端起点 / m','距前端终点 / m','合计抗弯刚度 / kN·m²'])
        chart_names = ('装载布置', '纵梁受力简图', '弯矩', '切向力', '变形')
        for index, (name, source) in enumerate(zip(chart_names, structural_charts)):
            if index in (1, 3):
                title = '纵梁受力与弯矩' if index == 1 else '切向力与变形'
                _h(doc, title, 12).paragraph_format.page_break_before = True
            _figure(doc, source, name, max_height=Mm(101))
