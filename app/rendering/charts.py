# -*- coding: utf-8 -*-
"""稳定性检测系统的两张工程图。

图1 编点平面图：挂车俯视轮廓 + 悬架按液压回路着色 + 支承三角形 +
                重心投影 + 稳定线 + 方位标注 + 图例
图2 三维受力示意图：支承平面 + 重心铅垂线(Q-G-M) + 风力 + 制动力 + XYZ 轴标

沿用基线工程的 Matplotlib/Agg 骨架与中文字体设置，不重写公共部分。
"""
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Polygon as MplPolygon

from config import CHART_DPI, EXPORT_DPI, g
from ..drawing_catalog import DRAWINGS_BY_KIND
from ..core.suspension_rating import hydraulic_ratings, suspension_rating
from ..core.support import suspension_markers, GROUP_COLOR, GROUP_LABEL, GROUP_MARKER, \
    MODE_3P_FRONT, MODE_3P_REAR, MODE_4P, MODE_LONG

plt.rcParams["font.sans-serif"] = ["SimHei", "Microsoft YaHei", "SimSun"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["font.size"] = 8

DIR_COLOR = "#c0392b"     # 方位字颜色（红）
EDGE_COLOR = "#222222"


def _hide_axis(ax):
    ax.tick_params(length=0, labelleft=False, labelbottom=False,
                   labelright=False, labeltop=False)
    for s in ax.spines.values():
        s.set_visible(False)


def _fig(dpi=CHART_DPI):
    fig, ax = plt.subplots(figsize=(9.5, 6.4), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.set_aspect("equal", adjustable="datalim")
    return fig, ax


def _save(fig, path, dpi=CHART_DPI):
    fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


# =====================================================================
# 图1：编点平面图（俯视）
#   水平方向：−x（前在左、后在右）   垂直方向：+y（右在上、左在下）
# =====================================================================
def draw_support_plan(p, R, save_path="support_plan.png", dpi=CHART_DPI):
    """p: 参数字典；R: solver 结果字典。"""
    fig, ax = _fig(dpi)
    _hide_axis(ax)

    b = p["b_m"] * 1000.0          # mm，纵列距
    n, a = int(p["n"]), p["a_m"] * 1000.0
    span = (n - 1) * a
    half_span = span / 2.0
    # 挂车平面轮廓（给一点边距）
    pad_x = max(a * 0.6, 800.0)
    pad_y = max(b * 0.55, 500.0)
    xlim = half_span + pad_x
    ylim = b / 2.0 + pad_y

    # ---- 挂车平面轮廓 ----
    xs = [-xlim, xlim, xlim, -xlim, -xlim]
    ys = [-ylim, -ylim, ylim, ylim, -ylim]
    ax.plot(xs, ys, color=EDGE_COLOR, lw=1.0, zorder=2)

    # ---- 悬架标记 ----
    # Manual resultant coordinates do not specify the assignment of individual axles.
    mk = [] if p.get("manual_points") else suspension_markers(p["n"], p["a_m"], p["n1"], p["n2"], p["b_m"], p["mode"])
    used = set()
    for (x_m, y_m, grp) in mk:
        px = -x_m * 1000.0     # 前在左
        py = y_m * 1000.0      # 右在上
        col = GROUP_COLOR.get(grp, "#888888")
        ax.plot(px, py, marker="o", mfc="none", mec=col, ms=11, mew=1.6, zorder=3)
        if grp == "A":
            ax.plot(px, py, marker="o", mfc=col, mec=col, ms=3.2, zorder=4)
        elif grp == "B":
            ax.plot([px - 3.6, px + 3.6], [py, py], color=col, lw=1.4, zorder=4)
            ax.plot([px, px], [py - 3.6, py + 3.6], color=col, lw=1.4, zorder=4)
        else:
            ax.plot([px - 3.2, px + 3.2], [py - 3.2, py + 3.2], color=col, lw=1.4, zorder=4)
            ax.plot([px - 3.2, px + 3.2], [py + 3.2, py - 3.2], color=col, lw=1.4, zorder=4)
        used.add(grp)

    # ---- 支承三角形 / 四边形（合力位置连线）----
    pts = [("A", R["xA_mm"], R["yA_mm"]),
           ("B", R["xB_mm"], R["yB_mm"]),
           ("C", R["xC_mm"], R["yC_mm"])]
    poly = [(-x, y) for _, x, y in pts]
    poly.append(poly[0])
    ax.add_patch(MplPolygon(poly[:-1], closed=True, fill=False,
                            edgecolor=EDGE_COLOR, lw=1.4, zorder=5))
    cx = sum(q[0] for q in poly[:-1]) / 3.0
    cy = sum(q[1] for q in poly[:-1]) / 3.0
    for name, x, y in pts:
        px, py = -x, y
        # 标签沿「离三角形中心向外」的方向偏移，避免压线
        dx, dy = px - cx, py - cy
        norm = math.hypot(dx, dy) or 1.0
        ox, oy = dx / norm * 16.0, dy / norm * 16.0
        ax.plot(px, py, marker="o", mfc="#ffffff", mec=EDGE_COLOR, ms=7.5, mew=1.3, zorder=6)
        ax.annotate(name, (px, py), textcoords="offset points", xytext=(ox, oy),
                    fontsize=10, fontweight="bold", color=EDGE_COLOR, zorder=7,
                    ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none"))

    # ---- 重心投影 M 与稳定线 ME ----
    mx, my = -R["xg_mm"], R["yg_mm"]
    ax.plot(mx, my, marker="o", mfc=EDGE_COLOR, mec=EDGE_COLOR, ms=6.5, zorder=8)

    # Supported symmetric geometry: formula 3-3 gives the intersection at xg.
    y_edge = R["ME_mm"]
    ax.plot([mx, mx], [my, y_edge], color=EDGE_COLOR, lw=1.0, ls="--", zorder=7)
    ax.annotate(f"ME = {R.get('ME_mm', 0):.0f} mm", (mx, (my + y_edge) / 2),
                textcoords="offset points", xytext=(10, 0), fontsize=8.5, zorder=11,
                va="center",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#bbbbbb", lw=0.6))
    ax.annotate("M（重心投影）", (mx, my), textcoords="offset points",
                xytext=(-10, -16), fontsize=9, zorder=11, ha="right",
                bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#bbbbbb", lw=0.6))

    # ---- 方位标注（红色汉字）----
    ax.text(0, ylim + pad_y * 0.35, "右", ha="center", va="center",
            fontsize=13, color=DIR_COLOR, fontweight="bold")
    ax.text(0, -ylim - pad_y * 0.35, "左", ha="center", va="center",
            fontsize=13, color=DIR_COLOR, fontweight="bold")
    ax.text(-xlim - pad_x * 0.35, 0, "前", ha="center", va="center",
            fontsize=13, color=DIR_COLOR, fontweight="bold")
    ax.text(xlim + pad_x * 0.35, 0, "后", ha="center", va="center",
            fontsize=13, color=DIR_COLOR, fontweight="bold")

    # ---- 图例（左下角）----
    handles = []
    for grp in sorted(used):
        handles.append(Line2D([0], [0], marker="o", mfc="none",
                              mec=GROUP_COLOR.get(grp, "#888"),
                              ms=9, mew=1.5, lw=0,
                              label=GROUP_LABEL.get(grp, grp)))
    handles.append(Line2D([0], [0], marker="o", mfc=EDGE_COLOR, mec=EDGE_COLOR,
                          ms=5.5, lw=0, label="重心投影 M"))
    handles.append(Line2D([0], [0], color=EDGE_COLOR, lw=1.4, label="支承三角形（倾覆线）"))
    leg = ax.legend(handles=handles, loc="lower left", frameon=False,
                    fontsize=8.5, handletextpad=0.6)
    leg.set_zorder(20)

    ax.set_xlim(-xlim - pad_x * 0.8, xlim + pad_x * 0.8)
    ax.set_ylim(-ylim - pad_y * 0.8, ylim + pad_y * 0.8)

    title = "图1  挂车液压支承编点平面图（俯视）"
    if p.get("manual_points"):
        title += "\n手工合力坐标；未显示悬架分组"
    ax.set_title(title, fontsize=12,
                 fontweight="bold", pad=10)
    return _save(fig, save_path, dpi)


# =====================================================================
# 图2：三维受力示意图
# =====================================================================
def draw_stability_3d(p, R, save_path="stability_3d.png", dpi=CHART_DPI):
    """蓝色支承面 A/B/C + 红色 Q-G-M 铅垂线 + 绿色风力 + XYZ 轴标。"""
    fig, ax = plt.subplots(figsize=(9.0, 6.4), dpi=dpi)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    _hide_axis(ax)
    ax.set_aspect("equal", adjustable="datalim")

    # 等轴测投影：屏幕X = −x·cos30 + y·cos30 ；屏幕Y = z − (x+y)·sin30·0.5
    C30 = math.cos(math.radians(30))
    S30 = math.sin(math.radians(30))

    def proj(x, y, z):
        sx = (-x + y) * C30
        sy = z - (x + y) * S30 * 0.55
        return sx, sy

    b = p["b_m"]
    A = (R["xA_mm"] / 1000.0, R["yA_mm"] / 1000.0)
    B = (R["xB_mm"] / 1000.0, R["yB_mm"] / 1000.0)
    C = (R["xC_mm"] / 1000.0, R["yC_mm"] / 1000.0)
    H = R["H_mm"] / 1000.0
    Hw = R["Hw_mm"] / 1000.0
    xg = R["xg_mm"] / 1000.0
    yg = R["yg_mm"] / 1000.0

    # ---- 支承平面（蓝色）----
    tri = [proj(A[0], A[1], 0.0), proj(B[0], B[1], 0.0), proj(C[0], C[1], 0.0)]
    ax.add_patch(MplPolygon(tri, closed=True, fill=True,
                            facecolor="#cfe3f7", edgecolor="#1f6fb2",
                            lw=1.8, alpha=0.85, zorder=2))
    for nm, pt in (("A", A), ("B", B), ("C", C)):
        sx, sy = proj(pt[0], pt[1], 0.0)
        ax.plot(sx, sy, marker="o", mfc="#1f6fb2", mec="#1f6fb2", ms=5, zorder=5)
        ax.annotate(nm, (sx, sy), textcoords="offset points", xytext=(6, -12),
                    fontsize=11, fontweight="bold", color="#1f6fb2", zorder=6)
    ax.text(sum(t[0] for t in tri) / 3 - 0.55, sum(t[1] for t in tri) / 3 + 0.42,
            "稳定面", ha="center", fontsize=9, color="#1f6fb2",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="none"))

    # ---- 重心 G 与铅垂线 Q-G-M（红色）----
    Gp = proj(xg, yg, H)
    Mp = proj(xg, yg, 0.0)
    Qp = proj(xg, yg, Hw)
    ax.plot([Qp[0], Mp[0]], [Qp[1], Mp[1]], color="#d62728", lw=2.0, zorder=6)
    ax.plot(Qp[0], Qp[1], marker="o", mfc="#d62728", mec="#d62728", ms=5, zorder=7)
    ax.plot(Gp[0], Gp[1], marker="o", mfc="#d62728", mec="#d62728", ms=7, zorder=8)
    ax.plot(Mp[0], Mp[1], marker="s", mfc="#222222", mec="#222222", ms=5.5, zorder=8)
    for nm, pp, off in (("Q", Qp, (7, 4)), ("G", Gp, (8, 2)), ("M", Mp, (8, -10))):
        ax.annotate(nm, pp, textcoords="offset points", xytext=off,
                    fontsize=11, fontweight="bold", color="#222222", zorder=9)

    # 重力矢量（由 G 向下）
    ax.annotate("", xy=(Gp[0], Gp[1] - 0.55), xytext=(Gp[0], Gp[1] - 0.08),
                arrowprops=dict(arrowstyle="->", color="#d62728", lw=1.8), zorder=7)
    ax.text(Gp[0] + 0.12, Gp[1] - 0.62, f"mg = {R.get('mg_kN', 0):.0f} kN",
            fontsize=9, color="#d62728")

    # ---- 风力 Fw（绿色，水平作用于 Q）----
    ax.annotate("", xy=(Qp[0] + 1.05, Qp[1] + 0.34), xytext=(Qp[0] + 0.06, Qp[1] + 0.02),
                arrowprops=dict(arrowstyle="->", color="#2a67b2", lw=2.0), zorder=8)
    ax.text(Qp[0] + 1.1, Qp[1] + 0.42, f"Fw = {R.get('Fw_kN', 0):.2f} kN",
            fontsize=9, color="#2a67b2", fontweight="bold")
    ax.text(Qp[0] + 0.1, Qp[1] - 0.22, "F", fontsize=11, fontweight="bold",
            color="#2a67b2")

    # ---- 制动惯性力 Fj（橙色，沿 +x）----
    if R.get("Fj_kN", 0) > 0:
        ax.annotate("", xy=(Gp[0] - 1.0, Gp[1] - 0.30), xytext=(Gp[0] - 0.05, Gp[1] - 0.02),
                    arrowprops=dict(arrowstyle="->", color="#e07b00", lw=1.8), zorder=8)
        ax.text(Gp[0] - 1.5, Gp[1] - 0.42, f"Fj = {R.get('Fj_kN', 0):.0f} kN",
                fontsize=9, color="#e07b00")

    # ---- 稳定线 ME（M 到倾覆边）----
    yedge = b / 2.0
    Ep = proj(xg, yedge, 0.0)
    ax.plot([Mp[0], Ep[0]], [Mp[1], Ep[1]], color="#6b6b6b", lw=1.4, ls="--", zorder=6)
    ax.text((Mp[0] + Ep[0]) / 2, (Mp[1] + Ep[1]) / 2 - 0.30,
            f"ME = {R.get('ME_mm', 0):.0f} mm", fontsize=8.5, color="#444",
            ha="center",
            bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#cccccc", lw=0.6))

    # ---- 关键角度标注 ----
    ax.text(0.02, 0.96, f"稳定角 φ = {R.get('phi_deg', 0):.2f}°   "
                        f"允许横坡 αk = {R.get('ak_deg', 0):.2f}°",
            transform=ax.transAxes, fontsize=10, va="top",
            bbox=dict(boxstyle="round,pad=0.35", fc="#fff8e8", ec="#d9b26a", lw=1.0))

    # ---- XYZ 坐标轴标志（右下角）----
    ox, oy, L = 0.86, 0.14, 0.075
    for (dx, dy, lab) in ((1.0, 0.0, "X"), (0.0, 1.0, "Z"), (-0.62, -0.50, "Y")):
        ax.annotate("", xy=(ox + dx * L, oy + dy * L), xytext=(ox, oy),
                    arrowprops=dict(arrowstyle="->", color="#333", lw=1.2),
                    xycoords="axes fraction", textcoords="axes fraction")
        ax.text(ox + dx * L * 1.25, oy + dy * L * 1.25, lab,
                transform=ax.transAxes, fontsize=9, fontweight="bold")

    ax.set_title("受力与载荷图 · 三维受力", fontsize=12,
                 fontweight="bold", pad=10)
    ax.margins(0.18)
    return _save(fig, save_path, dpi)


@matplotlib.rc_context({'font.sans-serif': ['Microsoft YaHei','SimHei','SimSun'],
                        'axes.unicode_minus': False, 'font.size': 10})
def draw_route_loads(result, path, dpi=CHART_DPI, *, section=None):
    hydraulic = result['hydraulic']
    road = hydraulic['road_loads'] if section is None else hydraulic['route_sections']['sections'][section-1]
    cases = road['cases']
    title = '给定坡面 · 力学工况' if section is None else f"第 {section} 路段 · {road['name']}"
    subtitle = '' if section is None else (
        f"纵坡 {road['longitudinal_pct']:+.2f}%   横坡 {road['cross_pct']:+.2f}%   "
        f"制动 {road['brake_mps2']:+.2f} m/s²   侧风 {road['wind_kN']:.2f} kN"
    )
    circuits = hydraulic['circuits']
    limits = hydraulic_ratings(hydraulic)
    mixed = isinstance(limits,dict)
    fig,(ax,plan) = plt.subplots(1,2,figsize=(12,4.7),dpi=dpi,gridspec_kw={'width_ratios':[2.15,1]})
    colors = ('#153f77','#4c83bd','#a1bedf','#725bab','#3d8273','#9b6944')
    width = .72/len(circuits)
    series = [(circuit['group'],(i-(len(circuits)-1)/2)*width,colors[i]) for i,circuit in enumerate(circuits)]
    supported = [(i, case) for i, case in enumerate(cases) if case['support_state'] != '支承范围外']
    for group, offset, color in series:
        rating = suspension_rating(limits,group)
        loads = [case['per_suspension_kN'][group] for _,case in supported]
        bars = ax.bar([i+offset for i, _ in supported],
                      loads,
                      width=width*.9,color=color,label=f'{group} 回路',zorder=3)
        for bar,load in zip(bars,loads):
            if load > rating + 1e-7 or load < -1e-7:
                bar.set_edgecolor('#ad4435')
                bar.set_linewidth(1.4)
    ax.set_title('各工况单悬架载荷',loc='left',color='#173b68',fontweight='bold')
    ax.set_ylabel('单悬架法向载荷 / kN')
    ax.set_xlim(-.6, len(cases)-.4)
    ax.set_xticks(range(len(cases)), [f"{i}  {case['name']}" for i,case in enumerate(cases,1)],
                  rotation=22,ha='right')
    rating = (Patch(facecolor='none',edgecolor='#ad4435',label='红边：超限或负反力') if mixed else
              ax.axhline(limits,color='#ad4435',linestyle='--',label='单悬架额定载荷'))
    ax.axhline(0,color='#70839a',linewidth=.8)
    ax.grid(axis='y',color='#e2eaf3',zorder=0)
    legend = [Patch(facecolor=color,label=f'{group} · {limits[group]:g} kN' if mixed else f'{group} 回路')
              for group,_,color in series]
    ax.legend(handles=[*legend,rating],loc='upper center',ncol=4,frameon=False,fontsize=9)
    for i, case in enumerate(cases):
        if case['support_state'] == '支承范围外':
            ax.text(i, .34, '支承范围外', transform=ax.get_xaxis_transform(), rotation=90,
                    color='#ad4435', ha='center', va='center', fontsize=9)
    ax.margins(y=.25)
    points = [(-c['x_m'],c['y_m']) for c in circuits]
    plan.add_patch(MplPolygon([(-x,y) for x,y in hydraulic['footprint_m']],facecolor='#edf4fd',
                              edgecolor='#4677aa',linewidth=1.6))
    for (x,y), circuit in zip(points,circuits):
        plan.plot(x,y,'o',color='#345d89',markersize=4)
        plan.annotate(circuit['group'],(x,y),xytext=(6,6),textcoords='offset points',color='#345d89')
    projections = {}
    for index,case in enumerate(cases,1):
        projections.setdefault(tuple(case['projection_m']),[]).append((index,case))
    brake_side = -1 if road['brake_kN'] > 0 else 1
    for (x,y),grouped in projections.items():
        indices, group = zip(*grouped)
        first = group[0]
        color = '#ad4435' if any(case['support_state']!='悬架反力满足' for case in group) else '#245b9e'
        plan.plot(-x,y,'o',color=color,markersize=4)
        side = brake_side if first['brake_kN'] else -brake_side
        vertical = 9 if first['wind_kN']>0 else -12 if first['wind_kN']<0 else 0
        plan.annotate('、'.join(map(str,indices)),(-x,y),xytext=(14*side,vertical),textcoords='offset points',
                      color=color,ha='right' if side<0 else 'left',va='center',fontsize=8,
                      arrowprops={'arrowstyle':'-', 'lw':.5, 'color':color})
    plan.set_aspect('equal',adjustable='box')
    plan.margins(.18)
    plan.grid(color='#e2eaf3')
    plan.set_title('合力落点与支承范围',loc='left',color='#173b68',fontweight='bold')
    plan.set_xlabel('纵向 / m · 车头向左')
    plan.set_ylabel('横向 / m')
    for panel in (ax,plan):
        for side in ('top','right'):
            panel.spines[side].set_visible(False)
        panel.tick_params(colors='#506782')
    visible_title = '道路工况图 · '+(title if len(title)<=38 else title[:37]+'…')
    fig.suptitle(visible_title, x=.024, ha='left', color='#173b68', fontweight='bold', parse_math=False)
    if subtitle:
        fig.text(.024,.918,subtitle,color='#506782',ha='left')
    fig.tight_layout(rect=(0,0,1,.92 if subtitle else .98))
    fig.savefig(path,dpi=dpi,facecolor='white',metadata={'Title':title})
    plt.close(fig)



# A shared engineering output, independent of the choice of solver.
BASE_FORCES_CAPTION = DRAWINGS_BY_KIND['forces'].word_caption


def _base_circuit_loads(result):
    hydraulic = result.get('hydraulic')
    if hydraulic is None:
        loads = result.get('initial_unit_kN', {})
        return [(group, load, result.get('initial_limit_kN'))
                for group, load in loads.items()], '按本次允许最大轴载的一半换算'
    rated = hydraulic.get('circuit_limits_kN', hydraulic.get('limit_kN'))
    valid = hydraulic['states']['level'] != '支承范围外'
    return [(c['group'], c.get('level_per_suspension_kN') if valid else None,
             rated.get(c['group']) if isinstance(rated,dict) else rated)
            for c in hydraulic['circuits']], '采用本次输入的单悬架额定载荷'


@matplotlib.rc_context({'font.sans-serif': ['Microsoft YaHei','SimHei','SimSun'],
                        'axes.unicode_minus': False, 'font.size': 10})
def draw_base_forces(result, path, dpi=CHART_DPI):
    """Render the same horizontal-initial-load graph for every supported vehicle."""
    fig, ax = plt.subplots(figsize=(9,4.5),dpi=dpi)
    rows, limit_source = _base_circuit_loads(result)
    valid = [(i,load) for i,(_,load,_) in enumerate(rows)
             if load is not None and math.isfinite(load) and load >= 0]
    ratings = [(i,limit) for i,(_,_,limit) in enumerate(rows)
               if limit is not None and math.isfinite(limit) and limit > 0]
    if valid:
        bars = ax.bar([i for i,_ in valid],[load for _,load in valid],width=.52,
                      color='#245fa8',label='水平初始静载',zorder=3)
        ax.bar_label(bars,fmt='%.1f',padding=3,color='#263f60')
    for j,(i,limit) in enumerate(ratings):
        ax.hlines(limit,i-.34,i+.34,color='#a34639',linestyle='--',
                  label='单悬架校核限值' if j==0 else None,zorder=4)
    ax.set_xticks(range(len(rows)), [f'{group} 回路' for group,_,_ in rows])
    if len(valid)!=len(rows) or not rows:
        ax.set_title('部分或全部回路无有效水平反力；未补零',loc='right',color='#a34639',fontsize=9)
        for i in set(range(len(rows)))-{i for i,_ in valid}:
            ax.text(i,.26,'无有效结果',transform=ax.get_xaxis_transform(),ha='center',color='#a34639')
    if rows and len(ratings)!=len(rows):
        limit_source += '；缺失的限值不画虚线'
    ax.set_ylabel('单悬架法向荷载 / kN')
    ax.set_title(BASE_FORCES_CAPTION,loc='left',fontweight='bold',color='#173b68')
    ax.grid(axis='y',color='#d9e4f0',zorder=0)
    ax.margins(y=.2)
    ax.set_ylim(bottom=0)
    if valid or ratings:
        ax.legend(frameon=False,loc='upper center',bbox_to_anchor=(.5,-.11),ncol=2)
    fig.text(.04,.022,limit_source if ratings else '未提供可用校核限值',color='#506782')
    for side in ('top','right'):
        ax.spines[side].set_visible(False)
    fig.tight_layout(rect=(0,.055,1,1))
    fig.savefig(path,dpi=dpi,facecolor='white',metadata={'Title':BASE_FORCES_CAPTION})
    plt.close(fig)


def draw_hydraulic_loads(result, path, dpi=CHART_DPI):
    """Compare per-suspension reactions for the two load cases."""
    hydraulic = result['hydraulic']
    if hydraulic['road_loads']:
        draw_route_loads(result,path,dpi)
        return
    circuits = hydraulic['circuits']
    fig, ax = plt.subplots(figsize=(9, 4.5), dpi=dpi)
    unavailable = []
    for phase, offset, color, label in (
        ('level', -.18, '#a4bada', '水平'),
        ('route', .18, '#245fa8', '给定坡面'),
    ):
        if hydraulic['states'][phase]=='支承范围外':
            unavailable.append(label)
            continue
        bars = ax.bar([i+offset for i in range(len(circuits))],
                      [max(0.,c[f'{phase}_per_suspension_kN']) for c in circuits],
                      width=.32, color=color, label=label, zorder=3)
        ax.bar_label(bars, fmt='%.1f', padding=3, color='#263f60')
    ax.set_xticks(range(len(circuits)), [f"{c['group']} 回路 · {c['count']} 个悬架" for c in circuits])
    limits = hydraulic_ratings(hydraulic)
    if isinstance(limits,dict):
        positions = list(range(len(circuits)))
        ratings = [limits[c['group']] for c in circuits]
        ax.hlines(ratings, [i-.38 for i in positions], [i+.38 for i in positions],
                  color='#a34639',linestyle='--',label='该回路单悬架额定载荷')
    else:
        ax.axhline(limits, color='#a34639', linestyle='--', label='单悬架额定载荷')
    ax.axhline(0, color='#687c99', linewidth=.8)
    ax.set_ylabel('单悬架法向荷载 / kN')
    ax.set_title('受力与载荷图 · 回路静载', loc='left', fontweight='bold', color='#173b68')
    if unavailable:
        ax.set_title('、'.join(unavailable)+'工况支承范围外', loc='right', color='#a34639', fontsize=9)
    ax.grid(axis='y', color='#d9e4f0', zorder=0)
    ax.margins(y=.18)
    ax.legend(frameon=False, loc='upper center', bbox_to_anchor=(.5, -.12), ncol=3)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=dpi, facecolor='white')
    plt.close(fig)


def draw_both(p, R, dirpath, dpi=CHART_DPI):
    """一次生成两张图，返回 (图1路径, 图2路径)。"""
    import os
    p1 = os.path.join(dirpath, "support_plan.png")
    p2 = os.path.join(dirpath, "stability_3d.png")
    draw_support_plan(p, R, p1, dpi)
    draw_stability_3d(p, R, p2, dpi)
    return p1, p2
