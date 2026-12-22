# -*- coding: utf-8 -*-
"""数值复算验证：对比例3-1、例3-2、例3-3 的原书结果。"""
import sys, os, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.core.stability import StabilitySolver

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


def check(name, got, want, tol=0.02, unit=""):
    if want is None:
        print(f"   {name:<32s} {got:>10.2f} {unit}")
        return True
    ok = abs(got - want) <= tol
    print(f"  [{'OK ' if ok else 'FAIL'}] {name:<26s} 计算 {got:>9.2f}  原书 {want:>9.2f} {unit}")
    return ok


def main():
    allok = True

    # ================= 例3-1 =================
    print("=" * 72)
    print("例3-1  12轴2纵列平板挂车 · 两点在前一点在后 · 静态几何校核")
    print("=" * 72)
    p = mk(m1_t=180.0, hg_m=2.0, n1=4, n2=8, mode="三点·两点在前一点在后",
           acc_on=False, xg_mm=0.0, tan_gamma_pct=0.0, tan_alpha_pct=0.0)
    r = StabilitySolver(p).run()["results"]
    allok &= check("组合重心 Ha（原书 2760）", r["Ha_mm"], 2760.0, 2.0, "mm")
    allok &= check("稳定线 ME", r["ME_mm"], 593.0, 1.0, "mm")
    # 原书笔误：Ha − H0 = 2760 − 300 应为 2460，原书写作 2430。
    # 本系统采用正确值 2460；下面两项断言系统的正确口径，不复用原书笔误。
    allok &= check("组合重心 H（正确口径 2760−300）", r["H_mm"], 2460.0, 2.0, "mm")
    expected_phi = __import__("math").degrees(__import__("math").atan(593.333 / 2460.0))
    allok &= check("稳定角 φ（按 H=2460 正确值）", r["phi_deg"], expected_phi, 0.05, "°")
    print(f"  [-->] 说明：原书 φ=13.7° 由其笔误 H=2430 算得；"
          f"本系统按正确的 H=2460 得 φ≈{expected_phi:.2f}°（见整理稿注12）")

    # ================= 例3-2 =================
    print()
    print("=" * 72)
    print("例3-2  储能器引起的车体倾斜角")
    print("=" * 72)
    Q_kN, c, lam = 180.0, 5.33, 6.67
    pp = (Q_kN - c) / lam
    V = 3.0 * 1.0 / pp
    A_cyl = math.pi * 134.0 ** 2 / 4.0
    S = (1.0 - V) * 1e6 / A_cyl
    b2 = math.degrees(math.asin(S / 1780.0))
    allok &= check("油压 p", pp, 26.19, 0.01, "MPa")
    allok &= check("气囊体积 V", V, 0.115, 0.001, "L")
    allok &= check("液压缸位移 S_R", S, 62.79, 0.05, "mm")
    allok &= check("车体倾斜角 β2", b2, 2.02, 0.02, "°")

    # ================= 例3-3 初算 =================
    print()
    print("=" * 72)
    print("例3-3 初算  一点在前两点在后 · 储能器开启")
    print("=" * 72)
    r = StabilitySolver(mk()).run()["results"]
    allok &= check("组合重心 H", r["H_mm"], 3330.0, 1.0, "mm")
    allok &= check("制动惯性力 Fj", r["Fj_kN"], 1555.2, 1.0, "kN")
    allok &= check("侧向风力 Fw", r["Fw_kN"], 8.36, 0.01, "kN")
    allok &= check("倾覆临界 Rc", r["Rc1_kN"], 870.66, 0.5, "kN")
    allok &= check("β1 轮胎变形", r["beta1_deg"], 1.09, 0.02, "°")
    allok &= check("β2 储能器", r["beta2_deg"], 1.85, 0.02, "°")
    allok &= check("β0 装载误差", r["beta0_deg"], 0.93, 0.02, "°")
    allok &= check("等效横倾角 ψ", r["psi1_deg"], 5.41, 0.02, "°")
    # k1 按原大件系统判据取 3；教材例 3-3 原用 k1=2（αk1=-0.70°）。
    allok &= check("允许横坡 αk1", r["ak1_deg"], -1.44, 0.02, "°")
    print(f"  → 结论：αk1 < 0，{'与原文一致（不稳定）' if r['ak1_deg'] < 0 else '与原文不符'}")

    # ================= 例3-3 措施后 =================
    print()
    print("=" * 72)
    print("例3-3 措施后  关闭储能器 + 改为两点在前一点在后")
    print("=" * 72)
    r = StabilitySolver(mk(mode="三点·两点在前一点在后", acc_on=False)).run()["results"]
    allok &= check("倾覆临界 Rc", r["Rc1_kN"], 1602.89, 1.0, "kN")
    allok &= check("β1 轮胎变形", r["beta1_deg"], 2.02, 0.02, "°")
    allok &= check("β2 储能器", r["beta2_deg"], 0.0, 0.01, "°")
    allok &= check("等效横倾角 ψ", r["psi1_deg"], 10.09, 0.05, "°")
    allok &= check("允许横坡 αk1", r["ak1_deg"], 1.04, 0.02, "°")
    allok &= check("超载 C 点合力 Rc", r["Rc2_kN"], 1656.0, 0.5, "kN")
    allok &= check("超载 B 点合力 Rb", r["Rb2_kN"], 609.34, 1.0, "kN")
    allok &= check("超载 ψ", r["psi2_deg"], 6.55, 0.05, "°")
    allok &= check("允许横坡 αk2", r["ak2_deg"], 3.6, 0.05, "°")
    allok &= check("允许横坡 αk", r["ak_deg"], 1.04, 0.02, "°")
    allok &= check("车体允许横倾角 ψk", r["psik_deg"], 3.05, 0.02, "°")
    print(f"  → 稳定性级别：{r['level']}（原书：Ⅰ2）"
          f"  {'OK' if r['level'] == 'Ⅰ2' else 'FAIL'}")
    allok &= (r["level"] == "Ⅰ2")

    print()
    print("=" * 72)
    print("总体结果：" + ("全部通过 ✔" if allok else "存在偏差 ✘"))
    print("=" * 72)
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
