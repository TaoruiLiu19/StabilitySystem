# -*- coding: utf-8 -*-
"""主窗口：参数输入、两张工程图预览与稳定性校核结果展示。

沿用基线工程（LasingSystem2.0）的界面骨架：
    左表单（页签） + 右结果（图 + 计算书） + 状态徽标 + 菜单
"""
import os
import datetime

from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QLabel, QPushButton, QTextBrowser, QFileDialog,
                             QMessageBox, QTabWidget, QSplitter, QScrollArea,
                             QFrame, QMenu, QAction, QCheckBox)
from PyQt5.QtGui import QPixmap, QTextCursor, QTextBlockFormat
from PyQt5.QtCore import Qt

from config import *
from .qtutil import _app_font, _primary_screen_geometry, APP_QSS
from .widgets import (_row_label, _new_combo, _new_edit, _make_form_group,
                      ClickableImageLabel, ImageViewerDialog)
from ..core.stability import StabilitySolver
from ..core import tables as T
from ..rendering.charts import draw_support_plan, draw_stability_3d
from ..rendering.report import build_report
from ..model import project


_LEFT_PANEL_QSS = """
QTabBar::tab { font-size: 10pt; padding: 5px 12px; min-width: 120px; }
QGroupBox { font-size: 10pt; }
QLabel { font-size: 9pt; }
QLineEdit, QComboBox { font-size: 9pt; }
QPushButton { font-size: 10pt; }
"""

_STATUS_STYLE = {
    "none": ("待计算", "#9e9e9e", "#ffffff"),
    "ok": ("校核合格", "#2e7d32", "#ffffff"),
    "warn": ("需横坡校正", "#ef6c00", "#ffffff"),
    "ng": ("校核不合格", "#c62828", "#ffffff"),
}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(WINDOW_TITLE)
        geo = _primary_screen_geometry()
        self.resize(int(geo.width() * 0.90), int(geo.height() * 0.88))
        self.setStyleSheet(APP_QSS)

        self.temp_dir = OUTPUT_DIR
        os.makedirs(self.temp_dir, exist_ok=True)
        self.img1 = os.path.join(self.temp_dir, "support_plan.png")
        self.img2 = os.path.join(self.temp_dir, "stability_3d.png")

        self.edits = {}
        self.result = None
        self.params = None

        self.init_menu()
        self.init_ui()

    # =================================================================
    def init_menu(self):
        mb = self.menuBar()
        m_file = mb.addMenu("文件")
        for txt, fn in (("新建", self.action_new), ("打开模型", self.action_open),
                        ("保存", self.action_save), ("另存为", self.action_saveas)):
            a = QAction(txt, self)
            a.triggered.connect(fn)
            m_file.addAction(a)

        m_tool = mb.addMenu("工具")
        a_note = QAction("计算方法说明", self)
        a_note.triggered.connect(self.action_show_note)
        m_tool.addAction(a_note)

        m_exp = mb.addMenu("导出")
        for txt, fn in (("保存编点平面图", lambda: self.save_img(1)),
                        ("保存三维受力图", lambda: self.save_img(2)),
                        ("生成 Word 计算报告", self.export_word)):
            a = QAction(txt, self)
            a.triggered.connect(fn)
            m_exp.addAction(a)

    def action_show_note(self):
        QMessageBox.information(self, "计算方法说明", ACCEPTANCE_NOTE)

    # =================================================================
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        splitter = QSplitter(Qt.Horizontal)

        # ---------------- 左侧：表单 ----------------
        left_w = QWidget()
        left_w.setMaximumWidth(700)
        left_v = QVBoxLayout(left_w)
        tab = QTabWidget()
        tab.setStyleSheet(_LEFT_PANEL_QSS)
        tab.tabBar().setExpanding(False)
        tab.tabBar().setElideMode(Qt.ElideNone)

        tab.addTab(self._tab_case(), "① 工程信息")
        tab.addTab(self._tab_cargo(), "② 货物参数")
        tab.addTab(self._tab_trailer(), "③ 挂车参数")
        tab.addTab(self._tab_support(), "④ 编点布置")
        tab.addTab(self._tab_tyre(), "⑤ 轮胎与储能器")
        tab.addTab(self._tab_brake(), "⑥ 制动与风载")
        tab.addTab(self._tab_env(), "⑦ 道路环境")

        left_v.addWidget(tab, 1)
        row = QHBoxLayout()
        self.btn_run = QPushButton("开始稳定性校核")
        self.btn_run.setMinimumHeight(38)
        self.btn_run.clicked.connect(self.run_calc)
        row.addWidget(self.btn_run)
        left_v.addLayout(row)
        splitter.addWidget(left_w)

        # ---------------- 右侧：结果 ----------------
        right_w = QWidget()
        right_v = QVBoxLayout(right_w)

        bar = QHBoxLayout()
        self.lbl_status = QLabel("待计算")
        self.lbl_status.setFixedHeight(30)
        self.lbl_status.setAlignment(Qt.AlignCenter)
        bar.addWidget(self.lbl_status, 2)
        self.lbl_level = QLabel("稳定性级别：—")
        self.lbl_level.setAlignment(Qt.AlignCenter)
        self.lbl_level.setFont(_app_font(10, bold=True))
        bar.addWidget(self.lbl_level, 3)
        bar.addStretch(1)
        self.lbl_key = QLabel("")
        self.lbl_key.setFont(_app_font(9))
        bar.addWidget(self.lbl_key, 6)
        right_v.addLayout(bar)
        self.set_status_badge("none")

        imgs = QHBoxLayout()
        self.img1_lab = ClickableImageLabel()
        self.img1_lab.setFrameShape(QFrame.Box)
        self.img1_lab.setAlignment(Qt.AlignCenter)
        self.img1_lab.setMinimumHeight(240)
        self.img1_lab.clicked.connect(lambda: self.zoom(1))
        self.img2_lab = ClickableImageLabel()
        self.img2_lab.setFrameShape(QFrame.Box)
        self.img2_lab.setAlignment(Qt.AlignCenter)
        self.img2_lab.setMinimumHeight(240)
        self.img2_lab.clicked.connect(lambda: self.zoom(2))
        imgs.addWidget(self.img1_lab)
        imgs.addWidget(self.img2_lab)
        right_v.addLayout(imgs, 5)

        self.text_result = QTextBrowser()
        self.text_result.setOpenExternalLinks(False)
        right_v.addWidget(self.text_result, 4)

        splitter.addWidget(right_w)
        splitter.setStretchFactor(0, 10)
        splitter.setStretchFactor(1, 22)
        splitter.setSizes([700, max(760, self.width() - 700)])

        lay = QVBoxLayout(central)
        lay.addWidget(splitter)

    # ---------------- 各页签 ----------------
    def _grp(self, inner, title, fields, combos=None):
        g, form = _make_form_group(title)
        for name, key, default in fields:
            self.edits[key] = _new_edit(default)
            form.addRow(_row_label(name), self.edits[key])
        for name, key, items, default in (combos or []):
            cb = _new_combo(items, default)
            setattr(self, key, cb)
            form.addRow(_row_label(name), cb)
        inner.addWidget(g)
        return form

    def _scroll_tab(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(10)
        return w, lay

    def _tab_case(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "工程信息", [
            ("项目名称", "case_name", "示例工程"),
            ("运输路段", "case_section", "—"),
            ("编制日期", "case_date",
             datetime.datetime.now().strftime("%Y-%m-%d")),
            ("编制人", "case_author", "—"),
        ])
        lay.addStretch(1)
        return w

    def _tab_cargo(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "装载货物参数", [
            ("货物质量 m1(t)", "m1_t", "200"),
            ("货物长度(m)", "cargo_L", "12"),
            ("货物宽度(m)", "cargo_W", "5"),
            ("货物高度/直径(m)", "cargo_H", "5"),
            ("货物重心高出车板 hg(m)", "hg_m", "3.0"),
        ], [("截面形状（决定 μs）", "cmb_shape",
             list(TABLE_3_2_MU_S.keys()), "圆形截面（化工反应器、油罐等）")])
        lay.addStretch(1)
        return w

    def _tab_trailer(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "承载挂车参数", [
            ("挂车质量 m2(t)", "m2_t", "40"),
            ("车板上表面离地高 d(m)", "d_m", "1.19"),
            ("挂车重心离地高 H2(m)", "H2_m", "0.83"),
            ("稳定面高 H0(m)", "H0_m", "0.30"),
            ("挂车轴数 n", "n", "12"),
            ("轴距 a(m)", "a_m", "1.5"),
            ("纵列距 b(m)", "b_m", "1.78"),
            ("允许最大轴载 Nmax(kN)", "Nmax_kN", "360"),
            ("液压缸柱塞直径 D(mm)", "D_mm", "134"),
            ("油压—支承力常数 c(kN)", "hyd_c", "5.33"),
            ("油压—支承力系数 λ(kN/MPa)", "hyd_lambda", "6.67"),
            ("无负荷时挂车最低高度(m)", "dmin_m", "1.0"),
            ("轮胎最大下沉量 s(m)", "s_tyre_m", "0.03"),
        ])
        lay.addStretch(1)
        return w

    def _tab_support(self):
        w, lay = self._scroll_tab()
        g, form = _make_form_group("编点方式")
        self.cmb_mode = _new_combo(SUPPORT_MODES, SUPPORT_MODES[0])
        self.cmb_mode.currentTextChanged.connect(self._mode_changed)
        form.addRow(_row_label("编点方式"), self.cmb_mode)
        self.edits["n1"] = _new_edit("4")
        self.edits["n2"] = _new_edit("8")
        form.addRow(_row_label("一点轴数 n1"), self.edits["n1"])
        form.addRow(_row_label("两点轴数 n2"), self.edits["n2"])
        self.chk_manual = QCheckBox("手工输入合力位置坐标(mm)")
        self.chk_manual.stateChanged.connect(self._mode_changed)
        form.addRow(_row_label(""), self.chk_manual)
        for k, dft in (("xA", "-6000"), ("yA", "0"),
                       ("xB", "3000"), ("yB", "-890"),
                       ("xC", "3000"), ("yC", "890")):
            self.edits["mp_" + k] = _new_edit(dft)
            form.addRow(_row_label(f"  {k}(mm)"), self.edits["mp_" + k])
        lay.addWidget(g)

        self._grp(lay, "重心投影坐标", [
            ("重心投影 xg(mm)", "xg_mm", "300"),
            ("重心投影 yg(mm)", "yg_mm", "0"),
        ])
        self._mode_changed()
        lay.addStretch(1)
        return w

    def _tab_tyre(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "轮胎", [
            ("单个悬架轮胎数 q", "q_tyre", "4"),
            ("轮胎负荷—下沉量斜率 Kp(mm/kN)", "Kp_mm_per_kN", "1.25"),
            ("轮胎额定荷载(kN，用于超载告警)", "tyre_rated_kN", "45"),
        ])
        g, form = _make_form_group("液压储能器")
        self.chk_acc = QCheckBox("启用液压储能器（关闭时 β2 = 0）")
        self.chk_acc.setChecked(True)
        self.chk_acc.stateChanged.connect(self._acc_changed)
        form.addRow(_row_label(""), self.chk_acc)
        for name, key, dft in (("气囊初内压 p0(MPa)", "p0_MPa", "3.0"),
                               ("储能器容积 V0(L)", "V0_L", "1.0"),
                               ("共用一个储能器的悬架数 i", "i_acc", "1")):
            self.edits[key] = _new_edit(dft)
            form.addRow(_row_label("  " + name), self.edits[key])
        lay.addWidget(g)
        self._acc_changed()
        lay.addStretch(1)
        return w

    def _tab_brake(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "制动", [
            ("车轮制动力矩 Mj(kN·m)", "Mj_kNm", "11.917"),
            ("道路附着系数 μ", "mu_road", "0.85"),
            ("车轮动力半径 r(m)", "r_m", "0.368"),
        ])
        self._grp(lay, "风载", [], [
            ("风力等级", "cmb_wind",
             [f"{k}级" for k in sorted(TABLE_3_4_WIND.keys())], "6级"),
            ("地面粗糙度类别", "cmb_terrain", list(TERRAIN_DESC.keys()), "A"),
        ])
        lay.addStretch(1)
        return w

    def _tab_env(self):
        w, lay = self._scroll_tab()
        self._grp(lay, "道路与环境", [
            ("道路纵坡 tanγ(%)", "tan_gamma_pct", "5"),
            ("道路横坡 tanα(%)", "tan_alpha_pct", "5"),
            ("装载两点压力误差 ε(%)", "eps_pct", "20"),
        ])
        self._grp(lay, "安全系数", [
            ("倾覆安全系数 k1", "k1", "2.0"),
            ("悬架超载安全系数 k2", "k2", "1.0"),
            ("车辆荷载系数 kc", "kc", "1.15"),
        ], [("ψk 中 β1 取值口径", "cmb_beta1",
             ["原书口径", "严格口径"], "原书口径"),
            ("评价边界口径", "cmb_boundary",
             ["原书口径", "严格口径"], "原书口径")])
        lay.addStretch(1)
        return w

    # ---------------- 联动 ----------------
    def _mode_changed(self, *_):
        man = self.chk_manual.isChecked()
        for k in ("xA", "yA", "xB", "yB", "xC", "yC"):
            self.edits["mp_" + k].setEnabled(man)
        self.edits["n1"].setEnabled(not man)
        self.edits["n2"].setEnabled(not man)
        self.cmb_mode.setEnabled(not man)

    def _acc_changed(self, *_):
        on = self.chk_acc.isChecked()
        for k in ("p0_MPa", "V0_L", "i_acc"):
            self.edits[k].setEnabled(on)

    # =================================================================
    # 收集参数
    # =================================================================
    def collect_params(self):
        err = []
        d = {}

        def fnum(key, name, positive=False, integer=False):
            t = self.edits[key].text().strip()
            if t == "":
                err.append(f"【{name}】为空")
                return None
            try:
                v = float(t)
            except ValueError:
                err.append(f"【{name}】不是有效数字：{t}")
                return None
            if positive and v <= 0:
                err.append(f"【{name}】必须为正数，当前 {v}")
                return None
            if integer:
                v = int(round(v))
            return v

        float_keys = [
            ("m1_t", "货物质量", True), ("cargo_L", "货物长度", True),
            ("cargo_W", "货物宽度", True), ("cargo_H", "货物高度", True),
            ("hg_m", "重心高出车板", True), ("m2_t", "挂车质量", True),
            ("d_m", "车板离地高", True), ("H2_m", "挂车重心高", True),
            ("H0_m", "稳定面高", False), ("a_m", "轴距", True),
            ("b_m", "纵列距", True), ("Nmax_kN", "允许最大轴载", True),
            ("D_mm", "液压缸直径", True), ("hyd_c", "油压常数c", False),
            ("hyd_lambda", "油压系数λ", True), ("dmin_m", "最低高度", True),
            ("s_tyre_m", "轮胎下沉量", False),
            ("q_tyre", "单悬架轮胎数", True), ("Kp_mm_per_kN", "Kp", True),
            ("tyre_rated_kN", "轮胎额定荷载", True),
            ("p0_MPa", "p0", True), ("V0_L", "V0", True), ("i_acc", "i", True),
            ("Mj_kNm", "制动力矩", True), ("mu_road", "附着系数", True),
            ("r_m", "动力半径", True),
            ("tan_gamma_pct", "纵坡", False), ("tan_alpha_pct", "横坡", False),
            ("eps_pct", "装载误差", False),
            ("k1", "k1", True), ("k2", "k2", True), ("kc", "kc", True),
            ("xg_mm", "xg", False), ("yg_mm", "yg", False),
        ]
        for key, name, pos in float_keys:
            v = fnum(key, name, pos)
            if v is None:
                return None, err
            d[key] = v

        int_keys = [("n", "挂车轴数", True), ("n1", "一点轴数", True),
                    ("n2", "两点轴数", True)]
        for key, name, pos in int_keys:
            v = fnum(key, name, pos, integer=True)
            if v is None:
                return None, err
            d[key] = v

        if self.chk_manual.isChecked():
            mp = {}
            for k in ("xA", "yA", "xB", "yB", "xC", "yC"):
                v = fnum("mp_" + k, f"编点 {k}")
                if v is None:
                    return None, err
                mp[k] = v
            d["manual_points"] = mp
        else:
            d["manual_points"] = None

        d["mode"] = self.cmb_mode.currentText()
        d["shape"] = self.cmb_shape.currentText()
        d["wind_level"] = int(self.cmb_wind.currentText().replace("级", ""))
        d["terrain"] = self.cmb_terrain.currentText()
        d["acc_on"] = self.chk_acc.isChecked()
        d["switches"] = {"beta1_mode": self.cmb_beta1.currentText(),
                         "eval_boundary": self.cmb_boundary.currentText()}
        d["case"] = {k: self.edits[k].text() for k in
                     ("case_name", "case_section", "case_date", "case_author")}
        return d, err

    # =================================================================
    def run_calc(self):
        d, err = self.collect_params()
        if d is None:
            QMessageBox.critical(self, "输入错误",
                                 "以下参数有误，请修正：\n" + "\n".join(err))
            return
        try:
            out = StabilitySolver(d).run()
        except Exception as e:
            QMessageBox.critical(self, "运行异常", str(e))
            return

        self.params, self.result = d, out
        R = out["results"]

        draw_support_plan(d, R, self.img1)
        draw_stability_3d(d, R, self.img2)
        for lab, path in ((self.img1_lab, self.img1), (self.img2_lab, self.img2)):
            pix = QPixmap(path)
            lab.setPixmap(pix.scaled(lab.size(), Qt.KeepAspectRatio,
                                     Qt.SmoothTransformation))

        ok = R["lateral_ok"]
        lvl = R["level"]
        if lvl == "不足" or not ok and lvl in ("Ⅰ1",):
            state = "ng"
        elif ok:
            state = "ok"
        else:
            state = "warn"
        self.set_status_badge(state)
        self.lbl_level.setText(f"稳定性级别：{lvl}")
        gk = R.get("gk_deg", float("nan"))
        gk_s = "—（纵向不控制）" if gk != gk else f"{gk:.2f}°"
        self.lbl_key.setText(
            f"H={R['H_mm']:.0f}mm  φ={R['phi_deg']:.2f}°  "
            f"αk1={R['ak1_deg']:.2f}°  αk2={R['ak2_deg']:.2f}°  "
            f"αk={R['ak_deg']:.2f}°  ψk={R['psik_deg']:.2f}°  "
            f"γk={gk_s}  [Fw]={R['Fw_allow_kN']:.2f}kN")

        self.render_result(out)

    def set_status_badge(self, state):
        text, bg, fg = _STATUS_STYLE.get(state, _STATUS_STYLE["none"])
        self.lbl_status.setText(text)
        self.lbl_status.setStyleSheet(
            f"QLabel {{background-color:{bg};color:{fg};border-radius:6px;"
            f"font-size:11pt;}}")

    # =================================================================
    # 结果渲染（逐段写入，margin 归零 —— 沿用基线工程方案）
    # =================================================================
    def render_result(self, out):
        R = out["results"]
        tb = self.text_result
        tb.clear()
        cur = QTextCursor(tb.document())
        fmt = QTextBlockFormat()
        fmt.setTopMargin(0)
        fmt.setBottomMargin(0)
        fmt.setLeftMargin(0)

        def block(html, indent=0):
            nonlocal cur
            f = QTextBlockFormat(fmt)
            f.setLeftMargin(indent)
            cur.insertBlock(f)
            cur.insertHtml(html)

        block("<div style='font-size:13pt;font-weight:bold;'>稳定性校核计算书</div>")
        block("<hr>")

        for w in out["warns"]:
            block(f"<div style='color:#c62828;font-size:9pt;'>⚠ {w}</div>", 6)

        blocks = {}
        order = []
        for st in out["steps"]:
            b = st.block or "其他"
            if b not in blocks:
                blocks[b] = []
                order.append(b)
            blocks[b].append(st)

        colors = {"info": "#222", "warn": "#a06000", "danger": "#c62828",
                  "ok": "#2e7d32"}
        for b in order:
            block(f"<div style='font-size:11pt;font-weight:bold;color:#1a4f8a;"
                  f"margin-top:6pt;'>【{b}】</div>")
            for st in blocks[b]:
                col = colors.get(st.level, "#222")
                head = f"[式{st.sid}] {st.title}" if st.sid and st.sid != "—" \
                    else st.title
                val = ""
                if st.value is not None:
                    val = f" = <b>{st.value}</b> {st.unit}"
                block(f"<div style='color:{col};font-size:9pt;'>{head}{val}</div>", 10)
                if st.formula:
                    block(f"<div style='color:#555;font-size:8.5pt;'>"
                          f"公式：{st.formula}</div>", 22)
                if st.substituted:
                    block(f"<div style='color:#666;font-size:8.5pt;'>"
                          f"代入：{st.substituted}</div>", 22)
                if st.note:
                    block(f"<div style='color:#8a6d00;font-size:8.5pt;'>"
                          f"注：{st.note}</div>", 22)

        # 结论
        block("<hr>")
        block(f"<div style='font-size:11pt;font-weight:bold;'>结论</div>")
        block(f"<div style='font-size:9.5pt;'>稳定性级别：<b>{R['level']}</b>　"
              f"{R['level_desc']}</div>", 10)
        for i, a in enumerate(R["level_advice"], 1):
            block(f"<div style='font-size:9pt;'>{i}. {a}</div>", 22)

        tb.moveCursor(QTextCursor.Start)

    def zoom(self, which):
        path = self.img1 if which == 1 else self.img2
        if not os.path.exists(path):
            return
        dlg = ImageViewerDialog(QPixmap(path), self)
        dlg.setWindowTitle("图纸预览（滚轮缩放 · 拖拽平移 · 双击关闭）")
        dlg.exec_()

    def save_img(self, which):
        src = self.img1 if which == 1 else self.img2
        if not os.path.exists(src):
            QMessageBox.warning(self, "提示", "请先执行校核生成图纸！")
            return
        name = "编点平面图" if which == 1 else "三维受力图"
        fn, _ = QFileDialog.getSaveFileName(
            self, f"保存{name}",
            f"{name}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png",
            "PNG图片(*.png)")
        if fn:
            with open(src, "rb") as f:
                data = f.read()
            with open(fn, "wb") as f:
                f.write(data)

    # =================================================================
    # 模型存取
    # =================================================================
    def pack_model_data(self):
        d = {"schema_version": 1}
        for k, ed in self.edits.items():
            d[k] = ed.text()
        d["mode"] = self.cmb_mode.currentText()
        d["shape"] = self.cmb_shape.currentText()
        d["wind_level"] = self.cmb_wind.currentText()
        d["terrain"] = self.cmb_terrain.currentText()
        d["manual"] = self.chk_manual.isChecked()
        d["acc_on"] = self.chk_acc.isChecked()
        d["beta1_mode"] = self.cmb_beta1.currentText()
        d["eval_boundary"] = self.cmb_boundary.currentText()
        return d

    def unpack_model_data(self, d):
        for k, ed in self.edits.items():
            if k in d:
                ed.setText(str(d[k]))
        self.cmb_mode.setCurrentText(d.get("mode", SUPPORT_MODES[0]))
        self.cmb_shape.setCurrentText(d.get("shape", list(TABLE_3_2_MU_S)[0]))
        self.cmb_wind.setCurrentText(d.get("wind_level", "6级"))
        self.cmb_terrain.setCurrentText(d.get("terrain", "A"))
        self.chk_manual.setChecked(bool(d.get("manual", False)))
        self.chk_acc.setChecked(bool(d.get("acc_on", True)))
        self.cmb_beta1.setCurrentText(d.get("beta1_mode", "原书口径"))
        self.cmb_boundary.setCurrentText(d.get("eval_boundary", "原书口径"))

    def action_new(self):
        self.text_result.clear()
        self.img1_lab.clear()
        self.img2_lab.clear()
        self.set_status_badge("none")
        self.result = None

    def action_open(self):
        fn, _ = QFileDialog.getOpenFileName(
            self, "打开模型", "", f"模型文件(*{MODEL_SUFFIX});;JSON(*.json)")
        if not fn:
            return
        try:
            self.unpack_model_data(project.load_model(fn))
        except Exception as e:
            QMessageBox.critical(self, "打开失败", str(e))

    def action_save(self):
        if getattr(self, "_cur_path", None):
            self._do_save(self._cur_path)
        else:
            self.action_saveas()

    def action_saveas(self):
        fn, _ = QFileDialog.getSaveFileName(
            self, "保存模型", "稳定性模型" + MODEL_SUFFIX,
            f"模型文件(*{MODEL_SUFFIX})")
        if fn:
            self._do_save(fn)

    def _do_save(self, fn):
        try:
            project.save_model(self.pack_model_data(), project.ensure_suffix(fn))
            self._cur_path = project.ensure_suffix(fn)
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))

    # =================================================================
    def export_word(self):
        if not self.result:
            QMessageBox.warning(self, "提示", "请先执行校核！")
            return
        pwd, ok = self._ask_pwd()
        if not ok or pwd != EXPORT_PWD:
            QMessageBox.warning(self, "口令错误", "导出口令不正确。")
            return
        fn, _ = QFileDialog.getSaveFileName(
            self, "保存计算报告",
            f"稳定性计算报告_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.docx",
            "Word文档(*.docx)")
        if not fn:
            return
        try:
            doc = build_report(self.params, self.result,
                               self.img1, self.img2)
            doc.save(fn)
            QMessageBox.information(self, "完成", f"报告已导出：\n{fn}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", str(e))

    def _ask_pwd(self):
        from PyQt5.QtWidgets import QInputDialog, QLineEdit
        return QInputDialog.getText(self, "导出口令", "请输入 Word 导出口令：",
                                    QLineEdit.Password)
