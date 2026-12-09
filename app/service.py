"""Shared model conversion and calculation service for local clients."""
import math
from dataclasses import asdict
from app.core.stability import StabilitySolver
from config import TABLE_3_2_MU_S, TABLE_3_4_WIND, TERRAIN_DESC

NUMBERS = 'm1_t cargo_L cargo_W cargo_H hg_m m2_t d_m H2_m H0_m a_m b_m Nmax_kN D_mm hyd_c hyd_lambda dmin_m s_tyre_m q_tyre Kp_mm_per_kN tyre_rated_kN p0_MPa V0_L i_acc Mj_kNm mu_road r_m tan_gamma_pct tan_alpha_pct eps_pct k1 k2 kc xg_mm yg_mm'.split()
INTEGERS = 'n n1 n2'.split()
NONPOSITIVE_ALLOWED = set('H0_m hyd_c s_tyre_m tan_gamma_pct tan_alpha_pct eps_pct xg_mm yg_mm'.split())

def parse_model(model):
    # The legacy solver assumes two longitudinal suspension rows. Never silently
    # apply it to a model that explicitly specifies a wider arrangement.
    columns = model.get('column_count', '2')
    if str(columns) not in ('2', '2纵列'):
        raise ValueError('当前版本只支持两纵列计算，三纵列和四纵列计算尚未完成验证')
    p = {}
    for key in NUMBERS + INTEGERS:
        try:
            value = float(model[key])
        except (KeyError, TypeError, ValueError):
            raise ValueError(f'{key}: 请填写有效数字') from None
        if not math.isfinite(value) or (key not in NONPOSITIVE_ALLOWED and value <= 0):
            raise ValueError(f'{key}: 数值必须有限且符合正数要求')
        if key in INTEGERS and not value.is_integer():
            raise ValueError(f'{key}: 必须是整数')
        p[key] = int(value) if key in INTEGERS else value
    if p['n1'] + p['n2'] != p['n']:
        raise ValueError('编点轴数 n1 + n2 必须等于总轴数 n')
    if p['yg_mm'] != 0:
        raise ValueError('当前计算模型未计入横向重心偏移，yg 必须为 0')
    if any(not p[k].is_integer() for k in ('q_tyre', 'i_acc')):
        raise ValueError('单悬架轮胎数和共用储能器悬架数必须为整数')
    for key in ('mode', 'shape', 'terrain', 'acc_on'):
        if key not in model:
            raise ValueError(f'{key}: 缺少参数')
        p[key] = model[key]
    if p['mode'] not in ('三点·一点在前两点在后', '三点·两点在前一点在后'):
        raise ValueError('目前仅支持两种三点支承；四点支承与长货车组尚未完成验证')
    if p['shape'] not in TABLE_3_2_MU_S or p['terrain'] not in TERRAIN_DESC:
        raise ValueError('货物截面形状或地面粗糙度类别无效')
    if not isinstance(p['acc_on'], bool) or not isinstance(model.get('manual', False), bool):
        raise ValueError('储能器和手工编点必须为布尔值')
    if p['H0_m'] < 0 or p['s_tyre_m'] < 0 or p['eps_pct'] < 0:
        raise ValueError('稳定面高度、轮胎下沉量和装载误差不能为负数')
    if (p['m1_t'] * (p['d_m'] + p['hg_m']) + p['m2_t'] * p['H2_m']) / (p['m1_t'] + p['m2_t']) <= p['H0_m']:
        raise ValueError('组合重心必须高于稳定面，请检查高度参数')
    try:
        p['wind_level'] = int(str(model['wind_level']).replace('级', ''))
        p['manual_points'] = {k: float(model['mp_'+k]) for k in ('xA','yA','xB','yB','xC','yC')} if model.get('manual') else None
    except (KeyError, ValueError, TypeError):
        raise ValueError('风级或手工编点参数无效') from None
    if p['wind_level'] not in TABLE_3_4_WIND:
        raise ValueError('风力等级不在支持范围内')
    if p['manual_points'] and not all(math.isfinite(v) for v in p['manual_points'].values()):
        raise ValueError('手工编点坐标必须为有限数字')
    if p['manual_points']:
        mp = p['manual_points']
        if abs(mp['yA']) > 1e-6 or abs(mp['xB'] - mp['xC']) > 1e-6 or abs(mp['yB'] + mp['yC']) > 1e-6 or mp['yC'] <= 0:
            raise ValueError('当前几何公式仅支持对称三点布置：yA=0、xB=xC、yB=-yC 且 yC>0')
        if abs(mp['yC'] * 2 - p['b_m'] * 1000) > 1e-6:
            raise ValueError('手工编点的 B、C 间距必须与挂车纵列距一致')
        if abs(mp['xA'] - mp['xC']) < 1e-6:
            raise ValueError('手工编点不能共线')
    p['switches'] = {'beta1_mode': model.get('beta1_mode', '原书口径'), 'eval_boundary': model.get('eval_boundary', '原书口径')}
    if any(v not in ('原书口径', '严格口径') for v in p['switches'].values()):
        raise ValueError('计算口径无效')
    p['case'] = {k: str(model.get(k, '—')) for k in ('case_name', 'case_section', 'case_date', 'case_author')}
    return p

def calculate_raw(model):
    p = parse_model(model)
    out = StabilitySolver(p).run()
    enabled = model.get('beam_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('挂车受力与变形开关必须为布尔值')
    if enabled:
        from app.core.beam import calculate_beam
        out['results']['structural'] = calculate_beam(p, model, out['steps'])
    return p, out

def calculate(model):
    _, out = calculate_raw(model)
    def clean(v):
        if isinstance(v, float) and not math.isfinite(v): return None
        if isinstance(v, dict): return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list): return [clean(x) for x in v]
        return v
    return clean({'results': out['results'], 'warnings': out['warns'], 'steps': [asdict(x) for x in out['steps']]})
