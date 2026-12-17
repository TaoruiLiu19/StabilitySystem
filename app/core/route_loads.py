"""Quasi-static wind, braking and adhesion screen for explicit hydraulic support."""
import math

from config import TABLE_3_2_MU_S, TABLE_3_4_WIND, TERRAIN_DESC
from . import tables
from .plane import polygon_margin
from .suspension_rating import suspension_rating

NO_WIND = '无侧风'
DIRECT_WIND = '输入侧向合力'
BOOK_WIND = '按教材风级估算'
SUPPORT_OK = '悬架反力满足'
ADHESION_OK = '整体附着满足'


def route_number(model, key, label, *, optional=False):
    raw = model.get(key)
    if optional and (raw is None or str(raw).strip() == ''):
        return None
    try:
        if isinstance(raw,bool):
            raise ValueError
        value = float(raw)
        if not math.isfinite(value):
            raise ValueError
    except (TypeError,ValueError):
        raise ValueError(f'{label}：请填写有效数字') from None
    return value


def parse_route_loads(model, stability_height):
    enabled = model.get('route_loads_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('坡面力学校核开关无效')
    if not enabled:
        return None

    mode = model.get('route_wind_mode', NO_WIND)
    if mode not in (NO_WIND,DIRECT_WIND,BOOK_WIND):
        raise ValueError('侧风取值方式无效')
    brake = route_number(model,'route_brake_mps2','制动减速度')
    adhesion = route_number(model,'route_adhesion','道路附着系数',optional=True)
    if adhesion is not None and adhesion <= 0:
        raise ValueError('道路附着系数须大于零')
    force, arm = 0., 0.
    estimate = None
    if mode != NO_WIND:
        arm = route_number(model,'route_wind_height_m','风力作用点高出稳定面')
        if arm < 0:
            raise ValueError('风力作用点高出稳定面不能为负值')
    if mode == DIRECT_WIND:
        force = route_number(model,'route_wind_kN','侧风合力')
        if force <= 0:
            raise ValueError('侧风合力须大于零')
    elif mode == BOOK_WIND:
        area = route_number(model,'route_wind_area_m2','侧向迎风面积')
        shape = model.get('route_wind_shape')
        terrain = model.get('route_wind_terrain')
        level_text = str(model.get('route_wind_level','')).removesuffix('级')
        level = int(level_text) if level_text.isascii() and level_text.isdecimal() and len(level_text)<=2 else None
        if (area <= 0 or not isinstance(shape,str) or shape not in TABLE_3_2_MU_S
                or not isinstance(terrain,str) or terrain not in TERRAIN_DESC or level not in TABLE_3_4_WIND):
            raise ValueError('请核对侧向迎风面积、迎风截面形状、风力等级和风载地面类别')
        speed = tables.wind_speed(level)
        shape_factor = tables.mu_s(shape)
        height_factor, table_height, extrapolated = tables.mu_z(terrain,arm+stability_height)
        force = area * shape_factor * height_factor * speed**2 / 1600
        estimate = {'area_m2':area,'level':level,'speed_mps':speed,'shape':shape,'terrain':terrain,
                    'shape_factor':shape_factor,'height_factor':height_factor,
                    'table_height_m':table_height,'above_table':extrapolated}
    return {'wind_kN':force, 'wind_height_m':arm, 'wind_mode':mode, 'wind_estimate':estimate,
            'brake_mps2':brake, 'adhesion':adhesion}


def suspension_state(eq, point, shares, normal, limit):
    multi = len(eq.counts) >= 4
    margin = polygon_margin(eq.points.values(),point) if multi else None
    if min(shares.values()) < -1e-9 or (multi and margin < -1e-9):
        return '支承范围外'
    if (not multi and min(shares.values()) <= 1e-9) or (multi and margin <= 1e-9):
        return '支承边界'
    if any(share * normal / eq.counts[key] > suspension_rating(limit,key) + 1e-9 * normal for key,share in shares.items()):
        if min(shares.values()) <= 1e-9:
            return '回路卸载并超载'
        return '超过额定载荷'
    if multi and min(shares.values()) <= 1e-9:
        return '有回路卸载'
    return SUPPORT_OK


def _adhesion_state(required, available):
    if available is None:
        return '未填写附着系数'
    return ADHESION_OK if required <= available + 1e-9 else '整体附着不足'


def _case(eq, name, forces, wind, brake, limit, adhesion):
    normal, base, grade, height, arm = forces
    tx,ty = normal*grade[0]+brake,normal*grade[1]+wind
    px,py = base[0]+brake*height/normal,base[1]+wind*arm/normal
    fractions = eq.shares(px,py,normal)
    loads = {key: share*normal for key,share in fractions.items()}
    required = math.hypot(tx,ty)/normal
    return {'name':name, 'projection_m':[px,py], 'wind_kN':wind, 'brake_kN':brake,
            'tangent_kN':math.hypot(tx,ty), 'adhesion_required':required,
            'adhesion_state':_adhesion_state(required,adhesion),
            'support_state':suspension_state(eq,(px,py),fractions,normal,limit),
            'circuits_kN':loads, 'per_suspension_kN':{key:f/eq.counts[key] for key,f in loads.items()}}


def _wind_threshold(eq, forces, brake, direction, limit, adhesion):
    """First loss of contact, suspension capacity or adhesion along a wind ray."""
    normal, base, grade, height, arm = forces
    initial = _case(eq,'',forces,0.,brake,limit,adhesion)
    if initial['support_state'] != SUPPORT_OK:
        return {'wind_kN':0.,'reason':'无侧风时'+initial['support_state']}
    if initial['adhesion_state']=='整体附着不足':
        return {'wind_kN':0.,'reason':'无侧风时整体附着不足'}
    candidates = []
    px,py = initial['projection_m']
    initial_shares = eq.shares(px,py,normal,compression_only=False)
    # Compute the affine slope from a one-metre displacement, avoiding
    # cancellation when the arm is small compared with the normal force.
    shifted = eq.shares(px,py+direction,normal,compression_only=False)
    for key,share in initial_shares.items():
        delta = shifted[key]-share
        if abs(delta) <= 1e-14 or arm == 0.:
            continue
        gradient = delta*arm/normal
        if gradient < 0.:
            candidates.append((share/-gradient,f'{key} 回路卸载'))
        elif gradient > 0.:
            max_share = eq.counts[key]*suspension_rating(limit,key)/normal
            candidates.append((max(0.,max_share-share)/gradient,f'{key} 回路达额定载荷'))
    if adhesion is not None:
        tangential_limit = adhesion*normal
        tx = normal*grade[0]+brake
        ty = normal*grade[1]
        transverse_limit = math.sqrt(max(0., tangential_limit**2-tx**2))
        candidates.append((max(0.,transverse_limit-direction*ty),'达到整体附着极限'))
    if not candidates:
        return {'wind_kN':None,'reason':'已输入条件下无有限边界'}
    force, reason = min(candidates)
    return {'wind_kN':force,'reason':reason}


def calculate_route_loads(spec, eq, mass, height, grade, normal, base, limit):
    wind = spec['wind_kN']
    brake = mass*spec['brake_mps2']
    adhesion = spec['adhesion']
    forces = (normal,base,grade,height,spec['wind_height_m'])
    inputs = [('坡面静载',0.,0.)]
    if brake:
        inputs.append(('仅制动',0.,brake))
    if wind:
        inputs.extend([('向左侧风',-wind,0.),('向右侧风',wind,0.)])
        if brake:
            inputs.extend([('制动与向左侧风',-wind,brake),('制动与向右侧风',wind,brake)])
    cases = [_case(eq,name,forces,w,b,limit,adhesion) for name,w,b in inputs]
    thresholds = []
    if spec['wind_mode'] != NO_WIND:
        for name,direction in (('向左',-1),('向右',1)):
            thresholds.append({'direction':name,**_wind_threshold(eq,forces,brake,direction,limit,adhesion)})
    return {**spec, 'brake_kN':brake, 'cases':cases, 'wind_thresholds':thresholds}
