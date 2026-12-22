"""Compose a Word report from a single solver snapshot."""
import datetime

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH

from app.assessment_presentation import assessment_for_display
from app.drawing_catalog import BASE_DRAWINGS
from app.presentation import professional_text
from app.service import CASE_DOCUMENT_FIELDS
from .report_beam import _structural_section
from .report_hydraulic import _hydraulic_report
from .report_process import _calculation_steps
from .report_style import _catalog_figures, _font, _h, _p, _setup_document, _table

# Keep the pre-R6 import surface without duplicating the chapter implementations.
import math
import re
from io import BytesIO
from unicodedata import east_asian_width
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Mm, Pt, RGBColor
from app.drawing_catalog import BEAM_DRAWINGS, DRAWINGS_BY_KIND, ROAD_DRAWING, route_section_caption
from .report_process import MATH_MARKS
from .report_style import BODY_FONT, CHINESE_FONT, CONTENT_WIDTH
from .settled_trace import settled_cases, settled_supports


def _overview(doc, params, results):
    assessment = results['assessment']
    _h(doc, '校核摘要 · '+assessment['rating'], 12)
    rows = [[r['label'], r['detail'], r['rating']] for r in assessment['rows']]
    table = _table(doc, rows, header=['校核项','本次工况或控制值','判定'], widths=[1.15,3.45,1.65])
    for row in table.rows[1:]:
        cell = row.cells[-1]
        if any(flag in cell.text for flag in ('不合格','超载','支承范围外','待核定')):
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


def build_report(params, out, drawings, *, route_figures=()):
    """构造稳定性计算报告并返回 Document 对象。"""
    raw = out["results"]
    R = {**raw, "assessment": assessment_for_display(raw), "level_desc": professional_text(raw.get("level_desc", ""))}
    out = {**out, "results": R}
    case = params.get("case", {})
    doc = Document()

    _cover(doc, case, R)
    _overview(doc, params, R)
    _actions(doc, R)
    _project_sources(doc, case)
    _basis(doc, R)
    if 'hydraulic' in R:
        _hydraulic_report(doc, params, out, drawings, route_figures)
        _structural_section(doc, R.get('structural'), drawings, '五、挂车纵梁分析')
        return doc

    _standard_parameters(doc, params, R)
    _standard_figures(doc, R, drawings)
    _standard_summary(doc, R, out)
    # 七、完整计算过程
    _h(doc, "七、完整计算过程")
    _calculation_steps(doc, out["steps"])
    _structural_section(doc, R.get('structural'), drawings, '八、挂车纵梁分析')
    return doc


def _cover(doc, case, R):
    project = str(case.get('case_name') or '未命名项目')
    if case.get('training') and project == '练习 · 教材例4-1 · 四托架与纵梁加强':
        project = '练习 · 算例 4-1 · 四托架与纵梁加强'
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


def _actions(doc, R):
    issues = [row for row in R['assessment']['rows'] if row['action']]
    if issues:
        _h(doc, '整改与核定事项', 12)
        for row in sorted(issues, key=lambda row: row['state'] != '不满足'):
            _p(doc, ('整改' if row['state']=='不满足' else '核定')+' · '+row['label'], 10, True)
            _p(doc, '控制值或待核原因：'+row['detail'], 10)
            _p(doc, '处理建议：'+row['action'], 10)
    for advice in R['assessment']['advice']:
        _p(doc,advice,10)


def _basis(doc, R):
    basis = R.get('calculation_basis')
    if basis:
        _h(doc, '计算版本与参数来源', 12)
        _p(doc, f"求解器 {basis['solver_version']} · {basis['layout']} · "
                f"横坡分级 {professional_text(basis['beta1_mode'])} · 评价边界 {professional_text(basis['eval_boundary'])}", 10)
        values = {**basis['parameters'], 'beta1_mode': basis['beta1_mode'], 'eval_boundary': basis['eval_boundary']}
        _p(doc, '本次系数　' + '，'.join(f'{k}={values[k]:g}' for k in ('k1','k2','kc')), 10)
        if basis.get('original_k1') is not None:
            _p(doc, f"原模型 k1={basis['original_k1']:g}，本次按 k1={values['k1']:g} 复算。", 10)
        if basis['defaults']:
            _p(doc, '采用缺省值　' + '，'.join(f'{k}={values[k]}' for k in basis['defaults']), 10)
        if basis['curves']:
            _p(doc, '实测曲线替代　' + '，'.join(f'{k} → {v}' for k,v in basis['curves'].items()), 10)


def _standard_parameters(doc, params, R):
    # 一、计算依据与口径声明
    _h(doc, '一、计算依据与适用范围')
    _p(doc, '标准三点编点采用《公路大件运输技术》第三章。几何稳定性参见式（3-1）至（3-9），力学校核参见式（3-10）至（3-37），稳定性分级采用表 3-1 和表 3-5。', 11)
    _p(doc, '侧风按上述资料式（3-15）及表 3-2 至 3-4 估算，风载系数源于该资料采用的历史版本；工程应用须复核项目采用的风荷载依据及适用性。', 11)
    _p(doc, '本报告用于车辆和挂车校核。路线空间、桥涵结构和许可评价按各自适用依据另行办理。', 11, True)
    sw = params.get("switches", {})
    _p(doc, f"允许横倾角中的轮胎变形角采用{professional_text(sw.get('beta1_mode', '原书口径'))}。", 11)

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
        ["轮胎斜率 Kp", "采用实测曲线" if params['calibration'].get('tyre_curve') else f"{params['Kp_mm_per_kN']} mm/kN",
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


def _standard_figures(doc, R, drawings):
    # 三、基础图
    _h(doc, '三、稳定性分析基础图')
    _catalog_figures(doc, drawings, BASE_DRAWINGS[:1])
    _p(doc, f"合力位置：A({R['xA_mm']:.0f}, {R['yA_mm']:.0f})　"
            f"B({R['xB_mm']:.0f}, {R['yB_mm']:.0f})　"
            f"C({R['xC_mm']:.0f}, {R['yC_mm']:.0f})　[mm]", 11)
    _p(doc, f"重心投影：M({R['xg_mm']:.0f}, {R['yg_mm']:.0f})　[mm]", 11)

    # 四、几何及受力图
    _h(doc, '四、几何及受力图')
    _catalog_figures(doc, drawings, BASE_DRAWINGS[1:])


def _standard_summary(doc, R, out):
    # 五、计算结果汇总
    _h(doc, "五、计算结果汇总")
    tilt_basis = "允许状态" if R.get('lateral_beta_mode') == '严格口径' else "倾覆临界"
    _table(doc, [
        ["组合重心距稳定面高 H", f"{R['H_mm']:.1f} mm", "式(3-2)"],
        ["稳定线 ME", f"{R['ME_mm']:.1f} mm", "式(3-3)"],
        ["静态几何稳定角 φ", f"{R['phi_deg']:.2f}°", "式(3-3)"],
        ["制动惯性力 Fj", f"{R['Fj_kN']:.2f} kN", "式(3-16)"],
        ["侧向风力 Fw", f"{R['Fw_kN']:.2f} kN", "式(3-15)"],
        ["装载误差角 β0", f"{R['beta0_deg']:.2f}°", "式(3-21)"],
        [tilt_basis + "轮胎角 β1", f"{R['beta1_deg']:.2f}°", "式(3-12)"],
        [tilt_basis + "储能器角 β2", f"{R['beta2_deg']:.2f}°", "式(3-14)"],
        ["倾覆允许横坡 αk1", f"{R['ak1_deg']:.2f}°", "式(3-25)"],
        ["超载允许横坡 αk2", f"{R['ak2_deg']:.2f}°" if R['lateral_overload_valid'] else "剩余反力为负，未采用", "式(3-29)"],
        ["允许横坡 αk", f"{R['ak_deg']:.2f}°", "式(3-30)"],
        ["允许状态采用 β1 / β2", f"{R['psik_beta1_deg']:.5f}° / {R['psik_beta2_deg']:.5f}°", "式(3-31)"],
        ["车体允许横倾角 ψk", f"{R['psik_deg']:.2f}°", "式(3-31)"],
        ["双向控制纵坡 γk",f"{R['gk_deg']:.3f}°","式(3-23)双向包络"],
        ["允许风力 [Fw]", f"{R['Fw_allow_kN']:.2f} kN", "式(3-35)"],
        ["塌点临界重心高 Hp", f"{R['Hp_mm']:.1f} mm", "第三节"],
        ["稳定性级别", R["level"], "表3-5"],
    ], header=["项目", "结果", "依据"])

    # 六、结论与建议
    _h(doc, "六、结论与建议")
    _p(doc, "综合校核 · "+R['assessment']['rating'],12,True)
    _p(doc, f"稳定性级别：{R['level']}", 12, True)
    _p(doc, R["level_desc"], 11.5)
    _p(doc, "分项处理要求见报告首页的校核摘要及整改与核定事项。", 11)
    if out["warns"]:
        _p(doc, "告警与口径提示：", 11.5, True)
        for w in out["warns"]:
            _p(doc, "· " + professional_text(w), 11, indent=18)
