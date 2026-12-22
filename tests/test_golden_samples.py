"""Golden-sample regression against the textbook worked examples.

倾覆安全系数 k1 按原大件系统判据 [n]=3 取值（教材例 3-3 原用 k1=2），
因此 αk1、αk、ψk 与教材印刷值不同，其余中间量仍与教材一致。

这些数值来自《公路大件运输技术》第三、四章例题，是参考项目"大件系统"
要求的"黄金样本回归"做法：把典型工况（含边界、超限、临界）固化为带
数值断言的基线，任何算法改动都必须在此通过，防止"新算法更先进但不被认可"。

容差按工程量级设定：力 0.5~1 kN、角度 0.02~0.05°、长度 1 mm。
与 verify.py 的区别：verify.py 是交互式复算脚本（含原书笔误说明），
本文件是可被 unittest/CI 直接执行的回归断言。
"""
import math
import unittest

from app.core.stability import StabilitySolver
from app.core.beam import calculate_beam

BASE = {
    "m1_t": 200.0, "m2_t": 40.0,
    "cargo_L": 12.0, "cargo_W": 5.0, "cargo_H": 5.0,
    "hg_m": 3.0,
    "d_m": 1.19, "H2_m": 0.83, "H0_m": 0.30,
    "n": 12, "a_m": 1.5, "b_m": 1.78,
    "n1": 4, "n2": 8,
    "Nmax_kN": 360.0,
    "q_tyre": 4, "Kp_mm_per_kN": 1.25, "tyre_rated_kN": 45.0,
    "acc_on": True, "p0_MPa": 3.0, "V0_L": 1.0, "i_acc": 1, "D_mm": 134.0,
    "hyd_c": 5.33, "hyd_lambda": 6.67,
    "Mj_kNm": 11.917, "mu_road": 0.85, "r_m": 0.368,
    "tan_gamma_pct": 5.0, "tan_alpha_pct": 5.0,
    "wind_level": 6, "terrain": "A", "shape": "圆形截面（化工反应器、油罐等）",
    "eps_pct": 20.0, "k1": 3.0, "k2": 1.0, "kc": 1.15,
    "xg_mm": 300.0, "yg_mm": 0.0,
    "dmin_m": 1.0, "s_tyre_m": 0.03,
    "mode": "三点·一点在前两点在后",
    "manual_points": None,
    "switches": {"beta1_mode": "原书口径", "eval_boundary": "原书口径"},
}


def mk(**kw):
    d = dict(BASE)
    d.update(kw)
    return d


class GoldenSampleTests(unittest.TestCase):
    def assertClose(self, got, want, tol, name):
        self.assertAlmostEqual(got, want, delta=tol,
                               msg=f'{name}: 期望 {want}±{tol}，实际 {got}')

    def test_example_3_1_geometry(self):
        """例3-1：两点在前一点在后，静态几何校核。"""
        p = mk(m1_t=180.0, hg_m=2.0, n1=4, n2=8,
               mode="三点·两点在前一点在后", acc_on=False,
               xg_mm=0.0, tan_gamma_pct=0.0, tan_alpha_pct=0.0)
        r = StabilitySolver(p).run()["results"]
        self.assertClose(r["Ha_mm"], 2760.0, 2.0, "组合重心 Ha")
        self.assertClose(r["ME_mm"], 593.0, 1.0, "稳定线 ME")
        # 原书笔误：Ha−H0 应为 2760−300=2460，原书写作 2430（见整理稿注12）
        # 断言系统采用正确值 2460，而非复现原书笔误。
        self.assertClose(r["H_mm"], 2460.0, 2.0, "组合重心 H（正确口径）")

    def test_example_3_2_accumulator(self):
        """例3-2：储能器引起的车体倾斜角（独立静力公式链）。"""
        Q_kN, c, lam = 180.0, 5.33, 6.67
        pp = (Q_kN - c) / lam
        V = 3.0 * 1.0 / pp
        A_cyl = math.pi * 134.0 ** 2 / 4.0
        S = (1.0 - V) * 1e6 / A_cyl
        b2 = math.degrees(math.asin(S / 1780.0))
        self.assertClose(pp, 26.19, 0.01, "油压 p")
        self.assertClose(V, 0.115, 0.001, "气囊体积 V")
        self.assertClose(S, 62.79, 0.05, "液压缸位移 S_R")
        self.assertClose(b2, 2.02, 0.02, "车体倾斜角 β2")

    def test_example_3_3_initial(self):
        """例3-3 初算：一点在前，储能器开启，αk1<0 判不稳定。"""
        r = StabilitySolver(mk()).run()["results"]
        self.assertClose(r["H_mm"], 3330.0, 1.0, "组合重心 H")
        self.assertClose(r["Fj_kN"], 1555.2, 1.0, "制动惯性力 Fj")
        self.assertClose(r["Fw_kN"], 8.36, 0.01, "侧向风力 Fw")
        self.assertClose(r["Rc1_kN"], 870.66, 0.5, "倾覆临界 Rc")
        self.assertClose(r["beta1_deg"], 1.09, 0.02, "β1 轮胎变形")
        self.assertClose(r["beta2_deg"], 1.85, 0.02, "β2 储能器")
        self.assertClose(r["beta0_deg"], 0.93, 0.02, "β0 装载误差")
        self.assertClose(r["psi1_deg"], 5.41, 0.02, "等效横倾角 ψ")
        self.assertClose(r["ak1_deg"], -1.4408, 0.02, "允许横坡 αk1（k1=3）")
        self.assertLess(r["ak1_deg"], 0, "初算应判不稳定")

    def test_example_3_3_after_measures(self):
        """例3-3 措施后：两点在前 + 关储能器，判 Ⅰ2 级。"""
        r = StabilitySolver(mk(mode="三点·两点在前一点在后", acc_on=False)).run()["results"]
        self.assertClose(r["Rc1_kN"], 1602.89, 1.0, "倾覆临界 Rc")
        self.assertClose(r["beta1_deg"], 2.02, 0.02, "β1 轮胎变形")
        self.assertClose(r["beta2_deg"], 0.0, 0.01, "β2 储能器")
        self.assertClose(r["psi1_deg"], 10.09, 0.05, "等效横倾角 ψ")
        self.assertClose(r["ak1_deg"], 1.039, 0.02, "允许横坡 αk1（k1=3）")
        self.assertClose(r["Rc2_kN"], 1656.0, 0.5, "超载 C 点合力 Rc")
        self.assertClose(r["Rb2_kN"], 609.34, 1.0, "超载 B 点合力 Rb")
        self.assertClose(r["psi2_deg"], 6.55, 0.05, "超载 ψ")
        self.assertClose(r["ak2_deg"], 3.6, 0.05, "允许横坡 αk2")
        self.assertClose(r["ak_deg"], 1.039, 0.02, "允许横坡 αk（k1=3）")
        self.assertClose(r["psik_deg"], 3.0548, 0.02, "车体允许横倾角 ψk（k1=3）")
        self.assertEqual(r["level"], "Ⅰ2")

    def test_beam_symmetric_analytical(self):
        """挂车受力变形：对称算例解析解，固化为回归基线。"""
        from app.core.calcstep import CalcLog
        from app.core.support import MODE_3P_FRONT
        p = dict(n=2, a_m=1.5, n1=1, n2=1, m1_t=200,
                 mode=MODE_3P_FRONT, manual_points=None)
        model = dict(beam_front_m=0, beam_rear_m=3, beam_cargo_xg_mm=0,
                     beam_e_mpa=200000, beam_i_mm4=10_000_000_000)
        b = calculate_beam(p, model, CalcLog())
        self.assertClose(b["front_force_kN"], 980, 1e-6, "前端合力")
        for load in b["axle_loads_kN"]:
            self.assertClose(load, 980, 1e-6, "轴载")
        self.assertClose(b["negative_moment_kNm"], -735, 1e-6, "负弯矩")
        self.assertClose(b["shear_kN"], 490, 1e-6, "剪力")
        self.assertClose(abs(b["deflection_mm"]), 0.275625, 1e-6, "挠度")
        self.assertClose(b["deflection_position_m"], 1.5, 1e-6, "挠度位置")


if __name__ == "__main__":
    unittest.main()
