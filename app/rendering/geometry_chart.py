"""Read-only geometry diagrams for the measured support footprint and solver results."""
import math

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Polygon

from config import CHART_DPI
from ..core.plane import convex_hull


INK = '#173454'
MUTED = '#4d647d'
BLUE = '#2b7aa2'
AMBER = '#ad560d'
RED = '#9f3428'
DIRECTIONS = {'向前': (1, 0), '向后': (-1, 0), '向右': (0, 1), '向左': (0, -1)}


def _screen(point):
    """The front is on the left, as on the CAD and load drawings."""
    return (-point[0], point[1])


def _least_edge(hull, point):
    # Same signed normal-distance convention as core.plane.polygon_margin.
    # The result here is a display annotation, not part of the solver output.
    def signed_distance(ab):
        (ax, ay), (bx, by) = ab
        return ((bx-ax)*(point[1]-ay)-(by-ay)*(point[0]-ax))/math.dist(*ab)
    edge = min(zip(hull, hull[1:]+hull[:1]), key=signed_distance)
    return edge, signed_distance(edge)


def _perpendicular(point, edge):
    a, b = edge
    dx, dy = b[0]-a[0], b[1]-a[1]
    fraction = ((point[0]-a[0])*dx+(point[1]-a[1])*dy)/(dx*dx+dy*dy)
    return (a[0]+fraction*dx, a[1]+fraction*dy), fraction


def _edge_line(ax, edge, **kwargs):
    ax.plot(*zip(*map(_screen, edge)), **kwargs)


def _margin_line(ax, point, edge, color):
    foot, fraction = _perpendicular(point, edge)
    if not 0 <= fraction <= 1:
        _edge_line(ax, (edge[int(fraction > 1)], foot), color=color, lw=1.1, ls=':', zorder=3)
    _edge_line(ax, (point, foot), color=color, lw=1.15, ls='--', zorder=4)
    ax.plot(*_screen(foot), marker='|', color=color, ms=8, zorder=5)


def _angle(value):
    return f'{value:.2f}°' if value is not None else '—'


@matplotlib.rc_context({'font.sans-serif': ['Microsoft YaHei', 'SimHei', 'SimSun'],
                        'axes.unicode_minus': False, 'font.size': 10})
def draw_geometry(result, path, dpi=CHART_DPI):
    """Render a dedicated geometry sheet without reusing the suspension-assignment CAD."""
    h = result.get('hydraulic')
    reference = (result['xg_mm']/1000, result['yg_mm']/1000)
    current = None
    if h is not None:
        named = {c['group']: (c['x_m'], c['y_m']) for c in h['circuits']}
        hull = [tuple(point) for point in h['footprint_m']]
        height = h['height_m']
        projection = (h.get('projected_x_m'), h.get('projected_y_m'))
        if all(value is not None for value in projection):
            current = projection
        reference_edge, _ = _least_edge(hull, reference)
    else:
        named = {key: (result[f'x{key}_mm']/1000, result[f'y{key}_mm']/1000) for key in 'ABC'}
        hull = convex_hull(named.values())
        height = result['H_mm']/1000
        reference_edge = tuple(named[key] for key in result['critical_edge'])

    fig, (plan, sidebar) = plt.subplots(1, 2, figsize=(11.7, 5.5), dpi=dpi,
        gridspec_kw={'width_ratios': [1.8, 1]})
    fig.patch.set_facecolor('white')
    fig.suptitle('几何校核图', x=.075, y=.975, ha='left',
                 color=INK, fontsize=19, fontweight='bold')
    fig.text(.075, .889, '逐悬架 · 回路合力支承多边形' if h is not None else '标准三点 · 合力支承三角形',
             color=MUTED, fontsize=11)
    plan.add_patch(Polygon([_screen(point) for point in hull], closed=True,
        facecolor='#eaf4fa', edgecolor='#6584a4', linewidth=1.65, zorder=2))
    center = tuple(sum(point[i] for point in hull)/len(hull) for i in (0, 1))
    grouped = {}
    for key, point in named.items():
        grouped.setdefault(point, []).append(key)
    for point, labels in grouped.items():
        x, y = _screen(point)
        dx, dy = x+center[0], y-center[1]
        length = math.hypot(dx, dy) or 1
        plan.plot(x, y, marker='o', mfc='white', mec=INK, mew=1.3, ms=6, zorder=7)
        plan.annotate('/'.join(labels), (x, y), xytext=(11*dx/length, 11*dy/length),
            textcoords='offset points', ha='center', va='center', color=INK, fontweight='bold', zorder=8)
    _edge_line(plan, reference_edge, color=BLUE, lw=3.0, zorder=3)
    _margin_line(plan, reference, reference_edge, BLUE)
    if h is not None:
        for entry in h['geometry']:
            heading = DIRECTIONS.get(entry['direction'])
            distance = entry['distance_m']
            if heading is not None and distance is not None:
                endpoint = tuple(v + d*distance for v, d in zip(reference, heading))
                plan.annotate('', xy=_screen(endpoint), xytext=_screen(reference),
                     arrowprops={'arrowstyle': '-|>', 'color': BLUE, 'lw': .85, 'alpha': .75},
                     zorder=5)
    if current is not None:
        current_edge, margin = _least_edge(hull, current)
        tint = RED if margin < 0 else AMBER
        _edge_line(plan, current_edge, color=tint, lw=1.6, ls=(0, (5, 3)), zorder=5)
        if math.dist(reference, current) > 1e-8:
            _margin_line(plan, current, current_edge, tint)
            plan.plot(*zip(_screen(reference), _screen(current)), color=tint, lw=.95, ls=':', zorder=4)
        plan.plot(*_screen(current), marker='D', ms=10, mew=1.35, mec=tint, mfc='none', zorder=9)
    plan.plot(*_screen(reference), marker='o', ms=5.5, color=BLUE, zorder=8)
    for point in [reference, *([current] if current is not None else [])]:
        plan.update_datalim([_screen(point)])
    plan.autoscale_view()
    plan.set_aspect('equal', adjustable='box')
    plan.margins(x=.12, y=.19)
    plan.set_axisbelow(True)
    plan.grid(color='#e5edf4')
    plan.set_xlabel('纵向 / m　前 ← → 后（横轴值为 −x）', color=MUTED)
    plan.set_ylabel('横向 / m　上 = 右，下 = 左', color=MUTED)
    plan.tick_params(colors=MUTED, labelsize=8)
    for spine in plan.spines.values():
        spine.set_color('#dce7f1')
    legend = [Line2D([], [], color=BLUE, marker='o', label='水平重心投影 / 控制边')]
    if current is not None:
        legend.append(Line2D([], [], color=tint, ls='--', marker='D', mfc='none',
                             label='给定坡面投影 / 控制边'))
    plan.legend(handles=legend, loc='upper center', bbox_to_anchor=(.5, -0.25), frameon=False,
                fontsize=9, ncol=1 if h is None else 2, columnspacing=1.1)

    sidebar.set_axis_off()
    def note(y, label, *, color=INK, weight='normal', size=10):
        sidebar.text(.04, y, label, transform=sidebar.transAxes, color=color,
                     fontweight=weight, fontsize=size, va='top', parse_math=False)
    note(.995, '水平参考', color=BLUE, weight='bold', size=12)
    note(.905, f'重心投影 ({reference[0]:+.3f}, {reference[1]:+.3f}) m', color=MUTED, size=9)
    note(.835, f'重心高出稳定面 {height:.3f} m', color=MUTED, size=9)
    if h is not None:
        note(.738, f"最小逐边几何角  {_angle(h['minimum_angle_deg'])}", weight='bold')
        note(.653, '单方向临界角（从水平起算）', color=MUTED, size=9)
        for index, entry in enumerate(h['geometry']):
            note(.581-index*.073, f"{entry['direction']}    {_angle(entry['angle_deg'])}")
        note(.249, '给定坡面（仅重力投影）', color=AMBER, weight='bold', size=12)
        if current is not None:
            note(.158, f'投影 ({current[0]:+.3f}, {current[1]:+.3f}) m', color=MUTED, size=9)
            note(.086, f'最小边线余量  {margin*1000:+.1f} mm', color=tint, weight='bold')
        else:
            note(.158, '未提供坡面投影及余量', color=MUTED, size=9)
    else:
        note(.738, f"最小逐边几何角  {_angle(result['minimum_angle_deg'])}", weight='bold')
        note(.65, f"控制边  {result['critical_edge']}", color=BLUE)
        for index, (edge, angle) in enumerate(result['edge_angles_deg'].items()):
            note(.555-index*.073, f'{edge} 边    {_angle(angle)}')
        note(.249, '给定坡面', color=MUTED, weight='bold', size=12)
        note(.158, '标准三点结果未提供坡面投影及余量', color=MUTED, size=9)
    fig.subplots_adjust(left=.075, right=.985, top=.818, bottom=.225, wspace=.15)
    try:
        fig.savefig(path, dpi=dpi, facecolor='white', metadata={'Title': '几何校核图'})
    finally:
        plt.close(fig)
