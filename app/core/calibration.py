"""Measured tyre, suspension and accumulator characteristics.

All quantities at this boundary use engineering units (kN, mm, MPa, L).
When a measured piecewise-linear curve is supplied it replaces the textbook
linear/ideal-gas relation.  Linear relations remain available as fallback and
for reproducing the textbook worked examples.
"""
import math
import re


CURVE_KEYS = ('tyre_curve', 'hydraulic_pressure_curve', 'accumulator_pv_curve')


def _parse_pairs(text, label):
    if text is None:
        return None
    if isinstance(text, str):
        raw = text.strip()
        if not raw:
            return None
        parts = [piece.strip() for piece in re.split(r'[;\n\r，,；]+', raw) if piece.strip()]
    elif isinstance(text, (list, tuple)):
        parts = list(text)
    else:
        raise ValueError(f'{label}：请填写“横坐标:纵坐标”形式的数据对')
    points = []
    for part in parts:
        if isinstance(part, str):
            cells = [cell.strip() for cell in re.split(r'[:：=]+', part, maxsplit=1)]
        elif isinstance(part, (list, tuple)) and len(part) == 2:
            cells = list(part)
        else:
            raise ValueError(f'{label}：数据对格式应为“数值:数值”')
        if len(cells) != 2:
            raise ValueError(f'{label}：数据对格式应为“数值:数值”')
        try:
            if any(isinstance(cell, bool) for cell in cells):
                raise ValueError
            x, y = float(cells[0]), float(cells[1])
        except (TypeError, ValueError):
            raise ValueError(f'{label}：包含无效数字') from None
        if not (math.isfinite(x) and math.isfinite(y)) or x < 0 or y < 0:
            raise ValueError(f'{label}：数值须为非负有限数')
        points.append((x, y))
    if len(points) < 2:
        raise ValueError(f'{label}：至少需要两个数据点')
    points.sort()
    for (x0, _), (x1, _) in zip(points, points[1:]):
        if x1 - x0 <= 1e-12:
            raise ValueError(f'{label}：横坐标不能重复')
    return points


def parse_calibration(model):
    """Parse optional measured curves from a model dictionary."""
    tyre = _parse_pairs(model.get('tyre_curve'), '轮胎负荷—下沉曲线')
    pressure = _parse_pairs(model.get('hydraulic_pressure_curve'), '悬架荷载—油压曲线')
    accumulator = _parse_pairs(model.get('accumulator_pv_curve'), '储能器 p-V 曲线')
    if tyre is not None and min(y for _, y in tyre) > 500:
        # More than half a metre of tyre sinkage is almost always a unit slip.
        raise ValueError('轮胎负荷—下沉曲线：下沉量单位应为 mm，请核对')
    if pressure is not None and max(x for x, _ in pressure) < 0.01:
        raise ValueError('悬架荷载—油压曲线：横坐标应为单悬架荷载 kN，请核对')
    if accumulator is not None:
        # Accept either p:V or V:p?  Contract requires p:V, reject descending order below.
        if all(b[0] < a[0] for a, b in zip(accumulator, accumulator[1:])):
            raise ValueError('储能器 p-V 曲线：横坐标应为油压 MPa，纵坐标为容积 L')
    return {
        'tyre_curve': tyre,
        'hydraulic_pressure_curve': pressure,
        'accumulator_pv_curve': accumulator,
        'has_tyre_curve': tyre is not None,
        'has_pressure_curve': pressure is not None,
        'has_accumulator_curve': accumulator is not None,
    }


def _interpolate(points, x, label):
    """Piecewise-linear interpolation with endpoint linear extrapolation."""
    if not points:
        raise ValueError(f'{label}：缺少曲线数据')
    if len(points) == 1:
        return points[0][1]
    if x <= points[0][0]:
        (x0, y0), (x1, y1) = points[0], points[1]
        extra = True
    elif x >= points[-1][0]:
        (x0, y0), (x1, y1) = points[-2], points[-1]
        extra = True
    else:
        extra = False
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            if x0 <= x <= x1:
                break
    slope = (y1 - y0) / (x1 - x0)
    return (y0 + slope * (x - x0)) if not extra or x != x0 else y0


def value_with_curve(curve, x, label):
    if curve is None:
        return None
    if x < curve[0][0] or x > curve[-1][0]:
        # Endpoint extrapolation is still linear but reported by caller.
        return max(0.0, _interpolate(curve, x, label))
    return max(0.0, _interpolate(curve, x, label))


def in_curve_range(curve, x):
    return curve is None or (curve[0][0] - 1e-12 <= x <= curve[-1][0] + 1e-12)


def tyre_sinkage_mm(load_kN, p, *, warn=None):
    """Sinkage of one tyre at load_kN."""
    curve = p.get('calibration', {}).get('tyre_curve')
    if curve:
        if not in_curve_range(curve, load_kN):
            if warn:
                warn(f'轮胎负荷 {load_kN:.2f} kN 超出实测曲线范围，按端点斜率线性外推')
        return value_with_curve(curve, load_kN, '轮胎负荷—下沉曲线')
    Kp = float(p['Kp_mm_per_kN'])
    return Kp * load_kN


def tyre_slope_mm_per_kN(load_kN, p):
    """Local linear slope of sinkage with respect to load."""
    curve = p.get('calibration', {}).get('tyre_curve')
    if not curve:
        return float(p['Kp_mm_per_kN'])
    if len(curve) < 2:
        return 0.0
    x = min(max(load_kN, curve[0][0]), curve[-1][0])
    for (x0, y0), (x1, y1) in zip(curve, curve[1:]):
        if x0 <= x <= x1:
            return (y1 - y0) / (x1 - x0)
    (x0, y0), (x1, y1) = curve[-2], curve[-1]
    return (y1 - y0) / (x1 - x0)


def pressure_MPa(load_kN, p, *, warn=None):
    """Suspension pressure at per-suspension load load_kN."""
    curve = p.get('calibration', {}).get('hydraulic_pressure_curve')
    if curve:
        if not in_curve_range(curve, load_kN):
            if warn:
                warn(f'单悬架荷载 {load_kN:.2f} kN 超出实测荷载—油压曲线范围，按端点斜率线性外推')
        return value_with_curve(curve, load_kN, '悬架荷载—油压曲线')
    c = float(p['hyd_c'])
    lam = float(p['hyd_lambda'])
    return (load_kN - c) / lam


def accumulator_volume_L(pressure, p, *, warn=None):
    """Gas volume at given pressure."""
    curve = p.get('calibration', {}).get('accumulator_pv_curve')
    if curve:
        if not in_curve_range(curve, pressure):
            if warn:
                warn(f'油压 {pressure:.2f} MPa 超出实测储能器 p-V 曲线范围，按端点斜率线性外推')
        return value_with_curve(curve, pressure, '储能器 p-V 曲线')
    p0 = float(p['p0_MPa'])
    V0 = float(p['V0_L'])
    if pressure <= p0 or p0 <= 0:
        return V0
    return p0 * V0 / pressure


def suspension_displacement_mm(load_kN, p, *, warn=None):
    """Hydraulic cylinder travel corresponding to published accumulator volume change."""
    if load_kN <= 0:
        return 0.0
    pressure = pressure_MPa(load_kN, p, warn=warn)
    V0 = float(p['V0_L'])
    V = accumulator_volume_L(pressure, p, warn=warn)
    A_cyl = math.pi * float(p['D_mm']) ** 2 / 4.0
    i_acc = max(1, int(p['i_acc']))
    return (V0 - V) * 1.0e6 / (i_acc * A_cyl)


def side_tilt_angles(p, right_reaction_kN, right_count, left_reaction_kN, left_count,
                     b_eff_mm, *, warn=None):
    """β1 and β2 for the right/left side reaction pair.

    right/left counts are numbers of enabled suspensions on each side.  The
    per-suspension load is converted to single-tyre load by q_tyre.
    """
    q = max(1, int(round(float(p.get('q_tyre', 1)))))
    right_load = right_reaction_kN / max(1, right_count * q)
    left_load = left_reaction_kN / max(1, left_count * q)
    if b_eff_mm <= 1e-9:
        raise ValueError('等效左右受力点重合或纵列距为零，无法计算轮胎和储能器倾角')
    s_r = tyre_sinkage_mm(right_load, p, warn=warn)
    s_l = tyre_sinkage_mm(left_load, p, warn=warn)
    arg1 = (s_r - s_l) / b_eff_mm
    if abs(arg1) >= 1.0:
        raise ValueError(f'轮胎负荷差导致下沉差 {s_r - s_l:.2f} mm 超过等效纵列距 {b_eff_mm:.0f} mm，请核对曲线、荷载和布置')
    beta1 = math.asin(arg1)
    if not p.get('acc_on', False):
        return beta1, 0.0
    q_r = right_reaction_kN / max(1, right_count)
    q_l = left_reaction_kN / max(1, left_count)
    Sr = suspension_displacement_mm(q_r, p, warn=warn)
    Sl = suspension_displacement_mm(q_l, p, warn=warn)
    arg2 = (Sr - Sl) / b_eff_mm
    if abs(arg2) >= 1.0:
        raise ValueError(f'储能器位移差 {Sr - Sl:.2f} mm 超过等效纵列距 {b_eff_mm:.0f} mm，请核对 p-V 曲线和容积')
    beta2 = math.asin(arg2)
    return beta1, beta2


def calibration_summary(p):
    cal = p.get('calibration') or {}
    info = {
        'tyre_curve': bool(cal.get('tyre_curve')),
        'hydraulic_pressure_curve': bool(cal.get('hydraulic_pressure_curve')),
        'accumulator_pv_curve': bool(cal.get('accumulator_pv_curve')),
        'source': ('实测曲线' if any(cal.get(k) for k in CURVE_KEYS)
                   else '教材线性模型'),
    }
    notes = []
    if cal.get('tyre_curve'):
        notes.append('轮胎负荷—下沉：采用实测分段线性曲线')
    else:
        notes.append(f"轮胎负荷—下沉：按线性 Kp = {p.get('Kp_mm_per_kN', '—')} mm/kN（未提供实测曲线）")
    if p.get('acc_on'):
        if cal.get('hydraulic_pressure_curve'):
            notes.append('悬架荷载—油压：采用实测分段线性曲线')
        else:
            notes.append(f"悬架荷载—油压：按 Q = {p.get('hyd_c', '—')} + {p.get('hyd_lambda', '—')}·p")
        if cal.get('accumulator_pv_curve'):
            notes.append('储能器 p-V：采用实测分段线性曲线')
        else:
            notes.append('储能器 p-V：按 p > p0 时 V = p0·V0/p')
    else:
        notes.append('液压储能器关闭：β2 = 0')
    info['notes'] = notes
    return info
