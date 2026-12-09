"""Word 验算报告生成。

纯文档构造逻辑，不依赖任何 Qt 控件；密码校验、文件选择与保存由界面层负责。
"""
import datetime
import os
import re

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK

from config import ACCEPTANCE_NOTE


# Word 全局字体：楷体_GB2312、黑色、支持加粗
def set_font_kai(run, font_size=12, bold=False):
    run.font.name = "楷体_GB2312"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "楷体_GB2312")
    run.font.size = Pt(font_size)
    # 显式设置为黑色（Word 默认正文即为黑色，显式设置更稳妥）。
    run.font.color.rgb = RGBColor(0, 0, 0)
    run.font.bold = bold


# 给段落设置悬挂缩进（对齐参考报告的 w:ind w:left/w:hanging/w:hangingChars）。
def _set_hanging_ind(p, left, hanging, chars):
    pPr = p._p.get_or_add_pPr()
    ind = pPr.find(qn("w:ind"))
    if ind is None:
        ind = OxmlElement("w:ind")
        pPr.append(ind)
    ind.set(qn("w:left"), str(left))
    ind.set(qn("w:hanging"), str(hanging))
    ind.set(qn("w:hangingChars"), str(chars))


# 设置段落标记自身的格式，使行尾隐含标记与正文一致（楷体、12pt、黑色、非加粗）。
def _set_parmark_rpr(p):
    pPr = p._p.get_or_add_pPr()
    rpr = OxmlElement("w:rPr")
    rf = OxmlElement("w:rFonts")
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
        rf.set(qn(attr), "楷体_GB2312")
    b = OxmlElement("w:b")
    b.set(qn("w:val"), "0")
    c = OxmlElement("w:color")
    c.set(qn("w:val"), "000000")
    sz = OxmlElement("w:sz")
    sz.set(qn("w:val"), "24")
    rpr.append(rf)
    rpr.append(b)
    rpr.append(c)
    rpr.append(sz)
    pPr.append(rpr)


# 把五分节验算文本排成参考报告的悬挂缩进块：
#   区块标题（一/二/三/四/五、…）-> 14pt 加粗；滑移/倾覆块标题（【…】）-> 12pt 加粗；
#   其余内容行 12pt 非加粗，块内行间用 textWrapping 换行分隔。
def _render_calc_blocks(doc, calc_text):
    blocks = []  # (kind, title, [content_lines])
    for raw_line in (calc_text or "").splitlines():
        norm = raw_line.replace("\u00a0", " ")
        stripped = norm.strip()
        if not stripped:
            continue
        if re.match(r"^[一二三四五六七八九十]、", stripped):
            blocks.append(("section", norm, []))
        elif stripped.startswith("【"):
            blocks.append(("slide", norm, []))
        else:
            if blocks:
                blocks[-1][2].append(norm)
            else:
                blocks.append(("section", norm, []))
    for kind, title, content in blocks:
        if kind == "section":
            hanging, tsize = 562, 14
        else:
            hanging, tsize = 482, 12
        p = doc.add_paragraph()
        _set_hanging_ind(p, 480, hanging, 200)
        _set_parmark_rpr(p)
        tr = p.add_run(title)
        set_font_kai(tr, tsize, bold=True)
        for line in content:
            br_run = p.add_run()
            set_font_kai(br_run, 12, bold=False)
            br_run.add_break(WD_BREAK.TEXT_WRAPPING)
            cr = p.add_run(line)
            set_font_kai(cr, 12, bold=False)


# =====================================================================
# 稳定性检测系统：Word 计算报告
# =====================================================================
def _h(doc, text, size=14):
    h = doc.add_heading("", level=1 if size >= 14 else 2)
    r = h.add_run(text)
    set_font_kai(r, size, bold=True)
    return h


def _p(doc, text, size=12, bold=False, indent=0):
    p = doc.add_paragraph()
    if indent:
        p.paragraph_format.left_indent = Inches(indent / 72.0)
    r = p.add_run(text)
    set_font_kai(r, size, bold)
    return p


def _table(doc, rows, header=None, widths=None):
    t = doc.add_table(rows=0, cols=len(header) if header else len(rows[0]))
    t.style = "Table Grid"
    if header:
        cells = t.add_row().cells
        for i, v in enumerate(header):
            cells[i].text = ""
            set_font_kai(cells[i].paragraphs[0].add_run(str(v)), 10.5, True)
    for row in rows:
        cells = t.add_row().cells
        for i, v in enumerate(row):
            cells[i].text = ""
            set_font_kai(cells[i].paragraphs[0].add_run(str(v)), 10.5)
    return t


def build_report(params, out, img1, img2):
    """构造稳定性计算报告并返回 Document 对象。"""
    R = out["results"]
    case = params.get("case", {})
    doc = Document()

    title = doc.add_heading("", level=0)
    set_font_kai(title.add_run("公路大件运输稳定性计算报告"), 18, True)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _p(doc, f"报告生成时间：{datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    _p(doc, f"项目名称：{case.get('case_name', '—')}    "
            f"路段：{case.get('case_section', '—')}    "
            f"编制人：{case.get('case_author', '—')}    "
            f"日期：{case.get('case_date', '—')}")

    # 一、计算依据与口径声明
    _h(doc, "一、计算依据与口径声明")
    for line in ACCEPTANCE_NOTE.split("\n"):
        _p(doc, line, 11)
    _p(doc, "本报告采用原项目计算模型和历史参考资料，现行规范适用性尚未核实；结果须由具备相应能力的专业人员结合实际运输方案复核。", 11, True)
    sw = params.get("switches", {})
    _p(doc, f"本次计算口径：ψk 中 β1 取值 = {sw.get('beta1_mode', '原书口径')}；"
            f"评价边界 = {sw.get('eval_boundary', '原书口径')}", 11, True)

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
        doc.add_picture(img1, width=Inches(6.2))
    _p(doc, f"合力位置：A({R['xA_mm']:.0f}, {R['yA_mm']:.0f})　"
            f"B({R['xB_mm']:.0f}, {R['yB_mm']:.0f})　"
            f"C({R['xC_mm']:.0f}, {R['yC_mm']:.0f})　[mm]", 11)
    _p(doc, f"重心投影：M({R['xg_mm']:.0f}, {R['yg_mm']:.0f})　[mm]", 11)

    # 四、三维受力示意图
    _h(doc, "四、稳定性计算三维受力示意图")
    if img2 and os.path.exists(img2):
        doc.add_picture(img2, width=Inches(6.0))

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
    lines = []
    cur_block = None
    for st in out["steps"]:
        if st.block != cur_block:
            cur_block = st.block
            lines.append(f"【{cur_block}】")
        head = f"[式{st.sid}] {st.title}" if st.sid and st.sid != "—" else st.title
        val = f" = {st.value} {st.unit}" if st.value is not None else ""
        lines.append(head + val)
        if st.formula:
            lines.append("公式：" + st.formula)
        if st.substituted:
            lines.append("代入：" + st.substituted)
        if st.note:
            lines.append("注：" + st.note)
    _render_calc_blocks(doc, "\n".join(lines))

    return doc
