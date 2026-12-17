# -*- coding: utf-8 -*-
"""稳定性求解器（核心）。

严格落地《公路大件运输技术》第三章 式(3-1) ~ 式(3-37)。
内核一律 SI（m / kg / N / rad），入参为工程单位，出参附带工程单位显示值。
"""
import math

from config import g, DEFAULT_MU_ROAD
from .calcstep import CalcLog
from . import calibration as CAL
from . import lateral as LAT
from . import units as U
from . import tables as T
from .support import (auto_layout, MODE_3P_FRONT, MODE_3P_REAR,
                      MODE_4P, MODE_LONG)


class StabilitySolver:
    """给定工程参数，完成横向/纵向/侧风/塌点稳定性计算与评价。"""

    def __init__(self, p):
        self.p = p
        self.log = CalcLog()
        self.R = {}          # 结果字典
        self.warns = []
        if not p.get('calibration'):
            p['calibration'] = CAL.parse_calibration({})

    # =================================================================
    # 主入口
    # =================================================================
    def run(self):
        self._geometry()
        self._initial_support()
        self._loads()
        self._beta()
        self._lateral()
        self._longitudinal()
        self._wind_limit()
        self._collapse()
        self._geometric()
        self._evaluate()
        return {"results": self.R, "steps": self.log, "warns": self.warns}

    def _w(self, msg):
        if msg not in self.warns:
            self.warns.append(msg)

    # =================================================================
    # 1. 几何与重心（式3-1、3-2）
    # =================================================================
    def _geometry(self):
        p = self.p
        L = self.log

        m1 = U.t2kg(p["m1_t"])
        m2 = U.t2kg(p["m2_t"])
        self.m1, self.m2 = m1, m2
        self.m = m1 + m2
        self.mg = self.m * g

        d = p["d_m"]                       # 车板上表面离地高度
        hg = p["hg_m"]                     # 货物重心高出车板
        H1 = d + hg                        # 货物重心离地高
        H2 = p["H2_m"]                     # 挂车重心离地高
        H0 = p["H0_m"]                     # 稳定面高
        self.H1, self.H2, self.H0, self.d = H1, H2, H0, d

        Ha = (m1 * g * H1 + m2 * g * H2) / (m1 * g + m2 * g)
        H = Ha - H0
        self.Ha, self.H = Ha, H

        L.add("3-1", "车货组合重心距地面高度 Ha",
              "Ha = (m1·g·H1 + m2·g·H2) / (m1·g + m2·g)",
              f"({p['m1_t']}×9.8×{H1:.12g} + {p['m2_t']}×9.8×{H2:.12g}) / "
              f"({p['m1_t']}×9.8 + {p['m2_t']}×9.8) ≈ {Ha:.6f} m",
              round(Ha * 1000, 1), "mm", block="重心与几何")
        L.add("3-2", "组合重心距稳定面高 H",
              "H = Ha − H0",
              f"{Ha*1000:.1f} − {H0*1000:.1f}",
              round(H * 1000, 1), "mm", block="重心与几何")

        # 风载作用点（默认取重心高度，允许用户覆盖）
        Hw = p.get("Hw_m")
        if Hw is None:
            Hw = d + hg - H0
            note = "默认取货物重心高度（与例3-3 口径一致：Hw = d + hg − H0）"
        else:
            note = "用户指定"
        if Hw <= 0:
            raise ValueError('风载作用点必须高于稳定面')
        self.Hw = Hw

        # 重心投影坐标
        self.xg = U.mm2m(p.get("xg_mm", 0.0))
        self.yg = U.mm2m(p.get("yg_mm", 0.0))

        # 编点合力位置
        if p.get("manual_points"):
            mp = p["manual_points"]
            self.A = (U.mm2m(mp["xA"]), U.mm2m(mp["yA"]))
            self.B = (U.mm2m(mp["xB"]), U.mm2m(mp["yB"]))
            self.C = (U.mm2m(mp["xC"]), U.mm2m(mp["yC"]))
            L.add("2-1", "编点合力位置坐标（手工输入）",
                  "由用户输入",
                  f"A({mp['xA']:.0f}, {mp['yA']:.0f})  "
                  f"B({mp['xB']:.0f}, {mp['yB']:.0f})  "
                  f"C({mp['xC']:.0f}, {mp['yC']:.0f})  [mm]",
                  None, "", block="重心与几何")
        else:
            lay = auto_layout(p["n"], p["a_m"], p["n1"], p["n2"],
                              p["b_m"], p["mode"])
            self.A, self.B, self.C = lay["points"]["A"], lay["points"]["B"], lay["points"]["C"]
            self._layout = lay
            L.add("2-1", "编点合力位置坐标（自动布点）",
                  "合力位置 = 该回路所辖轴的质心 − 全车轴心",
                  f"A({self.A[0]*1000:.0f}, {self.A[1]*1000:.0f})  "
                  f"B({self.B[0]*1000:.0f}, {self.B[1]*1000:.0f})  "
                  f"C({self.C[0]*1000:.0f}, {self.C[1]*1000:.0f})  [mm]",
                  None, "", block="重心与几何",
                  note="算法已验证：复现例3-1/例3-3，并与式(3-34)的 n·a/3、−n·a/6 吻合")

        self.R["mg_kN"] = self.mg / 1000.0
        self.xA, self.yA = self.A
        self.xB, self.yB = self.B
        self.xC, self.yC = self.C
        self.a_m, self.b_m, self.n = p["a_m"], p["b_m"], int(p["n"])
        self.n1, self.n2 = int(p["n1"]), int(p["n2"])
        self.mode = p["mode"]

        self.R.update({"Ha_mm": Ha * 1000, "H_mm": H * 1000, "Hw_mm": Hw * 1000,
                       "xA_mm": self.xA * 1000, "yA_mm": self.yA * 1000,
                       "xB_mm": self.xB * 1000, "yB_mm": self.yB * 1000,
                       "xC_mm": self.xC * 1000, "yC_mm": self.yC * 1000,
                       "xg_mm": self.xg * 1000, "yg_mm": self.yg * 1000,
                       "mode": self.mode})

    # =================================================================
    # 2. 环境载荷：风（式3-15）、制动（式3-16、3-17）
    # =================================================================
    def _initial_support(self):
        from .plane import triangle_shares
        fractions = triangle_shares(self.A, self.B, self.C, (self.xg, self.yg))
        if min(fractions) <= 1e-9:
            reason = '支承范围外' if min(fractions) < -1e-9 else '支承边界'
            loads = '，'.join(f'{k} {v*self.mg/1000:.3f} kN' for k,v in zip('ABC',fractions))
            raise ValueError(f'组合重心位于{reason}，水平平衡所需反力 {loads}。请核对重心纵向偏移和编点，不能分级。')
        reactions = {k:v*self.mg/1000 for k,v in zip('ABC',fractions)}
        units = {k:f/(2*self.n1 if k=='A' else self.n2) for k,f in reactions.items()}
        limit = self.p['Nmax_kN']/2
        edges = {}
        for key,u,v in [('AB',self.A,self.B),('BC',self.B,self.C),('CA',self.C,self.A)]:
            distance = abs((v[0]-u[0])*(self.yg-u[1])-(v[1]-u[1])*(self.xg-u[0]))/math.dist(u,v)
            edges[key] = math.degrees(math.atan2(distance,self.H))
        edge = min(edges,key=edges.get)
        self.R.update(initial_reactions_kN=reactions, initial_unit_kN=units,
                      initial_limit_kN=limit, initial_ok=max(units.values())<=limit,
                      minimum_angle_deg=edges[edge], critical_edge=edge, edge_angles_deg=edges)
        self.log.add('3-23','水平初始支承与静载','三点力和力矩平衡，车货合计，单悬架限值取允许轴载的一半',
                     '，'.join(f'{k} 回路 {reactions[k]:.3f} kN，单悬架 {v:.3f} kN' for k,v in units.items()),
                     round(max(units.values()),3),'kN',note=f'单悬架限值 {limit:g} kN',
                     level='ok' if self.R['initial_ok'] else 'danger',block='重心与几何')
        self.log.add('—','最小几何稳定角','逐边取 arctan(重心投影到边线的距离 / H)',
                     '，'.join(f'{k} {v:.4f}°' for k,v in edges.items()),round(edges[edge],4),'°',
                     note=f'{edge} 边控制，独立于教材横向分级',block='静态几何校核')

    def _loads(self):
        p = self.p
        L = self.log

        # ---- 风载 ----
        A_area = p["cargo_L"] * p["cargo_H"]
        mu_s = T.mu_s(p["shape"])
        mu_z, h_tab, extrap = T.mu_z(p["terrain"], self.H1)
        v = T.wind_speed(p["wind_level"])
        Wk = mu_s * mu_z * v ** 2 / 1600.0          # kPa
        Fw = Wk * A_area                             # kN
        self.Fw = U.kN2N(Fw)
        self.A_area, self.mu_s, self.mu_z, self.v = A_area, mu_s, mu_z, v

        note = ""
        if extrap:
            note = f"风载作用点离地 {self.H1:.2f} m 超出表3-3 范围，按 {h_tab} m 档取值（外插）"
            self._w(note)
        L.add("3-15", "侧向风作用力 Fw",
              "Wk = μs·μz·v²/1600 ； Fw = Wk·A",
              f"{mu_s} × {mu_z} × ({v}²/1600) × {A_area:.1f}",
              round(Fw, 2), "kN", block="环境载荷",
              note=note or f"μs={mu_s}（表3-2）；μz={mu_z}（表3-3，{h_tab}m 档）；"
                           f"v={v} m/s（表3-4，{p['wind_level']}级）")
        L.add("—", "风载作用点距稳定面高 Hw", "Hw = d + hg − H0",
              f"{p['d_m']*1000:.0f} + {p['hg_m']*1000:.0f} − {self.H0*1000:.0f}",
              round(self.Hw * 1000, 1), "mm", block="环境载荷")

        # ---- 制动惯性力 ----
        W_axle = self.m / (2.0 * self.n)             # kg，一个悬架的载质量
        Mj = U.kN2N(p["Mj_kNm"])                     # kN·m -> N·m
        mu = p.get("mu_road", DEFAULT_MU_ROAD)
        r = p["r_m"]
        j_by_M = 2.0 * Mj / (W_axle * r) if W_axle * r > 0 else 0.0
        j_by_mu = mu * g
        j_max = min(j_by_M, j_by_mu)
        j_disp = round(j_max, 2)                     # 原书取两位小数
        Fj = self.m * j_disp
        self.j_max, self.Fj = j_max, Fj

        L.add("3-17", "最大制动减速度 j_max",
              "j_max = min( 2·Mj/(W·r), μ·g )",
              f"min( 2×{Mj:.0f}/({W_axle:.0f}×{r}) = {j_by_M:.4f}, "
              f"{mu}×9.8 = {j_by_mu:.2f} )",
              j_disp, "m/s²", block="环境载荷",
              note="按原书取两位小数参与后续计算")
        L.add("3-16", "制动惯性力 Fj", "Fj = m · j_max",
              f"{self.m/1000:.12g} t × {j_disp} m/s²",
              round(Fj / 1000.0, 2), "kN", block="环境载荷")
        self.R["Fj_kN"] = Fj / 1000.0
        self.R["Fw_kN"] = Fw

    # =================================================================
    # 3. 附属倾角 β0（式3-21）、β1（式3-12）、β2（式3-13、3-14）
    # =================================================================
    def _beta(self):
        p = self.p
        L = self.log
        eps = U.pct2tan(p["eps_pct"])
        b = self.b_m
        H = self.H

        beta0 = math.atan(eps * b / ((6.0 + 3.0 * eps) * H))
        self.beta0 = beta0
        L.add("3-21", "装载误差角 β0", "β0 = arctan[ ε·b / ((6 + 3ε)·H) ]",
              f"arctan[ {eps}×{b*1000:.0f} / ((6+3×{eps})×{H*1000:.0f}) ]",
              round(math.degrees(beta0), 2), "°", block="附属倾角",
              note=f"装载两点压力相对误差 ε = {p['eps_pct']}%")

    def _beta1_for(self, Rc_N, tag):
        """按支反力 Rc 计算轮胎变形倾斜角 β1（式3-12）。"""
        p = self.p
        q = p["q_tyre"]
        Kp = U.kp_mm_per_kN2SI(p["Kp_mm_per_kN"])
        b = self.b_m
        n2 = self.n2
        Tr = Rc_N / (q * n2)          # 单胎荷载（N），另一侧为 0
        rated = U.kN2N(p.get("tyre_rated_kN", 45.0))
        calibration = p.get('calibration', {})
        curve_notes = []
        if calibration.get('tyre_curve'):
            sink = CAL.tyre_sinkage_mm(Tr/1000.0, p, warn=lambda m: curve_notes.append(m))
            arg = (sink/1000.0) / b
            curve_note = '实测轮胎负荷—下沉曲线'
        else:
            sink = None
            arg = Kp * Tr / b
            curve_note = '线性 Kp'
        for message in curve_notes:
            self._w(message)
        if abs(arg)>=1:
            raise ValueError('轮胎下沉量超出倾角几何范围，请核对轮胎曲线、纵列距及荷载')
        beta1 = math.asin(arg)
        warn = ""
        if Tr > rated:
            warn = (f"单胎荷载 {Tr/1000:.1f} kN 已超过轮胎额定值 {rated/1000:.0f} kN，"
                    f"β1 按{curve_note}外推 → 结果偏危险")
            self._w(warn)
        self.log.add("3-12", f"轮胎变形引起的车体倾斜角 β1（{tag}）",
                     "β1 = arcsin[ (s(TR) − s(TL)) / b ]",
                     (f"arcsin[ ({sink:.3f} − 0) / {b*1000:.0f} ]" if curve_note.startswith('实测')
                      else f"arcsin[ {p['Kp_mm_per_kN']}×({Tr/1000:.2f} − 0) / {b*1000:.0f} ]"),
                     round(math.degrees(beta1), 2), "°",
                     block="附属倾角", note=warn or f"TR = Rc/(q·n2) = {Tr/1000:.2f} kN；{curve_note}",
                     level="danger" if warn else "info")
        return beta1

    def _beta2_for(self, Rc_N, tag):
        """按支反力 Rc 计算储能器引起的车体倾斜角 β2（式3-13、3-14）。"""
        p = self.p
        if not p.get("acc_on", False):
            self.log.add("3-13", f"储能器引起的车体倾斜角 β2（{tag}）",
                         "已关闭液压储能器", "β2 = 0", 0.0, "°",
                         block="附属倾角", note="关闭储能器，液压回路容积不可压缩")
            return 0.0

        calibration = p.get('calibration', {})
        if calibration.get('hydraulic_pressure_curve') or calibration.get('accumulator_pv_curve'):
            Q_kN = Rc_N / self.n2 / 1000.0
            notes = []
            S = CAL.suspension_displacement_mm(Q_kN, p, warn=lambda m: notes.append(m))
            for message in notes:
                self._w(message)
            arg = S / (self.b_m * 1000.0)
            if abs(arg) >= 1:
                raise ValueError('储能器实测曲线位移超过纵列距，请检查曲线及容积')
            beta2 = math.asin(arg)
            self.log.add("3-13", f"悬架液压缸位移量 S（{tag}，实测曲线）",
                         "p = p(Q)；V = V(p)；S = (V0 − V)/(i·A)（按实测曲线插值）",
                         f"Q={Q_kN:.2f} kN → S_R={S:.2f} mm，S_L=0",
                         round(S, 2), "mm", block="附属倾角",
                         note="采用实测悬架荷载—油压曲线和/或储能器 p-V 曲线")
            self.log.add("3-14", f"储能器引起的车体倾斜角 β2（{tag}）",
                         "β2 = arcsin[ (SR − SL) / b ]",
                         f"arcsin[ ({S:.2f} − 0) / {self.b_m*1000:.0f} ]",
                         round(math.degrees(beta2), 2), "°", block="附属倾角")
            return beta2

        n2 = self.n2
        Q = Rc_N / n2                       # N，C 点单悬架负荷
        Q_kN = Q / 1000.0
        c = p["hyd_c"]
        lam = p["hyd_lambda"]
        pp = (Q_kN - c) / lam               # MPa
        p0 = p["p0_MPa"]
        V0 = p["V0_L"]
        V = V0 if pp <= p0 else p0 * V0 / pp
        D = p["D_mm"]
        A_cyl = math.pi * D ** 2 / 4.0      # mm²
        i_acc = max(1, int(p["i_acc"]))
        S = (V0 - V) * 1.0e6 / (i_acc * A_cyl)   # mm
        arg = S/(self.b_m*1000)
        if abs(arg)>=1:
            raise ValueError('储能器位移超过纵列距，请检查尺寸及容积')
        beta2 = math.asin(arg)

        volume_text = f"V = {p0}×{V0}/{pp:.2f} = {V:.3f} L" if pp>p0 else f"p ≤ p0，V = V0 = {V:.3f} L"
        self.log.add("3-13", f"悬架液压缸位移量 S（{tag}）",
                     "p = (Q − c)/λ ；p > p0 时 V = p0·V0/p，否则 V = V0 ；S = (V0 − V)/(i·A)",
                     f"p = ({Q_kN:.2f} − {c})/{lam} = {pp:.2f} MPa；"
                     f"{volume_text}；"
                     f"S = ({V0}−{V:.3f})×10⁶/({i_acc}×{A_cyl:.0f})",
                     round(S, 2), "mm", block="附属倾角")
        self.log.add("3-14", f"储能器引起的车体倾斜角 β2（{tag}）",
                     "β2 = arcsin[ (SR − SL) / b ]",
                     f"arcsin[ ({S:.2f} − 0) / {self.b_m*1000:.0f} ]",
                     round(math.degrees(beta2), 2), "°", block="附属倾角")
        return beta2

    # =================================================================
    # 4. 横向稳定性（式3-22 ~ 3-31）
    # =================================================================
    def _branch_gamma(self, branch):
        """返回该分支应采用的 tanγ 与是否计入 Fj。"""
        p = self.p
        mag = abs(U.pct2tan(p["tan_gamma_pct"]))
        front_single = (self.mode == MODE_3P_FRONT)
        if branch == "overturn":
            sign = -1.0 if front_single else +1.0
            use_Fj = front_single
            why = ("一点在前：下坡对倾覆不利 → γ 取负值；计入 Fj"
                   if front_single else
                   "两点在前：上坡对倾覆不利 → γ 取正值；取 Fj = 0")
        else:
            sign = +1.0 if front_single else -1.0
            use_Fj = not front_single
            why = ("一点在前：上坡对悬架超载不利 → γ 取正值；取 Fj = 0"
                   if front_single else
                   "两点在前：下坡对悬架超载不利 → γ 取负值；计入 Fj")
        return sign * mag, use_Fj, why

    def _lateral(self):
        p = self.p
        L = self.log
        mg, H = self.mg, self.H
        xA, yA = self.xA, self.yA
        xB, yB = self.xB, self.yB
        xC, yC = self.xC, self.yC
        Fw, Hw, Fj = self.Fw, self.Hw, self.Fj
        k1 = p["k1"]
        k2 = p["k2"]
        kc = p["kc"]

        # ---------- 分支一：倾覆失稳 ----------
        tg, use_Fj, why = self._branch_gamma("overturn")
        Fj_u = Fj if use_Fj else 0.0
        den = (xA - xC)
        if abs(den) < 1e-9:
            raise ValueError("编点退化：xA − xC = 0，无法求解式(3-24)")
        Rc1 = (mg * (H * tg - self.xg + xA) - Fj_u * H) / den
        if not 0 < Rc1 < mg:
            raise ValueError('给定纵坡和制动下倾覆分支支承反力非正，已达支承边界或超出范围，不能分级')
        self.Rc1 = Rc1
        L.add("3-24", "倾覆临界状态 C 点合力 Rc",
              "Rc = [ m·g·(H·tanγ − xg + xA) − Fj·H ] / (xA − xC)",
              f"[ {mg/1000:.0f}×({H*1000:.0f}×({tg:.3f}) − {self.xg*1000:.0f} + {xA*1000:.0f})"
              f" − {Fj_u/1000:.1f}×{H*1000:.0f} ] / ({xA*1000:.0f} − ({xC*1000:.0f}))",
              round(Rc1 / 1000.0, 2), "kN", block="横向稳定性",
              note=f"{why}；tanγ = {tg:.3f}（{'计入' if use_Fj else '不计入'} Fj = {Fj_u/1000:.1f} kN）")

        beta1 = self._beta1_for(Rc1, "倾覆临界状态")
        beta2 = self._beta2_for(Rc1, "倾覆临界状态")
        self.beta1, self.beta2 = beta1, beta2

        num = Rc1 * (yC - yA) + mg * yA - Fw * Hw
        psi1 = math.atan(num / (mg * H))
        ak1 = (psi1 - self.beta0) / k1 - beta1 - beta2
        L.add("3-25", "倾覆失稳：车体等效横倾角 ψ",
              "ψ = arctan[ (Rc·(yC − yA) + m·g·yA − Fw·Hw) / (m·g·H) ]",
              f"arctan[ ({Rc1/1000:.2f}×({yC*1000:.0f}−({yA*1000:.0f})) + "
              f"{mg/1000:.0f}×{yA*1000:.0f} − {Fw/1000:.2f}×{Hw*1000:.0f}) / "
              f"({mg/1000:.0f}×{H*1000:.0f}) ]",
              round(math.degrees(psi1), 2), "°", block="横向稳定性")
        L.add("3-25", "倾覆失效允许道路横坡角 αk1",
              "αk1 = (1/k1)·(ψ − β0) − β1 − β2",
              f"(1/{k1})×({math.degrees(psi1):.2f} − {math.degrees(self.beta0):.2f}) "
              f"− {math.degrees(beta1):.2f} − {math.degrees(beta2):.2f}",
              round(math.degrees(ak1), 2), "°", block="横向稳定性")
        self.psi1, self.ak1 = psi1, ak1

        # ---------- 分支二：悬架超载失稳 ----------
        Nmax = U.kN2N(p["Nmax_kN"])
        Rc2 = self.n2 * kc * Nmax / 2.0
        self.Rc2 = Rc2
        L.add("3-27", "悬架超载：C 点允许合力 Rc",
              "Rc = n2·kc·Nmax / 2",
              f"{self.n2} × {kc} × {p['Nmax_kN']:.0f} / 2",
              round(Rc2 / 1000.0, 2), "kN", block="横向稳定性",
              note=f"荷载系数 kc = {kc}（原书 1.10~1.15）")

        tg2, use_Fj2, why2 = self._branch_gamma("overload")
        Fj_u2 = Fj if use_Fj2 else 0.0
        den2 = (xA - xB)
        if abs(den2) < 1e-9:
            raise ValueError("编点退化：xA − xB = 0，无法求解式(3-28)")
        Rb2 = (mg * (H * tg2 - self.xg + xA) - Fj_u2 * H - Rc2 * (xA - xC)) / den2
        self.Rb2 = Rb2
        L.add("3-28", "悬架超载：B 点合力 Rb",
              "Rb = [ m·g·(H·tanγ − xg + xA) − Fj·H − Rc·(xA − xC) ] / (xA − xB)",
              f"[ {mg/1000:.0f}×({H*1000:.0f}×({tg2:.3f}) − {self.xg*1000:.0f} + {xA*1000:.0f})"
              f" − {Fj_u2/1000:.1f}×{H*1000:.0f} − {Rc2/1000:.2f}×({xA*1000:.0f}−({xC*1000:.0f})) ]"
              f" / ({xA*1000:.0f} − ({xB*1000:.0f}))",
              round(Rb2 / 1000.0, 2), "kN", block="横向稳定性",
              note=f"{why2}；tanγ = {tg2:.3f}；"
                   f"{'计入' if use_Fj2 else '不计入'} Fj = {Fj_u2/1000:.1f} kN"
                   f"（原书表3-6 未注明，本系统显式列出）")

        num2 = Rb2 * (yB - yA) + Rc2 * (yC - yA) + mg * yA - Fw * Hw
        psi2 = math.atan(num2 / (mg * H))
        ak2 = (psi2 - self.beta0) / k2 - beta1 - beta2
        L.add("3-29", "悬架超载：车体等效横倾角 ψ",
              "ψ = arctan[ (Rb·(yB − yA) + Rc·(yC − yA) + m·g·yA − Fw·Hw) / (m·g·H) ]",
              f"arctan[ ({Rb2/1000:.2f}×({yB*1000:.0f}−({yA*1000:.0f})) + "
              f"{Rc2/1000:.2f}×({yC*1000:.0f}−({yA*1000:.0f})) + "
              f"{mg/1000:.0f}×{yA*1000:.0f} − {Fw/1000:.2f}×{Hw*1000:.0f}) / "
              f"({mg/1000:.0f}×{H*1000:.0f}) ]",
              round(math.degrees(psi2), 2), "°", block="横向稳定性")
        L.add("3-29", "悬架超载失效允许道路横坡角 αk2",
              "αk2 = (1/k2)·(ψ − β0) − β1 − β2",
              f"(1/{k2})×({math.degrees(psi2):.2f} − {math.degrees(self.beta0):.2f}) "
              f"− {math.degrees(beta1):.2f} − {math.degrees(beta2):.2f}",
              round(math.degrees(ak2), 2), "°", block="横向稳定性",
              note="β1、β2 沿用倾覆临界状态值（与表3-6 一致）")
        self.psi2, self.ak2 = psi2, ak2

        # ---------- 合成 ----------
        valid2 = Rb2 >= -1e-6 and mg-Rb2-Rc2 >= -1e-6
        if not valid2:
            L.add("3-29", "超载分支不适用", "检查剩余反力",
                  f"RA={((mg-Rb2-Rc2)/1000):.3f} kN，RB={Rb2/1000:.3f} kN",
                  note="存在负反力，超载角只作诊断，不参与最小值。另查纵坡边界。",level="warn",block="横向稳定性")
        ak = min(ak1, ak2) if valid2 else ak1
        main = "倾覆" if ak == ak1 else "悬架超载"
        L.add("3-30", "挂车允许横坡角 αk", "取有效分支最小值",
              f"min({math.degrees(ak1):.2f}, {math.degrees(ak2):.2f})" if valid2 else f"αk1 = {math.degrees(ak1):.2f}°",
              round(math.degrees(ak), 2), "°", block="横向稳定性",note=f"{main}控制")
        strict = p.get("switches", {}).get("beta1_mode") == "严格口径"
        generic = None
        if strict:
            generic = self._generic_lateral(Fw, Hw, Fj)
            ak1 = math.radians(generic['ak1_deg'])
            ak2 = math.radians(generic['ak2_deg'])
            ak = math.radians(generic['ak_deg'])
            beta1 = math.radians(generic['beta1_deg'])
            beta2 = math.radians(generic['beta2_deg'])
            psi1 = math.radians(generic['psi1_deg'])
            psi2 = math.radians(generic['psi2_deg'])
            main = generic['main_mode']
            valid2 = min(generic['branches']['overload']['reactions'].values()) >= -1e-6
            self.beta1, self.beta2 = beta1, beta2
            self.psi1, self.ak1, self.psi2, self.ak2 = psi1, ak1, psi2, ak2
            # Keep the visible calculation record consistent with the strict result.
            for step in L.steps:
                if step.title == '倾覆失稳允许道路横坡角 αk1':
                    step.value = round(math.degrees(ak1), 2)
                    step.substituted = f"严格口径迭代：αk1 = {math.degrees(ak1):.4f}°"
                    step.note = f"β1、β2 按允许横坡 αk1 下实际两侧反力差迭代求解；{generic['mode']}"
                elif step.title == '悬架超载失效允许道路横坡角 αk2':
                    step.value = round(math.degrees(ak2), 2)
                    step.substituted = f"严格口径迭代：αk2 = {math.degrees(ak2):.4f}°"
                    step.note = f"β1、β2 按允许横坡 αk2 下实际两侧反力差迭代求解；{generic['mode']}"
                elif step.title == '挂车允许横坡角 αk':
                    step.value = round(math.degrees(ak), 2)
                    step.note = f"{main}控制（严格口径）"
            L.add("3-25/3-29", "严格口径：β1、β2 与允许横坡联立迭代",
                  "αk = (ψcrit − β0)/k − β1(R(αk)) − β2(R(αk))；ψ = αk + β1 + β2 + β0",
                  f"倾覆分支 αk1={math.degrees(ak1):.4f}°（迭代 {generic['branches']['overturn']['iterations']} 次，残差 {generic['branches']['overturn']['residual_deg']:.2e}°）；"
                  f"超载分支 αk2={math.degrees(ak2):.4f}°（迭代 {generic['branches']['overload']['iterations']} 次，残差 {generic['branches']['overload']['residual_deg']:.2e}°）",
                  round(math.degrees(ak), 4), "°", block="横向稳定性",
                  note="β1、β2 不再取倾覆临界反力，而按允许横坡下两侧实际反力差/位移差求解。",
                  level="info")
            note = (f"严格口径：{main}控制，β1、β2 按允许横坡下实际两侧反力差迭代求解；"
                    f"β1={math.degrees(beta1):.4f}°，β2={math.degrees(beta2):.4f}°")
        else:
            note = f"原书口径，使用倾覆临界反力 {Rc1/1000:.2f} kN 下的倾角，可能高估允许横倾角"
        psik = ak + beta1 + beta2
        self.R["lateral_overload_valid"] = valid2
        self.R.update(psik_beta1_deg=math.degrees(beta1),psik_beta2_deg=math.degrees(beta2))
        L.add("3-31", "车体允许横倾角 ψk", "ψk = αk + β1 + β2",
              f"{math.degrees(ak):.6f} + {math.degrees(beta1):.6f} + {math.degrees(beta2):.6f}",
              round(math.degrees(psik), 6), "°", block="横向稳定性", note=note,
              level="info" if strict else "warn")

        # ---------- 校核 ----------
        alpha = math.atan(abs(U.pct2tan(p["tan_alpha_pct"])))
        ok = alpha <= ak
        given, allowed = math.degrees(alpha), math.degrees(ak)
        if not ok and f"{given:.2f}" == f"{allowed:.2f}":
            if given > allowed:
                comparison = f"{given!r}° > {allowed!r}°"
            else:
                comparison = f"{given:.2f}° / {allowed:.2f}°（给定角 / 允许角）"
        else:
            comparison = f"{given:.2f}° {'≤' if ok else '>'} {allowed:.2f}°"
        L.add("3-30", "道路横坡校核", "|α| ≤ αk（左右对称，按最不利幅值）",
              comparison,
              None, "", block="校核与评价",
              note="合格" if ok else "不合格：道路横坡超过允许横坡，应进行横坡校正",
              level="ok" if ok else "danger")

        self.ak, self.psik, self.alpha = ak, psik, alpha
        if generic is None:
            actual = self._actual_tilt(Fw, Hw, Fj, main)
        else:
            actual = generic['actual']
        calibration = CAL.calibration_summary(p)
        self.R.update({
            "ak1_deg": math.degrees(ak1), "ak2_deg": math.degrees(ak2),
            "ak_deg": math.degrees(ak), "psik_deg": math.degrees(psik),
            "alpha_deg": math.degrees(alpha),
            "psi1_deg": math.degrees(psi1), "psi2_deg": math.degrees(psi2),
            "beta0_deg": math.degrees(self.beta0),
            "beta1_deg": math.degrees(self.beta1), "beta2_deg": math.degrees(self.beta2),
            "Rc1_kN": Rc1 / 1000.0, "Rc2_kN": Rc2 / 1000.0, "Rb2_kN": Rb2 / 1000.0,
            "main_mode": main, "lateral_ok": ok,
            "actual_psi_deg": actual.get('psi_deg'),
            "actual_deck_tilt_deg": actual.get('deck_tilt_deg'),
            "actual_beta1_deg": actual.get('beta1_deg'),
            "actual_beta2_deg": actual.get('beta2_deg'),
            "actual_alpha_deg": actual.get('alpha_deg'),
            "actual_lateral": actual,
            "calibration": calibration,
            "beta_calibration_note": '；'.join(calibration['notes']),
            "lateral_beta_mode": '严格口径' if strict else '原书口径',
            "low_side": LAT.low_side_info(p, generic, actual),
        })
        if strict and generic is not None:
            self.R.update({
                "level": generic['level'], "level_desc": generic['level_desc'],
                "level_advice": generic['level_advice'],
                "strict_state": generic.get('strict_state'),
                "lateral_general": {k: generic[k] for k in (
                    'side', 'triangle_points_m', 'triangle_counts', 'beta0_deg',
                    'alpha_given_deg', 'main_mode', 'main_branch_key', 'mode')},
            })
            for message in generic.get('beta_warnings', []):
                self._w(message)
        if actual.get('state', '').startswith('未求得'):
            self._w(f"给定横坡下的实际车板倾角{actual['state']}")
        L.add("—", "给定横坡下的实际车板倾角",
              "ψ实际 = α + β1(α) + β2(α) + β0；β1、β2 按给定横坡下两侧实际反力差求解",
              (f"α={actual.get('alpha_deg', math.degrees(alpha)):+.3f}°，"
               f"β1={actual.get('beta1_deg', float('nan')):+.3f}°，"
               f"β2={actual.get('beta2_deg', float('nan')):+.3f}°，"
               f"β0={math.degrees(self.beta0):+.3f}°"
               if actual.get('psi_deg') is not None else actual.get('state', '未求得')),
              round(actual['psi_deg'], 4) if actual.get('psi_deg') is not None else None, "°",
              block="横向稳定性",
              note=(f"实际车板倾角（不含 β0 等效项）{actual['deck_tilt_deg']:+.4f}°；"
                    f"迭代 {actual.get('iterations','—')} 次，残差 {actual.get('residual_deg',0):.2e}°"
                    if actual.get('deck_tilt_deg') is not None else actual.get('state','')),
              level="info" if actual.get('psi_deg') is not None else "warn")

    # =================================================================
    # 通用三角形横坡分级
    # =================================================================
    def _generic_lateral(self, Fw, Hw, Fj):
        p = self.p
        points = {'A': self.A, 'B': self.B, 'C': self.C}
        counts = {'A': 2 * self.n1, 'B': self.n2, 'C': self.n2}
        right = 'C' if self.C[1] >= self.B[1] else 'B'
        left = 'B' if right == 'C' else 'C'
        side = LAT.side_from_triangle(points, counts, right, left)
        front_single = self.mode == MODE_3P_FRONT
        kc = float(p.get('kc', 1.0))
        cap = self.n2 * kc * float(p['Nmax_kN']) / 2.0 * 1000.0
        limits = {'B': cap, 'C': cap}
        beta0 = LAT.compute_beta0(p, side.b_eff_m, self.H)
        return LAT.compute_grading(
            p, points, counts, side, self.mg, self.H, self.xg, self.yg,
            Fw, Hw, Fj, beta0=beta0, front_single=front_single,
            overload_limits=limits)

    def _actual_tilt(self, Fw, Hw, Fj, main):
        p = self.p
        points = {'A': self.A, 'B': self.B, 'C': self.C}
        counts = {'A': 2 * self.n1, 'B': self.n2, 'C': self.n2}
        right = 'C' if self.C[1] >= self.B[1] else 'B'
        left = 'B' if right == 'C' else 'C'
        side = LAT.side_from_triangle(points, counts, right, left)
        # Actual road longitudinal slope and braking load for the given condition.
        gamma_tan = -float(p.get('tan_gamma_pct', 0.0)) / 100.0
        rfn = LAT.triangle_reactions_fn(points, self.mg, self.H, self.xg, self.yg,
                                        gamma_tan, Fj, Fw, Hw)
        alpha_given = math.atan(float(p.get('tan_alpha_pct', 0.0)) / 100.0)
        notes = []
        def warn(message):
            if message not in notes:
                notes.append(message)
        try:
            reactions, b1, b2, total, iterations, residual = LAT.solve_actual_state(
                alpha_given, rfn, lambda r: LAT.beta_from_reactions(r, side, p, warn=warn),
                self.beta0)
            return {
                'alpha_deg': math.degrees(alpha_given),
                'beta1_deg': math.degrees(b1), 'beta2_deg': math.degrees(b2),
                'psi_deg': math.degrees(total), 'deck_tilt_deg': math.degrees(total - self.beta0),
                'reactions_kN': {key: value / 1000.0 for key, value in reactions.items()},
                'iterations': iterations, 'residual_deg': math.degrees(residual),
                'notes': notes, 'state': '已按给定横坡迭代求解',
            }
        except ValueError as exc:
            return {'alpha_deg': math.degrees(alpha_given), 'state': f'未求得：{exc}'}

    def _beta1_quiet(self, Rc_N):
        p = self.p
        Tr_kN = Rc_N / (self.p["q_tyre"] * self.n2) / 1000.0
        curve = (p.get('calibration') or {}).get('tyre_curve')
        if curve:
            sink = CAL.tyre_sinkage_mm(Tr_kN, p)
            arg = (sink / 1000.0) / self.b_m
        else:
            Kp = U.kp_mm_per_kN2SI(p["Kp_mm_per_kN"])
            arg = Kp * (Tr_kN * 1000.0) / self.b_m
        if abs(arg)>=1:
            raise ValueError('轮胎变形角超出几何范围')
        return math.asin(arg)

    def _beta2_quiet(self, Rc_N):
        p = self.p
        if not p.get("acc_on", False):
            return 0.0
        curve_info = p.get('calibration') or {}
        if curve_info.get('hydraulic_pressure_curve') or curve_info.get('accumulator_pv_curve'):
            S = CAL.suspension_displacement_mm(Rc_N / self.n2 / 1000.0, p)
            if abs(S) >= self.b_m * 1000.0:
                raise ValueError('储能器位移超出几何范围')
            return math.asin(S / (self.b_m * 1000.0))
        Q_kN = Rc_N / self.n2 / 1000.0
        pp = (Q_kN - p["hyd_c"]) / p["hyd_lambda"]
        p0, V0 = p["p0_MPa"], p["V0_L"]
        V = V0 if pp <= p0 else p0 * V0 / pp
        A_cyl = math.pi * p["D_mm"] ** 2 / 4.0
        S = (V0 - V) * 1.0e6 / (max(1, int(p["i_acc"])) * A_cyl)
        if abs(S)>=self.b_m*1000:
            raise ValueError('储能器位移超出几何范围')
        return math.asin(S / (self.b_m * 1000.0))

    # =================================================================
    # 5. 纵向稳定性（式3-36、3-37）
    # =================================================================
    def _longitudinal(self):
        p = self.p
        L = self.log
        mg, H = self.mg, self.H
        xA, xB, xC = self.xA, self.xB, self.xC
        yB, yC = self.yB, self.yC
        k1, k2 = p["k1"], p["k2"]
        Fj = self.Fj

        den = (yC - yB)
        if abs(den) < 1e-9:
            raise ValueError("编点退化：yC − yB = 0")

        # ---- 倾覆分支：RA = 0 ----
        Rc_1 = mg * yB / (yB - yC)
        Rb_1 = mg - Rc_1
        valid1 = (Rc_1 >= -1e-6) and (Rb_1 >= -1e-6)
        t1 = (yB * xC - yC * xB) / (den * H) + self.xg / H + Fj / mg
        gk1 = math.atan(t1) / k1
        L.add("3-36", "纵向倾覆失稳允许道路纵坡 γk1",
              "γk1 = (1/k1)·arctan[ (yB·xC − yC·xB)/((yC−yB)·H) + xg/H + Fj/(m·g) ]",
              f"(1/{k1})·arctan[ {t1:.4f} ]",
              round(math.degrees(gk1), 2), "°", block="纵向稳定性",
              note=(f"对应坡度 {U.tan2pct(math.tan(gk1)):.2f}%；"
                    f"校核支反力 RB = {Rb_1/1000:.1f} kN、RC = {Rc_1/1000:.1f} kN"
                    if valid1 else
                    f"本工况下支反力出现负值（RB={Rb_1/1000:.1f} kN、"
                    f"RC={Rc_1/1000:.1f} kN），该失效形式不成立，结果不参与取值"),
              level="info" if valid1 else "warn")

        # ---- 超载分支：Rc = n2·kc·Nmax/2 ----
        Rc2 = self.Rc2
        Rb2 = -Rc2 * yC / yB if abs(yB) > 1e-9 else 0.0
        Ra2 = mg - Rb2 - Rc2
        valid2 = (Rb2 >= -1e-6) and (Ra2 >= -1e-6)
        t2 = (Rc2 / mg) * (yB * (xA - xC) - yC * (xA - xB)) / (yB * H) \
            - (xA - self.xg) / H + Fj / mg
        gk2 = math.atan(t2) / k2
        L.add("3-37", "纵向悬架超载失稳允许道路纵坡 γk2",
              "γk2 = (1/k2)·arctan[ (Rc/(m·g))·(yB·(xA−xC) − yC·(xA−xB))/(yB·H) "
              "− (xA−xg)/H + Fj/(m·g) ]",
              f"(1/{k2})·arctan[ {t2:.4f} ]",
              round(math.degrees(gk2), 2), "°", block="纵向稳定性",
              note=(f"对应坡度 {U.tan2pct(math.tan(gk2)):.2f}%；"
                    f"校核支反力 RA = {Ra2/1000:.1f} kN、RB = {Rb2/1000:.1f} kN"
                    if valid2 else
                    f"本工况下由 RC = {Rc2/1000:.1f} kN 反解出的 "
                    f"RA = {Ra2/1000:.1f} kN < 0，横向无法平衡，该失效形式不成立，"
                    f"结果不参与取值"),
              level="info" if valid2 else "warn")

        # The textbook branches refer to the BC side only. Compute both edges
        # for positive uphill grade using x_eff = xg + H*(Fj/mg - tan(gamma)).
        left,right = sorted((xA,xB))
        a_max = self.n1*p['kc']*p['Nmax_kN']*1000/mg
        bc_max = 2*Rc2/mg
        if a_max+bc_max < 1:
            self._w("总荷载超过两组允许合力之和，纵坡没有可行区间")
        def allowed(side, brake):
            # side: -1 toward rear (uphill), +1 toward front (downhill)
            start = self.xg + H*brake/mg
            edge = right if side==1 else left
            other = left if side==1 else right
            cap = a_max if edge==xA else bc_max
            limits = [(math.atan(side*(edge-start)/H)/k1, "倾覆")]
            if cap<1:
                bound = other+(edge-other)*cap
                limits.append((math.atan(side*(bound-start)/H)/k2,"A组超载" if edge==xA else "BC组超载"))
            value,mode = min(limits)
            return math.degrees(value),mode
        up,up_mode = allowed(-1,0.)
        down,down_mode = allowed(1,Fj)
        demand = math.degrees(math.atan(abs(p["tan_gamma_pct"])/100))
        self.gk = math.radians(min(up,down))
        ok = demand <= min(up,down) and min(up,down)>0 and a_max+bc_max>=1
        self.R.update(gk_deg=min(up,down),uphill_deg=up,downhill_deg=down,
                      gamma_deg=demand,longitudinal_ok=ok)
        L.add("3-23","双向纵坡校核","X = xg + H·(Fj/mg − tanγ)，倾覆及组载临界角分别除以 k1、k2",
              f"上坡无制动 {up:.4f}°（{up_mode}），下坡制动 {down:.4f}°（{down_mode}），给定幅值 {demand:.4f}°",
              round(min(up,down),4),"°",block="纵向稳定性",
              note="两端分别取不利制动状态。非正边界表示水平已无余量。" + ("满足" if ok else "不满足"),
              level="ok" if ok else "danger")

        self.gk1, self.gk2 = gk1, gk2
        self.R.update({"gk1_deg": math.degrees(gk1), "gk2_deg": math.degrees(gk2),
                       "gk1_valid": valid1, "gk2_valid": valid2})

    # =================================================================
    # 6. 极限侧风校核（式3-35）
    # =================================================================
    def _wind_limit(self):
        p = self.p
        L = self.log
        mg, H = self.mg, self.H
        xA, xC, yC = self.xA, self.xC, self.yC
        den = (xA - xC)
        if abs(den) < 1e-9:
            return
        # Keep both textbook and equilibrium readings visible until the source discrepancy is resolved.
        textbook = mg * (self.xg + xA) / den
        equilibrium = mg * (xA - self.xg) / den
        Rc = equilibrium
        b1 = self._beta1_quiet(Rc)
        b2 = self._beta2_quiet(Rc)
        inner = math.atan(abs(U.pct2tan(p["tan_alpha_pct"]))) + b1 + b2 + self.beta0
        if inner >= math.pi/2:
            raise ValueError("横坡与倾角合计超出停车侧风模型范围")
        Fw_crit = (Rc * yC - mg * H * math.tan(inner)) / self.Hw
        if 0 < textbook < mg:
            old_angle = math.atan(abs(U.pct2tan(p["tan_alpha_pct"]))) + self._beta1_quiet(textbook) + self._beta2_quiet(textbook) + self.beta0
            if old_angle >= math.pi/2:
                raise ValueError("横坡与倾角合计超出停车侧风模型范围")
            legacy = (textbook*yC - mg*H*math.tan(old_angle))/self.Hw
            self.R["wind_textbook_kN"] = legacy/1000/p["k1"]
            if legacy < Fw_crit:
                Rc,Fw_crit = textbook,legacy
        self.R["wind_balance_kN"] = (equilibrium*yC - mg*H*math.tan(inner))/self.Hw/1000/p["k1"]
        allow = Fw_crit / p["k1"]
        L.add("3-35", "失稳临界风力 Fw（停车抗风）",
              "Rc = m·g·(xA ± xg)/(xA − xC)，对照式 3-23 与停车原式，取有效较小风力；"
              "Fw = [ Rc·yC − m·g·H·tan(|α| + β1 + β2 + β0) ] / Hw",
              f"Rc = {Rc/1000:.2f} kN",
              round(Fw_crit / 1000.0, 2), "kN", block="极限侧风")
        L.add("—", "允许风力 [Fw]", "[Fw] = Fw / k1",
              f"{Fw_crit/1000:.2f} / {p['k1']}",
              round(allow / 1000.0, 2), "kN", block="极限侧风",
              note=f"实际风力 {self.Fw/1000:.2f} kN "
                   f"{'≤' if self.Fw <= allow else '>'} 允许值 → "
                   f"{'满足' if self.Fw <= allow else '不满足'}")
        self.Fw_crit, self.Fw_allow = Fw_crit, allow
        self.R.update({"Fw_crit_kN": Fw_crit / 1000.0,
                       "Fw_allow_kN": allow / 1000.0,
                       "wind_ok": self.Fw <= allow})

    # =================================================================
    # 7. 塌点稳定性
    # =================================================================
    def _collapse(self):
        p = self.p
        L = self.log
        n, a, b = self.n, self.a_m, self.b_m
        xbar = (n - 1) * a / 2.0
        # Mirror into a local frame with A at the positive end. D is on the C circuit.
        direction = 1 if self.xA > self.xB else -1
        xD, yD = -xbar, b / 2.0
        xA, yA = direction*self.xA, self.yA
        xB, yB = direction*self.xB, self.yB
        self.R['collapse_axle'] = n if direction>0 else 1

        AB = math.hypot(xA - xB, yA - yB)
        BD = math.hypot(xB - xD, yB - yD)
        AD = math.hypot(xA - xD, yA - yD)
        cosv = (AB ** 2 + AD ** 2 - BD ** 2) / (2 * AB * AD) if AB * AD > 0 else 1.0
        cosv = max(-1.0, min(1.0, cosv))
        nu = math.acos(cosv)
        ED = AD * math.sin(nu)
        HD = p["d_m"] - p["dmin_m"] + p["s_tyre_m"]
        if ED <= 1e-9:
            raise ValueError("塌点校核的支承几何退化，请检查编点坐标")
        if HD <= 0:
            raise ValueError("塌点下沉量必须大于零，请检查车板高度、最低高度和轮胎下沉量")
        if HD > ED:
            raise ValueError("塌点下沉量超过几何允许范围，请检查车板高度、最低高度和编点参数")
        arg = HD / ED
        theta = math.asin(arg)

        AM = xA - direction*self.xg
        angBAM = math.atan(b / (2.0 * (xA - xB))) if abs(xA - xB) > 1e-9 else 0.0
        AF = AM * math.cos(angBAM)
        FM = AF * math.tan(angBAM)
        FE = AF * math.tan(nu)
        ME = FE - FM
        Hp = ME / math.tan(theta) if abs(math.tan(theta)) > 1e-12 else float("inf")

        L.add("—", "塌点后车体最大倾斜角 θ",
              "ν = arccos[(AB²+AD²−BD²)/(2·AB·AD)]；ED = AD·sinν；θ = arcsin(HD/ED)",
              f"按 C 回路外端第 {self.R['collapse_axle']} 轴右侧等间隙限位，局部坐标朝 A 为正。HD = {p['d_m']*1000:.0f} − {p['dmin_m']*1000:.0f} + {p['s_tyre_m']*1000:.0f}"
              f" = {HD*1000:.0f} mm",
              round(math.degrees(theta), 2), "°", block="塌点稳定性")
        L.add("—", "临界重心高度 Hp", "ME = FE − FM ；Hp = ME / tanθ",
              f"AM = {AM*1000:.0f}；∠BAM = {math.degrees(angBAM):.2f}°；"
              f"FE = {FE*1000:.0f}；FM = {FM*1000:.0f}；ME = {ME*1000:.0f} mm",
              round(Hp * 1000, 1), "mm", block="塌点稳定性")
        ok = self.H < Hp
        L.add("—", "塌点稳定性校核", "H < Hp",
              f"{self.H*1000:.1f} mm {'<' if ok else '≥'} {Hp*1000:.1f} mm",
              None, "", block="塌点稳定性",
              note="满足" if ok else "不满足：塌点后存在倾翻风险",
              level="ok" if ok else "danger")
        self.theta, self.Hp, self.ME_collapse = theta, Hp, ME
        self.R.update({"theta_deg": math.degrees(theta), "Hp_mm": Hp * 1000,
                       "collapse_ok": ok})

    # =================================================================
    # 8. 静态几何稳定角（式3-3、3-4、3-8）
    # =================================================================
    def _geometric(self):
        p = self.p
        L = self.log
        H = self.H
        if self.mode in (MODE_3P_FRONT, MODE_3P_REAR) or p.get("manual_points"):
            den = (self.xA - self.xC)
            ME = (self.xA - self.xg) * self.yC / den if abs(den) > 1e-9 else 0.0
            src = "式(3-3) 三点支承：ME = (xA − xg)·yC/(xA − xC)"
        elif self.mode == MODE_4P:
            ME = self.b_m / 2.0
            src = "式(3-4) 四点支承：ME = b/2"
        else:
            ME = p.get("UV_m", self.b_m) / 2.0
            src = "式(3-7) 长货车组：ME = UV/2"
        phi = math.atan(ME / H) if H > 0 else 0.0
        self.ME, self.phi = ME, phi
        L.add("3-3", "静态几何：稳定线长度 ME 与稳定角 φ", src + "；φ = arctan(ME/H)",
              f"ME = {ME*1000:.1f} mm；H = {H*1000:.1f} mm",
              round(math.degrees(phi), 2), "°", block="静态几何校核")
        self.R.update({"ME_mm": ME * 1000, "phi_deg": math.degrees(phi),
                       "tan_phi_pct": U.tan2pct(math.tan(phi))})

    # =================================================================
    # 9. 稳定性评价（表3-5）
    # =================================================================
    def _evaluate(self):
        from .evaluate import evaluate
        res = evaluate(self.R["ak_deg"], self.R["psik_deg"],
                       self.p.get("switches", {}).get("eval_boundary", "原书口径"))
        self.R["level"] = res["level"]
        self.R["level_advice"] = ["请核对各分项校核、现场资料和计算假设后复核方案。"]
        name = {"Ⅰ1":"精细横坡校正","Ⅰ2":"一般横坡校正","Ⅰ3":"平原道路横向稳定性",
                "Ⅰ4":"山区道路横向稳定性","不足":"低于教材分级下限"}[res["level"]]
        self.R["level_desc"] = f"{name} · 教材横向指标，须同时复核其他工况。"
        self.log.add("表3-5", "稳定性评价",
                     "按 αk、ψk 与表3-5 基准值判定级别",
                     f"αk = {self.R['ak_deg']:.2f}°；ψk = {self.R['psik_deg']:.2f}°",
                     None, "", block="校核与评价",
                     note=self.R["level_desc"],
                     level="danger" if res["level"] == "不足" else "warn"
                     if res["level"].startswith("Ⅰ1") else "ok")
