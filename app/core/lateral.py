"""Generalised lateral-stability grading for explicit and book layouts.

The textbook equations are recovered exactly for the symmetric two-column
three-circuit arrangement.  For staggered three-column, four-column and
side-by-side six-circuit arrangements the same equilibrium equations are
solved for the actual support-resultant triangle (or multi-circuit spring
system), using effective left/right support points for beta1 and beta2.
"""
from dataclasses import dataclass, field
import math

from config import g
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


@dataclass
class LateralResult:
    values: dict = field(default_factory=dict)
    steps: list = field(default_factory=list)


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
    counts = {key: 0 for key in eq.points}
    for x, y, group in layout.positions():
        if group == '-':
            continue
        counts[group] = counts.get(group, 0) + 1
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
    prev_t, prev_s = 0.0, s0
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
        t = 0.0
        for _ in range(1, 401):
            t += step
            if t > max_t:
                break
            val = score(t)
            if val <= 0:
                lo, hi = prev_t, t
                break
            prev_t, prev_s = t, val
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
    last = None
    for iteration in range(1, 201):
        if abs(total) >= math.radians(84.0):
            raise ValueError('横坡与附加倾角合计超出准静态模型范围（84°）')
        reactions = reactions_fn(math.tan(total))
        b1, b2 = beta_fn(reactions)[:2]
        updated = alpha + b1 + b2 + beta0
        residual = abs(updated - total)
        last = (reactions, b1, b2, updated, iteration, residual)
        if residual < 1e-11:
            return reactions, b1, b2, updated, iteration, residual
        # Mild damping prevents oscillation when the tyre/accumulator curve is steep.
        total = 0.5 * total + 0.5 * updated
    raise ValueError(f'给定横坡下的实际车板倾角迭代未收敛（残差 {math.degrees(last[5]):.4g}°）')


def strict_allowable(psi_crit, k, reactions_fn, beta_fn, beta0):
    """Fixed-point solve of alpha_k = (psi_crit - beta0)/k - beta1(alpha_k) - beta2(alpha_k)."""
    if k <= 0:
        raise ValueError('安全系数须大于零')
    base = (psi_crit - beta0) / k
    alpha = base
    last = None
    for iteration in range(1, 201):
        reactions, b1, b2, total, inner, _ = solve_actual_state(alpha, reactions_fn, beta_fn, beta0)
        updated = base - b1 - b2
        residual = abs(updated - alpha)
        last = (alpha, reactions, b1, b2)
        if residual < 1e-11:
            return {
                'alpha': updated, 'beta1': b1, 'beta2': b2,
                'reactions': reactions, 'iterations': iteration,
                'residual_deg': math.degrees(residual),
                'allowed_psi': updated + b1 + b2,
            }
        alpha = 0.5 * alpha + 0.5 * updated
    residual = math.degrees(abs(updated - alpha)) if last else float('nan')
    raise ValueError(f'严格口径迭代未收敛（残差 {residual:.4g}°）')


def original_allowable(psi_crit, k, reactions_at_crit, side, p, beta0, warn=None):
    b1, b2, _, _ = beta_from_reactions(reactions_at_crit, side, p, warn=warn)
    alpha = (psi_crit - beta0) / k - b1 - b2
    return {'alpha': alpha, 'beta1': b1, 'beta2': b2,
            'reactions': reactions_at_crit, 'iterations': 1, 'residual_deg': 0.0,
            'allowed_psi': alpha + b1 + b2}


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


def grade_support_name(mode):
    return mode


def compute_grading(p, points, counts, side, mg, H, xg, yg,
                    Fw, Hw, Fj, *, beta0=None, front_single=None,
                    reactions_fn_factory=None, critical_finder=None,
                    overload_limits=None, log=None, explicit_branch=True):
    """Compute alpha_k/psi_k/beta and actual tilt for a support system.

    points/counts describe the equivalent three-point triangle for textbook
    and staggered layouts.  For multi-circuit models pass custom reaction and
    critical-tilt functions.
    """
    if beta0 is None:
        beta0 = compute_beta0(p, side.b_eff_m, H)
    switches = p.get('switches') or {}
    strict = switches.get('beta1_mode') == '严格口径'
    if explicit_branch:
        fp = p.get('_front_single')
    beta_warnings = []
    def warn(msg):
        if msg not in beta_warnings:
            beta_warnings.append(msg)
    keys = tuple(points)
    if reactions_fn_factory is None:
        def reaction_fn_for(gamma_tan, Fj_use):
            return triangle_reactions_fn(points, mg, H, xg, yg, gamma_tan, Fj_use, Fw, Hw)
    else:
        def reaction_fn_for(gamma_tan, Fj_use):
            return reactions_fn_factory(gamma_tan, Fj_use)
    if overload_limits is None:
        base_limit = float(p.get('suspension_limit_kN', p.get('Nmax_kN', 0.0) / 2.0))
        kc = float(p.get('kc', 1.0))
        overload_limits = {key: counts[key] * base_limit * kc * 1000.0 for key in keys}

    branches = {}
    for name, k, mode in (('overturn', float(p.get('k1', 1.0)), 'overturn'),
                          ('overload', float(p.get('k2', 1.0)), 'overload')):
        gamma_tan, use_Fj = branch_gamma(p, front_single if front_single is not None else True, name)
        Fj_use = Fj if use_Fj else 0.0
        rfn = reaction_fn_for(gamma_tan, Fj_use)
        if critical_finder is not None:
            t_crit, critical, r_crit_0 = critical_finder(rfn, keys, mode, overload_limits, gamma_tan, Fj_use)
        else:
            t_crit, critical, r_crit_0 = _critical_triangle(rfn, keys, mode, overload_limits)
        psi_crit = math.atan(t_crit)
        r_crit = rfn(t_crit)
        if strict:
            solved = strict_allowable(psi_crit, k, rfn, lambda r: beta_from_reactions(r, side, p, warn=warn), beta0)
        else:
            solved = original_allowable(psi_crit, k, r_crit, side, p, beta0, warn=warn)
        branches[name] = {
            'psi_crit': psi_crit, 'critical_circuit': critical,
            'critical_reactions_kN': {g: v / 1000.0 for g, v in r_crit.items()},
            'reactions_kN': {g: v / 1000.0 for g, v in solved['reactions'].items()},
            'gamma_tan': gamma_tan, 'use_Fj': use_Fj, 'Fj_N': Fj_use,
            'k': k, 'mode': mode, **solved,
        }

    alpha1, alpha2 = branches['overturn']['alpha'], branches['overload']['alpha']
    valid2 = True
    if min(branches['overload']['reactions'].values()) < -1e-6:
        valid2 = False
    if valid2 and alpha2 < alpha1:
        main_name, alpha = 'overload', alpha2
    else:
        main_name, alpha = 'overturn', alpha1
    main = branches[main_name]
    # Actual reactions and betas at the governing allowable state.
    rfn_main = reaction_fn_for(main['gamma_tan'], main['Fj_N'])
    if strict:
        for b in branches.values():
            rfn_b = reaction_fn_for(b['gamma_tan'], b['Fj_N'])
            r_allow_b = rfn_b(math.tan(b['alpha'] + b['beta1'] + b['beta2'] + beta0))
            bb1, bb2, _, _ = beta_from_reactions(r_allow_b, side, p, warn=warn)
            b['beta1'], b['beta2'] = bb1, bb2
            b['allowed_psi'] = b['alpha'] + bb1 + bb2
        main = branches[main_name]
        alpha = main['alpha']
        beta1, beta2 = main['beta1'], main['beta2']
        reactions_allow = rfn_main(math.tan(alpha + beta1 + beta2 + beta0))
    else:
        beta1, beta2 = main['beta1'], main['beta2']
        reactions_allow = rfn_main(math.tan(alpha + beta1 + beta2 + beta0))
    psik = alpha + beta1 + beta2

    # Actual deck tilt at the user-specified road cross slope, using the
    # actual user longitudinal slope and braking load (not the worst-case branch).
    alpha_given = math.atan(float(p.get('tan_alpha_pct', 0.0)) / 100.0)
    try:
        actual_gamma = -float(p.get('tan_gamma_pct', 0.0)) / 100.0
        actual_fn = reaction_fn_for(actual_gamma, Fj)
        r_act, ab1, ab2, atotal, iters, residual = solve_actual_state(
            alpha_given, actual_fn, lambda r: beta_from_reactions(r, side, p, warn=warn), beta0)
        actual = {
            'alpha_deg': math.degrees(alpha_given),
            'beta1_deg': math.degrees(ab1), 'beta2_deg': math.degrees(ab2),
            'psi_deg': math.degrees(alpha_given + ab1 + ab2 + beta0),
            'deck_tilt_deg': math.degrees(alpha_given + ab1 + ab2),
            'reactions_kN': {g: v / 1000.0 for g, v in r_act.items()},
            'iterations': iters, 'residual_deg': math.degrees(residual),
            'state': '已按给定横坡迭代求解',
        }
    except ValueError as exc:
        actual = {'alpha_deg': math.degrees(alpha_given), 'state': f'未求得：{exc}'}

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
        'lateral_ok': math.atan(abs(float(p.get('tan_alpha_pct', 0.0))) / 100.0) <= alpha,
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
    # Level evaluation (same table as standard solver).
    result['low_side'] = low_side_info(p, result, actual)
    evaluation = evaluate(result['ak_deg'], result['psik_deg'],
                          switches.get('eval_boundary', '原书口径'))
    result['level'] = evaluation['level']
    result['level_desc'] = evaluation['desc']
    result['level_advice'] = evaluation['advice']
    if strict:
        result['strict_state'] = {
            'iterations': max(branches['overturn']['iterations'], branches['overload']['iterations']),
            'residual_deg': max(branches['overturn']['residual_deg'], branches['overload']['residual_deg']),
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
    if pct > 1e-12:
        slope_side = '右侧（+y）'
    elif pct < -1e-12:
        slope_side = '左侧（−y）'
    else:
        slope_side = '无横坡；按最不利右侧（+y）校核'
    reactions = None
    if isinstance(actual, dict) and actual.get('reactions_kN'):
        reactions = actual['reactions_kN']
    elif grading and grading.get('branches'):
        main = grading.get('main_branch_key', 'overturn')
        reactions = grading['branches'][main].get('allowable_reactions_kN')
        if not reactions:
            reactions = grading['branches'][main].get('reactions_kN')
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
            '若风载、重心偏心或支承不对称使承载较大回路与几何低侧不一致，以反力较大者为控制侧。')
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
