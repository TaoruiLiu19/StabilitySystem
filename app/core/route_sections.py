"""Independent stability screens for the surveyed sections of one route."""
import math

from .plane import polygon_margin
from .suspension_rating import suspension_rating
from .route_loads import (BOOK_WIND, DIRECT_WIND, NO_WIND, calculate_route_loads,
                          parse_route_loads, route_number)


def parse_route_input(row, prefix):
    """Normalize one row while preserving fields that inherit the base condition."""
    if not isinstance(row,dict):
        raise ValueError(f'{prefix}：请核对路段工况')
    name = row.get('name')
    if not isinstance(name,str) or not name.strip():
        raise ValueError(f'{prefix}：请填写名称')

    def value(key, label, optional=False):
        return route_number(row,key,f'{prefix} {label}',optional=optional)

    longitudinal = value('longitudinal_pct','纵坡')
    cross = value('cross_pct','横坡')
    brake = value('brake_mps2','制动减速度',True)
    wind = value('wind_kN','侧风合力',True)
    arm = value('wind_height_m','风力作用高',True)
    adhesion = '-' if str(row.get('adhesion')).strip() in ('-','未测') else value('adhesion','道路附着系数',True)
    if isinstance(adhesion,float) and adhesion<=0:
        raise ValueError(f'{prefix}：道路附着系数须大于零，未测填「-」')
    if (wind is not None and wind<0) or (arm is not None and arm<0):
        raise ValueError(f'{prefix}：侧风合力与作用高须为非负数')
    return {'name':' '.join(name.split()),'longitudinal_pct':longitudinal,'cross_pct':cross,
            'brake_mps2':brake,'wind_kN':wind,'wind_height_m':arm,'adhesion':adhesion}


def parse_route_sections(model, base, stability_height):
    rows = model.get('route_sections')
    if base is None or rows is None:
        return []
    if not isinstance(rows,list):
        raise ValueError('路段工况须按行录入')
    parsed = []
    used = set()
    for index,row in enumerate(rows,1):
        prefix = f'第 {index} 路段'
        row = parse_route_input(row,prefix)
        name = row['name']
        if name.casefold() in used:
            raise ValueError(f'{prefix}：路段名称重复')
        used.add(name.casefold())
        brake = row['brake_mps2']
        wind = row['wind_kN']
        arm = row['wind_height_m']
        adhesion = row['adhesion']
        if adhesion is None:
            adhesion = base['adhesion']
        elif adhesion == '-':
            adhesion = None

        spec = dict(base)
        if wind is None and arm is not None and base['wind_mode']==BOOK_WIND:
            spec = parse_route_loads({**model,'route_wind_height_m':arm},stability_height)
        elif wind is not None:
            mode = DIRECT_WIND if wind>0 else NO_WIND
            if wind>0 and arm is None and base['wind_mode']==NO_WIND:
                raise ValueError(f'{prefix}：请填写侧风作用高')
            spec.update(wind_kN=wind,wind_mode=mode,wind_estimate=None)
        if spec['wind_mode']==NO_WIND:
            spec['wind_height_m'] = 0.
        elif arm is not None:
            spec['wind_height_m'] = arm
        spec.update(brake_mps2=base['brake_mps2'] if brake is None else brake,adhesion=adhesion)
        parsed.append({'name':name,'longitudinal_pct':row['longitudinal_pct'],'cross_pct':row['cross_pct'],**spec})
    return parsed


def calculate_route_sections(specs, eq, mass, weight, height, centre, footprint, limit):
    sections = []
    for spec in specs:
        gx,gy = spec['longitudinal_pct']/100,spec['cross_pct']/100
        normal = weight/math.hypot(1.,gx,gy)
        projection = centre[0]+height*gx,centre[1]+height*gy
        road = calculate_route_loads(spec,eq,mass,height,(gx,gy),normal,projection,limit)
        road['normal_kN'] = normal
        road['summary'] = _section_summary(road,footprint,limit)
        sections.append(road)

    def governing(key, value, choose=max):
        records = [{'section':s['name'],**s['summary'][key]} for s in sections if s['summary'][key] is not None]
        return choose(records,key=lambda row:row[value],default=None)

    return {'sections':sections,
            'summary':{'geometry':governing('geometry','margin_m',min),
                       'load':governing('load','ratio'), 'adhesion':governing('adhesion','ratio'),
                       'alert_count':sum(bool(s['summary']['alerts']) for s in sections),
                       'unchecked_count':sum(s['adhesion'] is None for s in sections)}}


def _section_summary(road, footprint, limit):
    cases = road['cases']
    for c in cases:
        c['margin_m'] = polygon_margin(footprint,c['projection_m'])
    boundary = min(cases,key=lambda c:c['margin_m'])
    physical = [c for c in cases if c['support_state']!='支承范围外']
    loads = [{'case':c['name'],'group':k,'load_kN':v,'ratio':v/suspension_rating(limit,k)}
             for c in physical for k,v in c['per_suspension_kN'].items()]
    peak_load = max(loads,key=lambda row:row['ratio'],default=None)
    if peak_load is not None and isinstance(limit,dict):
        peak_load['limit_kN'] = limit[peak_load['group']]
    friction = max(cases,key=lambda c:c['adhesion_required'])
    mu = road['adhesion']
    states = {c['support_state'] for c in cases}
    alerts = []
    if '支承范围外' in states:
        alerts.append('合力超出支承范围')
    elif '支承边界' in states:
        alerts.append('达到支承边界')
    if {'有回路卸载','回路卸载并超载'}&states:
        alerts.append('回路卸载')
    if {'超过额定载荷','回路卸载并超载'}&states:
        alerts.append('悬架超载')
    if friction['adhesion_state']=='整体附着不足':
        alerts.append('附着不足')
    return {'geometry':{'case':boundary['name'],'margin_m':boundary['margin_m']}, 'load':peak_load,
            'adhesion_required':friction['adhesion_required'],
            'adhesion':None if mu is None else {'case':friction['name'],'required':friction['adhesion_required'],
                                               'available':mu,'ratio':friction['adhesion_required']/mu},
            'alerts':alerts}
