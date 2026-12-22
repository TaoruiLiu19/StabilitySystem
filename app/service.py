"""Shared model conversion and calculation service for local clients."""
import math
from dataclasses import asdict
from app.core.stability import StabilitySolver
from app.core.hydraulic_layout import HydraulicLayout, calculate_hydraulic_layout, circuit_groups
from app.core.collapse_contact import parse_mechanical_stops
from app.core.plane import convex_hull
from app.core.route_loads import parse_route_loads
from app.core.route_sections import parse_route_sections
from app.core.suspension_rating import parse_suspension_ratings
from app.core import calibration as CAL
from app.project_file import check_project
from config import TABLE_3_2_MU_S, TABLE_3_4_WIND, TERRAIN_DESC

NUMBERS = 'm1_t cargo_L cargo_W cargo_H hg_m m2_t d_m H2_m H0_m a_m b_m Nmax_kN D_mm hyd_c hyd_lambda dmin_m s_tyre_m q_tyre Kp_mm_per_kN tyre_rated_kN p0_MPa V0_L i_acc Mj_kNm mu_road r_m tan_gamma_pct tan_alpha_pct eps_pct k1 k2 kc xg_mm yg_mm'.split()
INTEGERS = 'n n1 n2'.split()
NONPOSITIVE_ALLOWED = set('H0_m hyd_c s_tyre_m tan_gamma_pct tan_alpha_pct eps_pct xg_mm yg_mm'.split())
STANDARD_MODES = ('三点·一点在前两点在后', '三点·两点在前一点在后')
CASE_DOCUMENT_FIELDS = (
    ('case_revision', '方案编号与版次'),
    ('case_cargo_source', '货物资料'),
    ('vehicle_name', '挂车型号与配置'),
    ('case_vehicle_source', '车辆与限值资料'),
    ('case_road_source', '道路勘测资料'),
)
MAX_CASE_DOCUMENT_LENGTH = 160

CURVE_REPLACES = {
    'Kp_mm_per_kN': ('tyre_curve', 1.0),
    'hyd_c': ('hydraulic_pressure_curve', 0.0),
    'hyd_lambda': ('hydraulic_pressure_curve', 1.0),
    'p0_MPa': ('accumulator_pv_curve', 1.0),
}


def _has_curve(model, key):
    value = model.get(key)
    if isinstance(value, str):
        return bool(value.strip())
    return isinstance(value, (list, tuple)) and len(value) > 0

def _case_metadata(model):
    case = {key: str(model.get(key, '—')) for key in ('case_name', 'case_section', 'case_date', 'case_author')}
    for key, label in CASE_DOCUMENT_FIELDS:
        value = model.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or any(ord(character)<32 or 0xD800<=ord(character)<=0xDFFF
                                             or ord(character) in (0xFFFE,0xFFFF) for character in value):
            raise ValueError(f'{label}请填写一行文字')
        value = value.strip()
        if len(value)>MAX_CASE_DOCUMENT_LENGTH:
            raise ValueError(f'{label}最多 {MAX_CASE_DOCUMENT_LENGTH} 个字')
        if value:
            case[key] = value
    if isinstance(model.get('training_case'), str) and model['training_case'].strip():
        case['case_name'] = f"练习 · {case['case_name']}"
        case['training'] = True
    return case

def _explicit_columns(model):
    columns = str(model.get('column_count', '2')).removesuffix('纵列')
    if columns not in ('2', '3', '4'):
        raise ValueError('悬架纵列数须为 2、3 或 4')
    explicit = model.get('explicit_layout', False)
    if not isinstance(explicit, bool):
        raise ValueError('逐悬架编点设置无效')
    if columns != '2' or explicit or len(circuit_groups(model))>3:
        return int(columns)
    return None

def _trailer_outline(model, axles, pitch, track):
    enabled = model.get('trailer_outline_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('实测挂车外廓设置无效')
    if not enabled:
        return None
    fields = (
        ('trailer_front_overhang_m', '首轴至车头外缘'),
        ('trailer_rear_overhang_m', '末轴至车尾外缘'),
        ('trailer_outline_width_m', '挂车外廓宽度'),
    )
    values = []
    for key, label in fields:
        try:
            value = float(model[key])
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError(f'{label}：请填写有效数值') from None
        if isinstance(model[key], bool) or not math.isfinite(value * 1000) or value < 0:
            raise ValueError(f'{label}：请填写非负的有效数值')
        values.append(value)
    front, rear, width = values
    if width <= 0 or width < track - 1e-9:
        raise ValueError('挂车外廓宽度须为正数，且不小于最外两纵列中心距')
    half_axle_span = (axles - 1) * pitch / 2
    outline = (-(half_axle_span + front) * 1000, -width * 500,
               (half_axle_span + rear) * 1000, width * 500)
    if not math.isfinite(outline[2] - outline[0]):
        raise ValueError('挂车外廓总长超出可绘图范围')
    return outline


def parse_model(model):
    columns = _explicit_columns(model)
    if columns is not None:
        return parse_hydraulic_model(model, columns)
    p = {}
    for key in NUMBERS + INTEGERS:
        if model.get('acc_on') is False and key in ('D_mm','hyd_c','hyd_lambda','p0_MPa','V0_L','i_acc'):
            continue
        try:
            if isinstance(model[key],bool):
                raise ValueError
            value = float(model[key])
        except (KeyError, TypeError, ValueError):
            if key in CURVE_REPLACES and _has_curve(model, CURVE_REPLACES[key][0]):
                p[key] = CURVE_REPLACES[key][1]
                continue
            raise ValueError(f'{key}: 请填写有效数字') from None
        if not math.isfinite(value) or (key not in NONPOSITIVE_ALLOWED and value <= 0):
            raise ValueError(f'{key}: 数值必须有限且符合正数要求')
        if key in INTEGERS and not value.is_integer():
            raise ValueError(f'{key}: 必须是整数')
        p[key] = int(value) if key in INTEGERS else value
    if p['n1'] + p['n2'] != p['n']:
        raise ValueError('编点轴数 n1 + n2 必须等于总轴数 n')
    if min(p['k1'],p['k2']) < 1:
        raise ValueError('倾覆安全系数和悬架超载安全系数不得小于 1')
    if p['yg_mm'] != 0:
        raise ValueError('当前计算模型未计入横向重心偏移，yg 必须为 0')
    if any(not p[k].is_integer() for k in ('q_tyre', 'i_acc') if k in p):
        raise ValueError('单悬架轮胎数和共用储能器悬架数必须为整数')
    for key in ('mode', 'shape', 'terrain', 'acc_on'):
        if key not in model:
            raise ValueError(f'{key}: 缺少参数')
        p[key] = model[key]
    if p['mode'] not in STANDARD_MODES:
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
    except (KeyError, ValueError, TypeError):
        raise ValueError('风力等级无效') from None
    if p['wind_level'] not in TABLE_3_4_WIND:
        raise ValueError('风力等级不在支持范围内')
    p['manual_points'] = _manual_support_points(model, p['b_m']) if model.get('manual') else None
    p['switches'] = {'beta1_mode': model.get('beta1_mode', '严格口径'), 'eval_boundary': model.get('eval_boundary', '原书口径')}
    if any(v not in ('原书口径', '严格口径') for v in p['switches'].values()):
        raise ValueError('计算口径无效')
    p['trailer_outline_mm'] = _trailer_outline(model, p['n'], p['a_m'], p['b_m'])
    p['case'] = _case_metadata(model)
    p['calibration'] = CAL.parse_calibration(model)
    return p

def _hydraulic_number(model, key, label):
    try:
        if isinstance(model[key],bool):
            raise ValueError
        value = float(model[key])
    except (KeyError, TypeError, ValueError):
        raise ValueError(f'{label}：请填写有效数字') from None
    if not math.isfinite(value) or (key not in NONPOSITIVE_ALLOWED and value <= 0):
        raise ValueError(f'{label}：请填写有效数值')
    return value

def _layout_dimensions(model):
    n = _hydraulic_number(model, 'n', '挂车轴数')
    pitch = _hydraulic_number(model, 'a_m', '相邻轴距')
    if not n.is_integer():
        raise ValueError('挂车轴数须为整数')
    return int(n), pitch

def _manual_support_points(model, spacing):
    try:
        if any(isinstance(model.get('mp_'+k),bool) for k in ('xA','yA','xB','yB','xC','yC')):
            raise ValueError
        points = {key: float(model['mp_'+key]) for key in ('xA','yA','xB','yB','xC','yC')}
    except (KeyError, ValueError, TypeError):
        raise ValueError('手工编点坐标必须为有限数字') from None
    if not all(math.isfinite(value) for value in points.values()):
        raise ValueError('手工编点坐标必须为有限数字')
    if (abs(points['yA'])>1e-6 or abs(points['xB']-points['xC'])>1e-6
            or abs(points['yB']+points['yC'])>1e-6 or points['yC']<=0):
        raise ValueError('手工编点须对称。A 点横向为 0，B、C 两点纵向相同，横向等距分居两侧，C 点在右侧。')
    if abs(points['yC']*2-spacing*1000)>1e-6:
        raise ValueError('手工编点的 B、C 间距必须与挂车纵列距一致')
    if abs(points['xA']-points['xC'])<1e-6:
        raise ValueError('手工编点不能共线。A 点纵向位置须与 B、C 两点不同。')
    expected = STANDARD_MODES[0 if points['xA']>points['xB'] else 1]
    if model.get('mode',expected)!=expected:
        raise ValueError(f'手工编点前后方向与编点方式不符，按当前坐标应选「{expected}」')
    return points

def check_manual_layout(model):
    if _explicit_columns(model) is not None or model.get('manual') is not True:
        raise ValueError('此检查适用于手工输入的标准三点编点')
    _manual_support_points(model,_hydraulic_number(model,'b_m','左右纵列距'))
    return {'valid':True}

def check_beam_input(model):
    """Run the same longitudinal analysis before later input groups are filled."""
    from app.core.beam import calculate_beam
    from app.core.calcstep import CalcLog

    if model.get('beam_enabled') is not True:
        raise ValueError('请先启用挂车受力与变形计算')
    axles, pitch = _layout_dimensions(model)
    p = {'n':axles, 'a_m':pitch, 'm1_t':_hydraulic_number(model,'m1_t','货物质量')}
    columns = _explicit_columns(model)
    if columns is not None:
        layout = HydraulicLayout.from_model(model,columns,axles,pitch)
        p['hydraulic_layout'] = layout
        if layout.springs:
            fields = {'m2_t':'挂车质量','xg_mm':'重心纵向偏移','yg_mm':'重心横向偏移'}
            p.update({key:_hydraulic_number(model,key,label) for key,label in fields.items()})
    else:
        if model.get('manual'):
            p['manual_points'] = _manual_support_points(model,_hydraulic_number(model,'b_m','左右纵列距'))
        p['mode'] = model.get('mode')
        if p['mode'] not in STANDARD_MODES:
            raise ValueError('请选择标准三点编点方式')
        n1 = _hydraulic_number(model,'n1','一点组轴数')
        n2 = _hydraulic_number(model,'n2','两点组轴数')
        if not (n1.is_integer() and n2.is_integer() and n1+n2==axles):
            raise ValueError('两组轴数须为正整数，且合计等于总轴数')
        p.update(n1=int(n1), n2=int(n2))
    calculate_beam(p,model,CalcLog())
    return {'valid':True}

def preview_hydraulic_layout(model):
    columns = _explicit_columns(model)
    if columns is None:
        raise ValueError('编点检查适用于逐悬架编点')
    n, pitch = _layout_dimensions(model)
    layout = HydraulicLayout.from_model(model, columns, n, pitch)
    equilibrium = layout.equilibrium()
    parse_mechanical_stops(model, layout)
    if model.get('circuit_suspension_limits_kN') is not None:
        default = _hydraulic_number(model,'suspension_limit_kN','单悬架额定载荷')
        parse_suspension_ratings(model['circuit_suspension_limits_kN'],equilibrium.points,default)
    outline = _trailer_outline(model, n, pitch, layout.column_y[-1] - layout.column_y[0])
    return {
        'station_x_m': layout.station_x,
        'column_y_m': layout.column_y,
        'circuits': [{'group': group, 'x_m': x, 'y_m': y, 'count': equilibrium.counts[group]}
                     for group, (x, y) in equilibrium.points.items()],
        'footprint_m': convex_hull(equilibrium.points.values()),
        'trailer_outline_mm': outline,
    }

def parse_hydraulic_model(model, columns):
    labels = {'m1_t': '货物质量', 'm2_t': '挂车质量', 'd_m': '车板上表面离地高度',
              'hg_m': '货物重心高出车板', 'H2_m': '挂车重心离地高度', 'H0_m': '稳定面离地高度',
              'xg_mm': '重心纵向偏移', 'yg_mm': '重心横向偏移',
              'tan_gamma_pct': '道路纵坡', 'tan_alpha_pct': '道路横坡', 'suspension_limit_kN': '单悬架额定载荷'}
    p = {key: _hydraulic_number(model, key, label) for key, label in labels.items()}
    if p['H0_m'] < 0:
        raise ValueError('稳定面离地高度不能为负数')
    p['n'], p['a_m'] = _layout_dimensions(model)
    p['hydraulic_layout'] = HydraulicLayout.from_model(model, columns, p['n'], p['a_m'])
    groups = circuit_groups(model)
    ratings = parse_suspension_ratings(model.get('circuit_suspension_limits_kN'),
                                       groups,p['suspension_limit_kN'])
    if isinstance(ratings,dict):
        p['circuit_limits_kN'] = ratings
    y = p['hydraulic_layout'].column_y
    p['trailer_outline_mm'] = _trailer_outline(model, p['n'], p['a_m'], y[-1] - y[0])
    p['mechanical_stops'] = parse_mechanical_stops(model,p['hydraulic_layout'])
    p['route_loads'] = parse_route_loads(model, p['H0_m'])
    p['route_sections'] = parse_route_sections(model,p['route_loads'],p['H0_m'])
    # Optional stability-grading parameters for explicit layouts.  Old models
    # without these fields retain textbook-common defaults so they still run.
    defaults = {'eps_pct': 20.0, 'k1': 3.0, 'k2': 1.0, 'kc': 1.15}
    for key, fallback in defaults.items():
        raw = model.get(key, fallback)
        try:
            if isinstance(raw, bool) or raw is None or raw == '':
                raise ValueError
            value = float(raw)
        except (TypeError, ValueError):
            raise ValueError(f'{key}：请填写有效数字') from None
        if not math.isfinite(value) or value < 0 or (key in ('k1','k2') and value < 1):
            raise ValueError(f'{key}：数值无效')
        p[key] = value
    beta_mode = model.get('beta1_mode', '严格口径')
    eval_mode = model.get('eval_boundary', '原书口径')
    if beta_mode not in ('原书口径', '严格口径') or eval_mode not in ('原书口径', '严格口径'):
        raise ValueError('计算口径无效')
    p['switches'] = {'beta1_mode': beta_mode, 'eval_boundary': eval_mode}
    p['calibration'] = CAL.parse_calibration(model)
    # Tyre/accumulator characteristics used by beta1/beta2 in grading.
    p.setdefault('q_tyre', 4)
    p.setdefault('Kp_mm_per_kN', 1.25)
    p.setdefault('tyre_rated_kN', 45.0)
    p['acc_on'] = bool(model.get('acc_on', False))
    if p['acc_on']:
        needed = {'p0_MPa': '气囊初内压', 'V0_L': '储能器容积', 'D_mm': '液压缸柱塞直径',
                  'hyd_c': '油压常数项', 'hyd_lambda': '油压系数', 'i_acc': '共用储能器悬架数'}
        for key, label in needed.items():
            raw = model.get(key)
            if raw is None or raw == '' or isinstance(raw, bool):
                if key in CURVE_REPLACES and _has_curve(model, CURVE_REPLACES[key][0]):
                    p[key] = CURVE_REPLACES[key][1]
                    continue
                raise ValueError(f'{label}：启用储能器参与横坡分级时请填写')
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise ValueError(f'{label}：请填写有效数字') from None
            if not math.isfinite(value) or (key != 'hyd_c' and value <= 0):
                raise ValueError(f'{label}：请填写有效数值')
            p[key] = int(value) if key == 'i_acc' else value
    # Optional environment inputs for explicit grading.
    for key in ('q_tyre', 'Kp_mm_per_kN', 'tyre_rated_kN'):
        if model.get(key) not in (None, ''):
            raw = model[key]
            try:
                if isinstance(raw, bool): raise ValueError
                value = float(raw)
            except (TypeError, ValueError):
                raise ValueError(f'{key}：请填写有效数字') from None
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f'{key}：须为正数')
            p[key] = int(value) if key == 'q_tyre' else value
    optional_text = ('shape',)
    for key in optional_text:
        if isinstance(model.get(key), str) and model[key].strip():
            p[key] = model[key].strip()
    optional_numbers = {
        'cargo_L': '货物长度', 'cargo_W': '货物宽度', 'cargo_H': '货物高度',
        'wind_level': '风力等级', 'Mj_kNm': '车轮制动力矩', 'r_m': '车轮动力半径',
        'mu_road': '道路附着系数',
    }
    for key, label in optional_numbers.items():
        raw = model.get(key)
        if raw in (None, ''):
            continue
        try:
            if isinstance(raw, bool): raise ValueError
            value = float(str(raw).replace('级', '')) if key == 'wind_level' else float(raw)
        except (TypeError, ValueError):
            raise ValueError(f'{label}：请填写有效数字') from None
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f'{label}：须为正数')
        p[key] = int(value) if key == 'wind_level' else value
    if isinstance(model.get('terrain'), str) and model['terrain'].strip():
        p['terrain'] = model['terrain'].strip()
    p['_grading_enabled'] = True
    p['case'] = _case_metadata(model)
    return p

def calculate_raw(model):
    check_project(model)
    p = parse_model(model)
    out = calculate_hydraulic_layout(p) if 'hydraulic_layout' in p else StabilitySolver(p).run()
    enabled = model.get('beam_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('挂车受力与变形开关必须为布尔值')
    if enabled:
        from app.core.beam import calculate_beam
        out['results']['structural'] = calculate_beam(p, model, out['steps'])
    from app.core.assessment import assessment
    r = out['results']
    r['assessment'] = assessment(p,r,out['warns'])
    if 'level' in r:
        r['level_advice'] = r['assessment']['advice']
    return p, out

def calculate(model):
    _, out = calculate_raw(model)
    return serialize_result(out)

def serialize_result(out):
    def clean(v):
        if isinstance(v, float) and not math.isfinite(v): return None
        if isinstance(v, dict): return {k: clean(x) for k, x in v.items()}
        if isinstance(v, list): return [clean(x) for x in v]
        return v
    return clean({'results': out['results'], 'warnings': out['warns'], 'steps': [asdict(x) for x in out['steps']]})
