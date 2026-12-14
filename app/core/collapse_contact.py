"""Rigid-deck loss of one hydraulic circuit and first mechanical contact.

Coordinates lie in the initial stability plane. Only the failed circuit's
confirmed travel stops take part. Road-normal reactions act at the projected
points after the deck rotates about the two surviving circuit resultants.
"""
import math

from .plane import convex_hull, cross, difference, dot, triangle_shares
from .suspension_rating import suspension_rating


def _optional_number(value, label, *, zero_allowed=False):
    if isinstance(value, str):
        value = value.strip()
    if value is None or value == '':
        return None
    try:
        if isinstance(value, bool):
            raise ValueError
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        raise ValueError(f'{label}：请填写有效数字') from None
    if not math.isfinite(value) or value < 0 or (value == 0 and not zero_allowed):
        raise ValueError(f'{label}：数值超出范围')
    return value


def _apply_stop_properties(rows, stops, *, allow_stiffness):
    if rows is None:
        return []
    if not isinstance(rows,list):
        raise ValueError('分位置限位参数须为列表')
    by_position = {(stop['axle'],stop['column']):stop for stop in stops}
    applied = []
    seen = set()
    for row in rows:
        if not isinstance(row,dict):
            raise ValueError('分位置限位参数格式无效')
        axle, column = row.get('axle'), row.get('column')
        if type(axle) is not int or type(column) is not int:
            raise ValueError('分位置限位参数须选择轴线和纵列')
        location = (axle,column)
        label = f'第 {axle} 轴线第 {column} 纵列限位'
        if location in seen:
            raise ValueError(f'{label}重复填写')
        if location not in by_position:
            raise ValueError(f'{label}须位于启用悬架且已知下沉量的位置')
        seen.add(location)
        limit = _optional_number(row.get('limit_kN'),f'{label}允许载荷')
        stiffness = (_optional_number(row.get('stiffness_kN_mm'),f'{label}等效刚度')
                     if allow_stiffness else None)
        properties = {key:value for key,value in (('limit_kN',limit),('stiffness_kN_mm',stiffness)) if value is not None}
        if properties:
            by_position[location].update(properties)
            applied.append({'axle':axle,'column':column,**properties})
    return applied


def requested_settled_analysis(config):
    return config.get('stiffness_kN_mm') is not None or any('stiffness_kN_mm' in stop for stop in config['stops'])


def parse_mechanical_stops(model, layout):
    enabled = model.get('collapse_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('塌点机械限位开关无效')
    if not enabled:
        return None

    default_gap = _optional_number(model.get('collapse_gap_mm'), '统一限位下沉量', zero_allowed=True)
    limit = _optional_number(model.get('collapse_stop_limit_kN'), '单处机械限位允许载荷')
    stiffness = (_optional_number(model.get('collapse_stop_stiffness_kN_mm'),'单处限位等效刚度')
                 if layout.springs else None)
    overrides = model.get('collapse_stop_grid')
    if overrides is None:
        overrides = [[None] * len(layout.column_y) for _ in layout.station_x]
    if not isinstance(overrides, list) or len(overrides) != len(layout.station_x) or any(
        not isinstance(row, list) or len(row) != len(layout.column_y) for row in overrides
    ):
        raise ValueError('限位下沉量表的轴线与纵列须与悬架布置一致')
    stops = []
    unknown = []
    for i, row in enumerate(layout.grid):
        for j, group in enumerate(row):
            if group == '-':
                continue
            raw = overrides[i][j]
            if isinstance(raw, str) and raw.strip() == '-':
                continue
            gap = _optional_number(raw, f'第 {i + 1} 轴线第 {j + 1} 纵列的限位下沉量', zero_allowed=True)
            gap = default_gap if gap is None else gap
            point = {'axle': i + 1, 'column': j + 1, 'group': group,
                     'x_m': layout.station_x[i], 'y_m': layout.column_y[j]}
            if gap is None:
                unknown.append(point)
            else:
                stops.append({**point, 'gap_mm': gap})
    if not stops:
        raise ValueError('限位下沉量：请至少填写一处启用悬架的有效限位')
    properties = _apply_stop_properties(model.get('collapse_stop_properties'),stops,allow_stiffness=bool(layout.springs))
    return {'stops':stops,'unknown':unknown,'limit_kN':limit,'stiffness_kN_mm':stiffness,
            **({'property_overrides':properties} if properties else {})}


def _height_range(polygon, at_zero, shift):
    """Clip H >= 0 against the CCW polygon half planes."""
    lo, hi = 0., math.inf
    for a,b in zip(polygon, polygon[1:] + polygon[:1]):
        edge = difference(b,a)
        intercept = cross(edge, difference(at_zero,a))
        slope = cross(edge, shift)
        if slope > 1e-12:
            lo = max(lo, -intercept/slope)
        elif slope < -1e-12:
            hi = min(hi, -intercept/slope)
        elif intercept < -1e-9:
            return None
    if lo > hi:
        return None
    return {'min_m': lo, 'max_m': hi if math.isfinite(hi) else None}


def contact_reactions(record,eq,pivot,normal,limit,stop_limit):
    """Check statics after first contact when exactly one stop engages."""
    if record['unknown_stops']:
        record['state'] = '限位数据不完整'
        return
    if record['margin_m'] < -1e-8:
        record['state'] = '失稳倾向'
        return
    if record['margin_m'] <= 1e-8:
        record['state'] = '支承边界'
        return
    if len(record['contacts']) > 1:
        record['state'] = '多处限位接触，反力待核'
        return
    a,b = record['pivot_m']
    shares = triangle_shares(a,b,record['contacts'][0]['projected_m'],record['projection_m'])
    loads = {key:normal*share/eq.counts[key] for key,share in zip(pivot,shares[:2])}
    stop_load = normal*shares[2]
    record['per_suspension_kN'] = loads
    record['stop_kN'] = stop_load
    applied_limit = record['contacts'][0].get('limit_kN',stop_limit)
    if any(load>suspension_rating(limit,key) for key,load in loads.items()):
        record['state'] = '剩余回路超载'
    elif applied_limit is None:
        record['state'] = '限位承载待核'
    elif stop_load > applied_limit:
        record['state'] = '机械限位超载'
    else:
        record['state'] = '静力条件满足'


def analyse_circuit_loss(config, eq, cg, height, grade, normal_kN, suspension_limit_kN):
    initial_projection = (cg[0] + height*grade[0], cg[1] + height*grade[1])
    initial_ok = min(eq.shares(*initial_projection).values()) > 1e-9
    scenarios = []
    for group, failed in eq.points.items():
        surviving = [key for key in eq.points if key != group]
        a,b = (eq.points[key] for key in surviving)
        record = {'group': group, 'pivot': surviving, 'pivot_m': [a,b], 'contacts': []}
        scenarios.append(record)
        if not initial_ok:
            record['state'] = '原工况已达支承边界或超出支承范围'
            continue
        along = difference(b,a)
        span = math.hypot(*along)
        axis = (along[0]/span, along[1]/span)
        toward = (-axis[1], axis[0])
        if dot(toward,difference(failed,a)) < 0:
            toward = (-toward[0],-toward[1])
        unknown = [stop for stop in config.get('unknown', []) if stop['group'] == group
                   and dot(difference((stop['x_m'],stop['y_m']),a),toward)>1e-9]
        record['unknown_stops'] = unknown
        candidates = []
        for stop in config['stops']:
            if stop['group'] != group:
                continue
            offset = difference((stop['x_m'],stop['y_m']),a)
            arm = dot(offset,toward)
            if arm > 1e-9 and stop['gap_mm']/1000 < arm:
                candidates.append((stop['gap_mm']/1000/arm, dot(offset,axis), arm, stop))
        if not candidates:
            record['state'] = '限位数据不完整' if unknown else '未找到可达限位'
            continue
        first = min(case[0] for case in candidates)
        sine, cosine = first, math.sqrt(1-first*first)

        def global_point(u, v):
            return a[0] + u*axis[0] + v*toward[0], a[1] + u*axis[1] + v*toward[1]

        offset = difference(cg,a)
        u, v = dot(offset,axis), dot(offset,toward)
        grade_u, grade_v = dot(grade,axis), dot(grade,toward)
        base = global_point(u - v*sine*grade_u, v*(cosine-sine*grade_v))
        shift = (cosine * grade[0] + sine*toward[0], cosine * grade[1] + sine*toward[1])
        projection = (base[0]+height*shift[0],base[1]+height*shift[1])
        contacts = [{**stop, 'arm_m': arm, 'projected_m': global_point(along_m,arm*cosine)}
                    for ratio,along_m,arm,stop in candidates if math.isclose(ratio,first,abs_tol=1e-10,rel_tol=1e-8)]
        support = convex_hull([a,b,*(stop['projected_m'] for stop in contacts)])
        record.update(angle_deg=math.degrees(math.asin(first)), projection_m=projection,
                      contacts=contacts, support_m=support)
        if len(support) < 3:
            record['state'] = '限位支承退化'
            continue
        record['height_range_m'] = _height_range(support,base,shift)
        margin = min(cross(difference(q,p),difference(projection,p))/math.dist(p,q)
                     for p,q in zip(support,support[1:]+support[:1]))
        record['margin_m'] = margin
        contact_reactions(record,eq,surviving,normal_kN,suspension_limit_kN,config['limit_kN'])
    return scenarios
