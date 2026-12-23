"""Generalised lateral-stability grading for explicit and book layouts.

The textbook equations are recovered exactly for the symmetric two-column
three-circuit arrangement.  For staggered three-column, four-column and
side-by-side six-circuit arrangements the same equilibrium equations are
solved for the actual support-resultant triangle (or multi-circuit spring
system), using effective left/right support points for beta1 and beta2.
"""
from dataclasses import dataclass
import math

from config import K1, g
from . import calibration as C
from .evaluate import evaluate
from .plane import triangle_shares


@dataclass(frozen=True)
class SideDefinition:
    """Effective left/right support sides used by the additional-tilt model."""

    right_weights: dict
    left_weights: dict
    right_count: float
    left_count: float
    right_point: tuple
    left_point: tuple
    b_eff_m: float
    method: str
    right_label: str = '右侧'
    left_label: str = '左侧'


def side_from_triangle(points, counts, right_key, left_key):
    xr, yr = points[right_key]
    xl, yl = points[left_key]
    b_eff = yr - yl
    return SideDefinition(
        right_weights={right_key: 1.0}, left_weights={left_key: 1.0},
        right_count=float(counts[right_key]), left_count=float(counts[left_key]),
        right_point=(xr, yr), left_point=(xl, yl), b_eff_m=b_eff,
        method='两侧回路合力点', right_label=f'{right_key} 回路（右侧）',
        left_label=f'{left_key} 回路（左侧）')


def side_from_layout(layout, eq):
    """Aggregate enabled suspensions on the +y (right) and -y (left) halves.

    Side points are count-weighted suspension centroids; side reactions are
    obtained from circuit reactions weighted by each circuit's share of
    suspensions on that side.
    """
    right = {}
    left = {}
    counts = eq.counts
    for x, y, group in layout.positions():
        if group == '-':
            continue
        target = right if y > 0 else left
        entry = target.setdefault(group, {'n': 0, 'sx': 0.0, 'sy': 0.0})
        entry['n'] += 1
        entry['sx'] += x
        entry['sy'] += y
    def aggregate(side):
        n = sum(v['n'] for v in side.values())
        if n == 0:
            raise ValueError('多纵列布置在左右两侧均须有启用悬架，无法确定等效左右受力点')
        x = math.fsum(v['sx'] for v in side.values()) / n
        y = math.fsum(v['sy'] for v in side.values()) / n
        weights = {g: v['n'] / counts[g] for g, v in side.items()}
        return n, (x, y), weights
    nr, pr, wr = aggregate(right)
    nl, pl, wl = aggregate(left)
    b_eff = pr[1] - pl[1]
    if b_eff <= 1e-9:
        raise ValueError('等效左右受力点横向间距为零，请检查纵列间距与编点')
    return SideDefinition(
        right_weights=wr, left_weights=wl, right_count=float(nr), left_count=float(nl),
        right_point=pr, left_point=pl, b_eff_m=b_eff,
        method='多纵列左右半幅悬架统计加权', right_label='右侧半幅（+y）',
        left_label='左侧半幅（−y）')


def side_reactions(reactions, side):
    rr = math.fsum(value * side.right_weights.get(key, 0.0) for key, value in reactions.items())
    rl = math.fsum(value * side.left_weights.get(key, 0.0) for key, value in reactions.items())
    return rr, rl


def beta_from_reactions(reactions, side, p, warn=None):
    rr, rl = side_reactions(reactions, side)
    b1, b2 = C.side_tilt_angles(
        p, rr / 1000.0, side.right_count, rl / 1000.0, side.left_count,
        side.b_eff_m * 1000.0, warn=warn)
    return b1, b2, rr, rl


def triangle_reactions_fn(points, mg, H, xg, yg, gamma_tan, Fj, Fw, Hw):
    """Return f(tan(psi)) -> reaction dict in N for a three-point triangle."""
    x_proj = xg - H * gamma_tan + Fj * H / mg
    y_base = yg + Fw * Hw / mg
    keys = tuple(points)

    def reactions(t):
        point = (x_proj, y_base + H * t)
        shares = triangle_shares(points[keys[0]], points[keys[1]], points[keys[2]], point)
        return {key: share * mg for key, share in zip(keys, shares)}
    return reactions


def multi_reactions_fn(eq, mg, H, xg, yg, gamma_tan, Fj, Fw, Hw):
    x_proj = xg - H * gamma_tan + Fj * H / mg
    y_base = yg + Fw * Hw / mg

    def reactions(t):
        # MultiCircuitEquilibrium.shares expects the normal load in kN.
        fractions = eq.shares(x_proj, y_base + H * t, mg / 1000.0, compression_only=True)
        return {key: value * mg for key, value in fractions.items()}
    return reactions


def _critical_triangle(reactions_fn, keys, mode, limits=None):
    """Find critical tan(psi) for an affine three-point reaction system."""
    r0 = reactions_fn(0.0)
    r1 = reactions_fn(1.0)
    slopes = {key: r1[key] - r0[key] for key in keys}
    if mode == 'overturn':
        if min(r0.values()) <= 1e-6:
            return 0.0, min(keys, key=lambda k: r0[k]), r0
        candidates = [(-r0[key] / slopes[key], key) for key in keys
                      if slopes[key] < -1e-9]
        if not candidates:
            raise ValueError('倾覆分支在正横坡方向无反力下降，无法找到临界支承反力')
        t_crit, critical = min(candidates)
        if t_crit < -1e-9:
            raise ValueError('倾覆临界横坡为负，水平状态已超过支承边界，无法分级')
        return t_crit, critical, r0
    if not limits:
        raise ValueError('悬架超载分支缺少单悬架允许载荷')
    candidates = []
    for key in keys:
        cap = limits.get(key)
        if cap is None:
            continue
        if r0[key] >= cap - 1e-9 and slopes[key] > 0:
            candidates.append((0.0, key))
            continue
        if slopes[key] > 1e-9:
            candidates.append(((cap - r0[key]) / slopes[key], key))
    if not candidates:
        raise ValueError('悬架超载分支在正横坡方向无回路达到允许载荷，无法求临界横坡')
    t_crit, critical = min(candidates)
    return t_crit, critical, r0


def _critical_generic(reactions_fn, keys, mode, limits=None):
    """Numerically find critical tan(psi) for a nonlinear/multi-circuit model."""
    tol = 1e-9
    def score(t):
        r = reactions_fn(t)
        if mode == 'overturn':
            return min(r.values())
        if not limits:
            raise ValueError('悬架超载分支缺少单悬架允许载荷')
        return min((limits[k] - r[k]) for k in keys if k in limits)
    s0 = score(0.0)
    if mode == 'overturn' and s0 <= 1e-6:
        raise ValueError('水平状态已有回路卸载，倾覆分支不适用')
    step = 0.02
    max_t = 4.0
    prev_t = 0.0
    if s0 < 0:
        # Already overloaded at level: search the negative tilt branch.
        t = 0.0
        for _ in range(1, 201):
            t -= step
            val = score(t)
            if val >= 0:
                lo, hi = t, prev_t
                break
            prev_t = t
        else:
            raise ValueError('水平状态已超载，且反方向未找到额定载荷交点，无法分级')
    else:
        for index in range(1, int(max_t / step) + 1):
            t = index * step
            val = score(t)
            if val <= 0:
                lo, hi = prev_t, t
                break
            prev_t = t
        else:
            raise ValueError(f'{"倾覆" if mode == "overturn" else "悬架超载"}临界横坡超出 76°，请检查参数')
    # Bisection on score = 0.
    for _ in range(90):
        mid = 0.5 * (lo + hi)
        if score(mid) > 0:
            lo = mid
        else:
            hi = mid
        if hi - lo < 1e-12:
            break
    t_crit = 0.5 * (lo + hi)
    r = reactions_fn(t_crit)
    if mode == 'overturn':
        critical = min(keys, key=lambda k: r[k])
    else:
        critical = max((k for k in keys if k in limits), key=lambda k: r[k] / limits[k])
    return t_crit, critical, r


def solve_actual_state(alpha, reactions_fn, beta_fn, beta0):
    """Solve psi = alpha + beta1(psi) + beta2(psi) + beta0."""
    total = alpha + beta0
    for iteration in range(1, 1001):
        if not math.isfinite(total) or abs(total) >= math.radians(84.0):
            raise ValueError('横坡与附加倾角合计超出准静态模型范围（84°）')
        reactions = reactions_fn(math.tan(total))
        b1, b2 = beta_fn(reactions)[:2]
        updated = alpha + b1 + b2 + beta0
        residual = abs(updated - total)
        if residual < 1e-11:
            return reactions, b1, b2, updated, iteration, residual
        # Mild damping prevents oscillation when the tyre/accumulator curve is steep.
        total = 0.5 * total + 0.5 * updated
    raise ValueError(f'给定横坡下的实际车板倾角迭代未收敛（残差 {math.degrees(residual):.4g}°）')


def strict_allowable(psi_crit, k, reactions_fn, beta_fn, beta0):
    """Eliminate alpha from the two equations, then check the forward solution.

    psi = alpha + beta0 + beta1(psi) + beta2(psi)
    alpha = (psi_crit - beta0)/k - beta1(psi) - beta2(psi)
    Thus psi is known before evaluating the side displacements. A nonlinear
    suspension can admit a different equilibrium at the same road angle.
    """
    if not math.isfinite(k) or k < 1:
        raise ValueError('安全系数须为不小于 1 的有限数')
    base = (psi_crit - beta0) / k
    target = base + beta0
    if not math.isfinite(target) or abs(target) >= math.radians(84):
        raise ValueError('严格口径目标倾角超出准静态模型范围（84°）')
    reactions = reactions_fn(math.tan(target))
    b1, b2 = beta_fn(reactions)[:2]
    alpha = base - b1 - b2
    if not math.isfinite(alpha):
        raise ValueError('严格口径横坡计算出现非有限值')
    _, f1, f2, forward, iterations, residual = solve_actual_state(alpha, reactions_fn, beta_fn, beta0)
    closure = abs(forward - (alpha + beta0 + f1 + f2))
    if not all(math.isfinite(x) and x < 1e-11 for x in (closure, residual)):
        raise ValueError('严格口径反算未收敛，请核对悬架和轮胎曲线')
    difference = abs(forward - target)
    diagnostic = ''
    if difference > 1e-8:
        diagnostic = (f'同一横坡 {math.degrees(alpha):.4f}° 存在多个平衡解'
                      f'（目标 {math.degrees(target):.4f}°，反算 {math.degrees(forward):.4f}°），'
                      '需核对悬架特性及实测曲线')
        # Never use an ambiguous solution to approve a positive slope.
        if alpha >= 0:
            raise ValueError(diagnostic + '，无法确定允许横坡')
        diagnostic += '。负横坡限值仅供诊断，不能据此判定通过。'
    return {
        'alpha': alpha, 'beta1': b1, 'beta2': b2, 'reactions': reactions,
        'iterations': iterations, 'residual_deg': math.degrees(residual),
        'allowed_psi': base, 'target_deg': math.degrees(target),
        'forward_deg': math.degrees(forward), 'difference_deg': math.degrees(difference),
        'diagnostic': diagnostic,
    }


def branch_gamma(p, front_single, branch):
    pct = abs(float(p.get('tan_gamma_pct', 0.0))) / 100.0
    if branch == 'overturn':
        sign = -1.0 if front_single else 1.0
        use_Fj = front_single
    else:
        sign = 1.0 if front_single else -1.0
        use_Fj = not front_single
    return sign * pct, use_Fj


def compute_beta0(p, b_eff_m, H):
    eps = float(p.get('eps_pct', 0.0)) / 100.0
    if H <= 0:
        raise ValueError('组合重心必须高于稳定面，无法计算装载误差角')
    return math.atan(eps * b_eff_m / ((6.0 + 3.0 * eps) * H))


def environment_loads(p, height):
    """Optional wind/braking loads for explicit multi-column grading.

    Returns Fw, Hw, Fj in N together with source notes. Missing inputs mean
    zero wind/braking and are recorded rather than silently treated as textbook
    wind or full braking.
    """
    notes = []
    Fw = 0.0
    Fj = 0.0
    Hw = height
    wind_level = p.get('wind_level')
    if wind_level is not None and p.get('cargo_L') and p.get('cargo_H') and p.get('shape') and p.get('terrain'):
        from . import tables as T
        area = 100.0 * 0.0
        try:
            area = float(p['cargo_L']) * float(p['cargo_H'])
            mu_s = T.mu_s(p['shape'])
            mu_z, _, _ = T.mu_z(p['terrain'], p['d_m'] + p['hg_m'])
            v = T.wind_speed(p['wind_level'])
            Fw = area * mu_s * mu_z * v ** 2 / 1600.0 * 1000.0
            Hw = max(1e-6, p['d_m'] + p['hg_m'] - p['H0_m'])
            notes.append(f'侧风 Fw={Fw/1000:.2f} kN（按教材表 3-2~3-4）')
        except (KeyError, ValueError, TypeError):
            notes.append('侧风参数不完整，按无侧风计算')
    else:
        notes.append('未提供完整风载参数，横坡分级按无侧风计算')
    if all(key in p for key in ('Mj_kNm', 'r_m', 'mu_road', 'n', 'm1_t', 'm2_t')):
        try:
            mass = (float(p['m1_t']) + float(p['m2_t'])) * 1000.0
            axle_mass = mass / (2.0 * int(p['n']))
            mu = float(p['mu_road'])
            Mj = float(p['Mj_kNm']) * 1000.0
            r = float(p['r_m'])
            j = min(2.0 * Mj / (axle_mass * r), mu * g) if axle_mass * r > 0 else 0.0
            j = round(j, 2)
            Fj = mass * j
            notes.append(f'制动惯性力 Fj={Fj/1000:.2f} kN（j={j:.2f} m/s²）')
        except (KeyError, ValueError, TypeError, ZeroDivisionError):
            notes.append('制动参数不完整，按无制动计算')
    else:
        notes.append('未提供完整制动参数，横坡分级按无制动计算')
    return Fw, Hw, Fj, notes


def within_limit(given, limit):
    """Allow only roundoff from radians -> degrees -> percent -> radians."""
    return math.isfinite(limit) and limit >= 0 and abs(given) <= limit + 4 * math.ulp(limit)


def actual_tilt(p, reactions_fn, side, beta0, warn):
    """Solve once in vehicle coordinates. Never substitute a limiting state."""
    alpha = math.atan(p['tan_alpha_pct'] / 100)
    actual = {'alpha_deg': math.degrees(alpha), 'beta0_deg': math.degrees(beta0)}
    try:
        loads, b1, b2, total, iterations, residual = solve_actual_state(
            alpha, reactions_fn, lambda r: beta_from_reactions(r, side, p, warn=warn), beta0)
        if not loads or not all(math.isfinite(value) for value in (*loads.values(), total, b1, b2)):
            raise ValueError('实际反力或倾角无效')
        if min(loads.values()) < -1e-6:
            raise ValueError('给定坡面存在负支反力，超出支承范围')
        actual.update(psi_deg=math.degrees(total), deck_tilt_deg=math.degrees(total-beta0),
                      beta1_deg=math.degrees(b1), beta2_deg=math.degrees(b2),
                      reactions_kN={key: force/1000 for key, force in loads.items()},
                      iterations=iterations, residual_deg=math.degrees(residual),
                      state='已按给定横坡迭代求解')
    except ValueError as exc:
        actual['state'] = f'未求得：{exc}'
    return actual


def log_actual_tilt(log, actual, block):
    valid = actual.get('psi_deg') is not None
    formula = 'ψ实际 = α + β1(α) + β2(α) + β0'
    if not valid:
        log.add('—', '给定横坡下的实际车板倾角', formula, actual['state'], None, '',
                block=block, note='请核对给定工况和支承范围。', level='warn')
        return
    log.add('—', '给定横坡下的实际车板倾角', formula,
            f"α={actual['alpha_deg']:+.3f}°，β1={actual['beta1_deg']:+.3f}°，"
            f"β2={actual['beta2_deg']:+.3f}°，β0={actual['beta0_deg']:+.3f}°",
            round(actual['psi_deg'], 4), '°', block=block,
            note=f"实际车板倾角（不含 β0 等效项）{actual['deck_tilt_deg']:+.4f}°，"
                 f"迭代 {actual['iterations']} 次，残差 {actual['residual_deg']:.2e}°")


def _limits(p, side, reaction_fn, keys, limits, beta0, front_single, direction, finder, warn):
    # The critical-angle search uses a local axis pointing downhill. Circuit
    # IDs and the physical lever arms remain in the vehicle coordinate frame.
    def tilt(loads):
        b1, b2, _, _ = beta_from_reactions(loads, side, p, warn=warn)
        return direction*b1, direction*b2

    branches = {}
    for name, k in (('overturn', K1), ('overload', p['k2'])):
        gamma, brake = branch_gamma(p, front_single, name)
        rfn = reaction_fn(gamma, brake, direction)
        t, critical, _ = finder(rfn, keys, name, limits)
        psi = math.atan(t)
        loads = rfn(t)
        if p['switches']['beta1_mode'] == '严格口径':
            solved = strict_allowable(psi, k, rfn, tilt, beta0)
            if solved['diagnostic']:
                warn(('倾覆' if name == 'overturn' else '悬架超载') + '分支：' + solved['diagnostic'])
        else:
            b1, b2 = tilt(loads)
            base = (psi-beta0)/k
            solved = dict(alpha=base-b1-b2, beta1=b1, beta2=b2, reactions=loads,
                          iterations=1, residual_deg=0.0, allowed_psi=base)
        branches[name] = dict(psi_crit=psi, critical_circuit=critical,
                              critical_reactions_kN={g:v/1000 for g,v in loads.items()},
                              reactions_kN={g:v/1000 for g,v in solved['reactions'].items()},
                              gamma_tan=gamma, use_Fj=brake, k=k, mode=name, **solved)
    valid = branches['overload']['valid'] = min(branches['overload']['reactions'].values()) >= -1e-6
    controlling = 'overload' if valid and branches['overload']['alpha'] < branches['overturn']['alpha'] else 'overturn'
    return branches[controlling]['alpha'], controlling, branches


def compute_grading(p, points, counts, side, mg, H, xg, yg, Fw, Hw, Fj, *,
                    beta0, front_single, overload_limits, eq=None, directional=False):
    """Select the longitudinal envelope per side, then the road's downhill side."""
    switches = p['switches']
    strict = switches['beta1_mode'] == '严格口径'
    beta_warnings = []
    def warn(msg):
        if msg not in beta_warnings:
            beta_warnings.append(msg)

    def reactions(gamma, brake, direction):
        args = (mg, H, xg, yg, gamma, Fj if brake else 0., direction*Fw, Hw)
        if eq is None:
            return triangle_reactions_fn(points, *args)
        return multi_reactions_fn(eq, *args)

    def local_reactions(gamma, brake, direction):
        physical = reactions(gamma, brake, direction)
        return lambda t: physical(direction*t)

    finder = _critical_triangle if eq is None else _critical_generic
    orientations = (front_single,) if front_single is not None else (True, False)
    candidates = {}
    cross = p['tan_alpha_pct']
    directions = (1, -1) if directional else (1,)
    for sign in directions:
        candidates[sign] = min(
            (_limits(p, side, local_reactions, tuple(points), overload_limits, beta0,
                     front, sign, finder, warn) for front in orientations), key=lambda row: row[0])
    if directional and cross:
        direction = -1 if cross < 0 else 1
    else:
        direction = min(candidates, key=lambda d: candidates[d][0])
    alpha, main_name, branches = candidates[direction]
    for branch in branches.values():
        branch['Fj_N'] = Fj if branch['use_Fj'] else 0.
    alpha1, alpha2 = branches['overturn']['alpha'], branches['overload']['alpha']
    main = branches[main_name]
    beta1, beta2 = main['beta1'], main['beta2']
    psik = alpha + beta1 + beta2
    actual_fn = reactions(-p['tan_gamma_pct']/100, True, direction)
    actual = actual_tilt(p, actual_fn, side, direction*beta0, warn)
    alpha_given = math.atan(cross/100)
    side_dict = {
        'method': side.method, 'left_label': side.left_label, 'right_label': side.right_label,
        'left_point_m': list(side.left_point), 'right_point_m': list(side.right_point),
        'b_eff_m': side.b_eff_m, 'b_eff_mm': side.b_eff_m * 1000.0,
        'left_count': side.left_count, 'right_count': side.right_count,
        'left_weights': side.left_weights, 'right_weights': side.right_weights,
    }
    result = {
        'beta0_deg': math.degrees(beta0),
        'beta1_deg': math.degrees(beta1), 'beta2_deg': math.degrees(beta2),
        'ak1_deg': math.degrees(alpha1), 'ak2_deg': math.degrees(alpha2),
        'ak_deg': math.degrees(alpha), 'psik_deg': math.degrees(psik),
        'psi1_deg': math.degrees(branches['overturn']['psi_crit']),
        'psi2_deg': math.degrees(branches['overload']['psi_crit']),
        'main_mode': '倾覆' if main_name == 'overturn' else '悬架超载',
        'main_branch_key': main_name,
        'lateral_ok': 'psi_deg' in actual and within_limit(alpha_given, alpha),
        'alpha_given_deg': math.degrees(alpha_given),
        'actual_psi_deg': actual.get('psi_deg'),
        'actual': actual,
        'branches': branches,
        'calibration': C.calibration_summary(p),
        'beta_warnings': beta_warnings,
        'side': side_dict,
        'triangle_points_m': {k: v for k, v in points.items()},
        'triangle_counts': dict(counts),
        'mode': '严格口径' if strict else '原书口径',
    }
    if directional:
        result['direction'] = '左' if direction == -1 else '右'
        result['directional_limits'] = {
            '左' if sign < 0 else '右': {
                'ak_deg': math.degrees(angle), 'ak1_deg': math.degrees(pair['overturn']['alpha']),
                'ak2_deg': math.degrees(pair['overload']['alpha']),
                'control': control, 'critical_circuit': pair[control]['critical_circuit'],
                'overload_valid': pair['overload']['valid'],
            } for sign, (angle, control, pair) in candidates.items()
        }
    # Level evaluation (same table as standard solver).
    result['low_side'] = low_side_info(p, result, actual)
    evaluation = evaluate(result['ak_deg'], result['psik_deg'],
                          switches.get('eval_boundary', '原书口径'))
    result['level'] = evaluation['level']
    result['level_desc'] = evaluation['desc']
    result['level_advice'] = evaluation['advice']
    if strict:
        reactions_allow = main['reactions']
        result['strict_state'] = {
            'iterations': max(branches['overturn']['iterations'], branches['overload']['iterations']),
            'residual_deg': max(branches['overturn']['residual_deg'], branches['overload']['residual_deg']),
            'method': '联立消元与正向迭代复核',
            'checks': {key: {field: branch[field] for field in
                             ('target_deg', 'forward_deg', 'difference_deg', 'residual_deg', 'diagnostic')}
                       for key, branch in branches.items()},
            'branch': result['main_mode'], 'alpha_k_deg': result['ak_deg'],
            'beta1_deg': result['beta1_deg'], 'beta2_deg': result['beta2_deg'],
            'reactions_kN': {g: v / 1000.0 for g, v in reactions_allow.items()},
            'Rb_kN': reactions_allow.get('B', 0.0) / 1000.0,
            'Rc_kN': reactions_allow.get('C', 0.0) / 1000.0,
        }
    return result


def low_side_info(p, grading=None, actual=None):
    """Explain how the low side and the more heavily loaded circuit are chosen."""
    pct = float(p.get('tan_alpha_pct', 0.0))
    if pct > 0:
        slope_side = '右侧（+y）'
    elif pct < 0:
        slope_side = '左侧（−y）'
    else:
        slope_side = '无横坡'
    reactions = (actual or {}).get('reactions_kN')
    ranking = []
    if reactions:
        total = math.fsum(max(0.0, v) for v in reactions.values())
        ranking = [
            {'group': key, 'force_kN': round(value, 4),
             'share': round(value / total, 4) if total > 0 else 0.0}
            for key, value in sorted(reactions.items(), key=lambda kv: -kv[1])
        ]
    rule = ('低侧 = 横坡正方向一侧（tanα > 0 为右侧 +y，tanα < 0 为左侧 −y）；'
            '多回路/交叉编点时按各回路实际反力比较，反力最大的回路为当前承载较大回路。'
            '实际重载侧只描述当前受力，允许横坡按给定坡向选取，零横坡取左右较小值。')
    result = {
        'given_cross_pct': pct,
        'slope_low_side': slope_side,
        'loaded_circuits': ranking,
        'heaviest_circuit': ranking[0]['group'] if ranking else None,
        'rule': rule,
    }
    if grading and grading.get('side'):
        side = grading['side']
        result['left_label'] = side.get('left_label')
        result['right_label'] = side.get('right_label')
        if reactions:
            rr = math.fsum(reactions.get(k, 0.0) * w for k, w in side.get('right_weights', {}).items())
            rl = math.fsum(reactions.get(k, 0.0) * w for k, w in side.get('left_weights', {}).items())
            result['right_side_reaction_kN'] = round(rr, 4)
            result['left_side_reaction_kN'] = round(rl, 4)
            result['acting_low_side'] = ('右侧（+y）' if rr > rl + 1e-9 else
                                         '左侧（−y）' if rl > rr + 1e-9 else '左右相同')
    return result
