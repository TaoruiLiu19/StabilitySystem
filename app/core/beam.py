"""Longitudinal cargo-load analysis with negligible transverse torsion."""
import math
import re
from typing import Literal, cast, overload
from config import g
from .support import MODE_3P_FRONT
from .hydraulic_layout import OFF, ThreeCircuitEquilibrium
from .experimental_beam import RigiditySegment, solve_piecewise_beam, solve_rigid_cargo_contact


def _check_bracket_spacing(brackets, length):
    if any(right[0]-left[0] < length*1e-5 for left,right in zip(brackets,brackets[1:])):
        raise ValueError('货物支点重复或间距过小')


def _numeric_list(raw, label):
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f'{label}：请输入数值')
    raw = raw.strip().translate(str.maketrans('−－＋', '--+'))
    try:
        values = [float(part) for part in re.split(r'\s*[,，、;；]\s*|\s+', raw)]
    except ValueError:
        raise ValueError(f'{label}：请用逗号或换行分隔数值') from None
    if not all(map(math.isfinite, values)):
        raise ValueError(f'{label}：请输入有限数值')
    return values


def convert_support_coordinates(model):
    """Convert signed old-system offsets to the beam model's front-end coordinates."""
    try:
        dimensions = [model[key] for key in ('n', 'a_m', 'beam_cargo_xg_mm')]
        if any(isinstance(value, bool) for value in dimensions):
            raise ValueError
        axles, pitch, cargo_offset = map(float, dimensions)
    except (TypeError, ValueError, KeyError):
        raise ValueError('请先填写轴线数、轴距和货物重心纵向偏移') from None
    length = axles * pitch
    if not axles.is_integer() or axles < 2 or pitch <= 0 or not math.isfinite(length):
        raise ValueError('请检查挂车轴线数和轴距')
    cargo = length/2 - cargo_offset/1000
    if not 0 <= cargo <= length:
        raise ValueError('货物重心应位于车架范围内，请检查其纵向偏移')

    origin = model.get('reference')
    if origin not in ('cargo', 'center'):
        raise ValueError('请选择原资料的坐标基准')
    units = {'m': 1., 'mm': .001}
    position_unit = model.get('position_unit')
    height_unit = model.get('height_unit')
    if position_unit not in ('m', 'mm') or height_unit not in ('m', 'mm'):
        raise ValueError('请选择位置和底面高程的单位')
    offsets = _numeric_list(model.get('positions'), '托架纵向偏距')
    if not 2 <= len(offsets) <= 8:
        raise ValueError('请填写 2 至 8 个货物支点位置')
    elevations = model.get('elevations')
    if elevations is None or (isinstance(elevations, str) and not elevations.strip()):
        elevations = [0.] * len(offsets)
    else:
        elevations = _numeric_list(elevations, '托架底面高程')
        if len(elevations) != len(offsets):
            raise ValueError('托架底面高程与位置须一一对应')

    reference_x = cargo if origin == 'cargo' else length/2
    converted = []
    for index, (offset, elevation) in enumerate(zip(offsets, elevations), 1):
        x = reference_x - offset*units[position_unit]
        if abs(x) < 1e-10:
            x = 0.
        if abs(x-length) < 1e-10:
            x = length
        if not 0 <= x <= length:
            raise ValueError(f'第 {index} 个托架换算后超出车架范围，请核对单位、基准和正负号')
        converted.append((x, elevation, index, offset))

    converted.sort()
    _check_bracket_spacing(converted, length)
    front, high_front = converted[0][:2]
    rear, high_rear = converted[-1][:2]
    if not front <= cargo <= rear:
        raise ValueError('货物重心须位于换算后的前后支点之间，请核对原始偏距')
    brackets = []
    for index, (x, high, row, offset) in enumerate(converted):
        height = 0.
        if 0 < index < len(converted)-1:
            reference_height = high_front + (high_rear-high_front)*(x-front)/(rear-front)
            if not math.isclose(high, reference_height, rel_tol=4e-15):
                height = (high-reference_height)*units[height_unit]*1000
        if not math.isfinite(height):
            raise ValueError('底面高程无法换算，请核对输入值与单位')
        brackets.append({'source_row': row, 'source_offset': offset, 'x_m': x, 'offset_mm': height})
    return {
        'length_m': length,
        'cargo_x_m': cargo,
        'supports': brackets,
        'fields': {
            'beam_front_m': front,
            'beam_rear_m': rear,
            'beam_extra_supports': '，'.join(f"{p['x_m']:.15g}:{p['offset_mm']:.15g}" for p in brackets[1:-1]),
        },
    }


def _brackets(model, front, rear, length):
    raw = str(model.get('beam_extra_supports', '') or '').strip()
    result = [(front, 0.), (rear, 0.)]
    if raw:
        items = re.split('[,，;；\n]', raw)
        if len(items) > 6:
            raise ValueError('中间托架最多填写 6 个')
        for item in items:
            parts = re.split('[:：]', item)
            try:
                position = float(parts[0])
                offset = float(parts[1]) / 1000 if len(parts) == 2 else 0.
                if len(parts) > 2 or not front < position < rear or not math.isfinite(offset):
                    raise ValueError
            except ValueError:
                raise ValueError('中间托架须位于前后支点之间，格式为 位置（m）:底面高差（mm）') from None
            result.append((position, offset))
    result.sort()
    _check_bracket_spacing(result, length)
    return result


def _extreme_regions(samples, value):
    """Consecutive governing points make an interval on a piecewise line."""
    tolerance = max(1.,abs(value))*1e-10
    regions = []
    continuing = False
    for x,v in samples:
        match = abs(v-value)<=tolerance
        if match and continuing:
            regions[-1][1] = x
        elif match:
            regions.append([x,x])
        continuing = match
    return regions


def _displacement_record(samples, chosen):
    x, value = chosen
    positions = _extreme_regions(samples,value)
    return {'x_m':x, 'value':value, 'regions_m':positions}


def _reinforcement_zones(rows, length, snap):
    if not isinstance(rows, list):
        raise ValueError('纵梁加强区须按行填写')
    zones = []
    for index, row in enumerate(rows, 1):
        try:
            values = [row[key] for key in ('start_m', 'end_m', 'added_ei_kNm2')]
            if any(isinstance(value, bool) for value in values):
                raise ValueError
            start, end, added = map(float, values)
        except (TypeError, ValueError, KeyError, OverflowError):
            raise ValueError(f'第 {index} 段加强区：请填写起点、终点和新增抗弯刚度') from None
        start, end = snap(start), snap(end)
        if not 0 <= start < end <= length:
            raise ValueError(f'第 {index} 段加强区：段长须大于零，起点和终点须在车架范围内')
        if not math.isfinite(added) or added <= 0:
            raise ValueError(f'第 {index} 段加强区：新增抗弯刚度须为有限正数')
        zones.append((start, end, added, index))
    zones.sort()
    for first, second in zip(zones, zones[1:]):
        if second[0] < first[1]:
            raise ValueError(f'第 {first[3]} 段与第 {second[3]} 段加强区重叠，请拆成相邻区间')
    return [zone[:3] for zone in zones]


def _rigidity_segments(length, base, zones):
    segments = []
    cursor = 0.
    for start, end, added in zones:
        if start > cursor:
            segments.append(RigiditySegment(cursor, start, base))
        segments.append(RigiditySegment(start, end, base+added))
        cursor = end
    if cursor < length:
        segments.append(RigiditySegment(cursor, length, base))
    return segments


def _cargo_axles(p, w, xg, cargo_xg):
    n, a = p['n'], p['a_m']
    if 'hydraulic_layout' in p:
        layout = p['hydraulic_layout']
        eq = layout.equilibrium()
        if layout.springs:
            tare = p['m2_t']*g
            combined = w+tare
            cg_x,cg_y = p['xg_mm']/1000,p['yg_mm']/1000
            tare_x,tare_y = (combined*cg_x-w*cargo_xg/1000)/tare,combined*cg_y/tare
            loaded = eq.shares(cg_x,cg_y,combined)
            empty = eq.shares(tare_x,tare_y,tare)
            if min(loaded.values()) < -1e-9 or min(empty.values()) < -1e-9:
                raise ValueError('车架受力计算：装货或空车重心超出四回路支承范围，请核对组合重心与货物重心')
            reactions = {key:combined*loaded[key]-tare*empty[key] for key in loaded}
            load_formula = '车货反力减空车反力，得到居中货物产生的反力增量，再合成轴线荷载'
        else:
            shares = cast(ThreeCircuitEquilibrium, eq).shares(cargo_xg/1000,0.)
            if min(shares.values()) < -1e-9:
                raise ValueError('货物重心超出液压回路支承范围，无法计算车架受力')
            reactions = {group:max(0.,share)*w for group,share in shares.items()}
            load_formula = '仅施加居中的货物荷载，按实际回路平衡后逐悬架分配，再合成轴线荷载'
        forces = {group:force / eq.counts[group] for group,force in reactions.items()}
        forces[OFF] = 0.
        for i, row in enumerate(layout.grid, 1):
            torque = math.fsum(forces[group] * y for group,y in zip(row,layout.column_y))
            if abs(torque) > 1e-8 * w * (layout.column_y[-1] - layout.column_y[0]):
                raise ValueError(f'车架受力计算：第 {i} 条轴线两侧货载产生净扭矩，需采用含扭转的模型')
        axle = [math.fsum(forces[group] for group in row) for row in layout.grid]
        load_text = '；'.join(f'{group} 回路 {force:.2f} kN' for group,force in reactions.items())
    else:
        n1, n2 = p['n1'], p['n2']
        single_front = p['mode'] == MODE_3P_FRONT
        single_indices = list(range(n1)) if single_front else list(range(n-n1, n))
        dual_indices = [i for i in range(n) if i not in single_indices]
        xa = sum((i+.5)*a for i in single_indices)/n1
        xb = sum((i+.5)*a for i in dual_indices)/n2
        ra = w*(xg-xb)/(xa-xb)
        if ra < -1e-8 or ra > w+1e-8:
            raise ValueError('货物重心超出液压回路支承范围，无法按当前静力模型计算')
        ra = min(w, max(0., ra))
        axle = [ra/n1 if i in single_indices else (w-ra)/n2 for i in range(n)]
        load_text = f'一点组 {ra:.2f} kN；两点组合计 {w-ra:.2f} kN'
        load_formula = '按回路力和力矩平衡，并按回路轴数分配'
    return axle, load_text, load_formula


def _bracket_contact(length, upward, w, xg, brackets, segments, camber, front, rear):
    if len(brackets) == 2:
        reactions = [w*(rear-xg)/(rear-front), w*(xg-front)/(rear-front)]
        gaps = [0.,0.]
    else:
        contact = solve_rigid_cargo_contact(length, upward, w, xg, brackets, segments, camber)
        reactions = [max(0.,v) for v in contact['bracket_forces_kN']]
        gaps = [max(0.,v) for v in contact['clearances_m']]
    fa, fb = reactions[0], reactions[-1]
    supports = [{'x_m':x,'offset_mm':z*1000,'force_kN':f,'gap_mm':gap*1000}
                for (x,z),f,gap in zip(brackets,reactions,gaps)]
    return reactions, supports, fa, fb


def _shear_envelope(positions, forces):
    shear_steps = []
    for x in positions:
        left = math.fsum(f for pos,f in forces if pos < x)
        right = left+math.fsum(f for pos,f in forces if pos == x)
        shear_steps.append({'x':x,'left_kN':left,'right_kN':right})
    shear_sections = [(s['x'],s[f'{side}_kN'],side) for s in shear_steps for side in ('left','right')]
    shear_max = max(shear_sections,key=lambda item:item[1])
    shear_min = min(shear_sections,key=lambda item:item[1])
    shear = max(abs(shear_min[1]),abs(shear_max[1]))
    return shear_steps, shear_sections, shear_max, shear_min, shear


def _deflection_profile(beam, length, camber_mm):
    at = beam['at']
    candidates = beam['displacement_extrema']()
    elastic_samples = [(x,at(x)['elastic_m']*1000) for x in candidates]
    max_deflection = max(elastic_samples,key=lambda item:abs(item[1]))
    profile_points = []
    profile_extremes = []
    if camber_mm:
        def camber_slope(x):
            return camber_mm / 1000 * 4 / length * (1-2*x/length)
        profile_points = beam['displacement_extrema'](camber_slope)
        profile_samples = [(x,at(x)['total_m']*1000) for x in profile_points]
        profile_extremes = [_displacement_record(profile_samples, select(profile_samples,key=lambda item:item[1]))
                            for select in (max,min)]
    sample = sorted(set(candidates+profile_points+[length*(i/200) for i in range(1,200)]))
    curve = []
    for x in sample:
        v = at(x)
        curve.append({'x':x,'moment':v['moment_kNm'],'deflection':v['elastic_m']*1000,'loaded_profile_mm':v['total_m']*1000})
    return elastic_samples, max_deflection, profile_extremes, curve


def calculate_beam(p, model, log):
    @overload
    def number(key: str, name: str, optional: Literal[False] = False) -> float: ...
    @overload
    def number(key: str, name: str, optional: Literal[True]) -> float | None: ...
    def number(key, name, optional=False):
        value = model.get(key)
        if optional and (value is None or str(value).strip() == ''):
            return None
        try:
            if isinstance(value,bool):
                raise ValueError
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError(f'{name}：请填写有效数字') from None
        if not math.isfinite(value) or (value <= 0 and key not in ('beam_front_m', 'beam_cargo_xg_mm', 'beam_camber_mm', 'beam_reinforcement_front_m')):
            raise ValueError(f'{name}：请输入大于零的有限数值')
        return value

    if p.get('manual_points'):
        raise ValueError('挂车受力计算需要自动编点，手工合力位置无法确定各轴的回路分配')
    front = number('beam_front_m', '前货物支点位置')
    rear = number('beam_rear_m', '后货物支点位置')
    cargo_xg = number('beam_cargo_xg_mm', '货物重心纵向偏移')
    e = number('beam_e_mpa', '弹性模量')
    inertia = number('beam_i_mm4', '整车纵梁总惯性矩')
    limits = {key: number('beam_'+key, label, True) for key, label in (
        ('positive_limit', '允许正弯矩'), ('negative_limit', '允许负弯矩'),
        ('shear_limit', '允许剪力'), ('deflection_limit', '允许变形'))}
    n, a = p['n'], p['a_m']
    length = n*a
    # Treat decimal dimensions on the axle grid as the same station, even
    # when multiplication and decimal input differ by floating-point noise.
    @overload
    def snap_to_grid(position: float) -> float: ...
    @overload
    def snap_to_grid(position: None) -> None: ...
    def snap_to_grid(position):
        if position is None or not math.isfinite(position) or not 0 <= position <= length + 1e-10:
            return position
        nearest = round(position/a)*a
        return nearest if abs(position-nearest) <= 1e-10 else position

    front, rear = snap_to_grid(front), snap_to_grid(rear)
    xg = length/2 - cargo_xg/1000
    if not 0 <= front < rear <= length:
        raise ValueError('货物支点位置应从前端横梁起算，前支点小于后支点，且均在车架范围内')
    if not front <= xg <= rear:
        raise ValueError('货物重心必须位于两个货物支点之间')
    w = p['m1_t']*g
    brackets = [(snap_to_grid(x),offset) for x,offset in _brackets(model, front, rear, length)]
    camber_mm = number('beam_camber_mm', '跨中预拱', True) or 0.
    zones = []
    zoned = 'beam_reinforcements' in model
    if zoned:
        zones = _reinforcement_zones(model['beam_reinforcements'], length, snap_to_grid)
    else:
        legacy = [number('beam_'+key, name, True) for key,name in (
            ('reinforcement_front_m','加强区起点'),('reinforcement_rear_m','加强区终点'),
            ('reinforcement_ei','加强梁抗弯刚度'))]
        if any(value is not None for value in legacy):
            start, end, added = legacy
            start, end = snap_to_grid(start), snap_to_grid(end)
            if start is None or end is None or added is None or not 0 <= start < end <= length:
                raise ValueError('加强区须填写起点、终点和抗弯刚度，且全段位于车架范围内')
            zones = [(start,end,added)]
    ei = e*inertia*1e-9
    segments = _rigidity_segments(length, ei, zones)
    def camber(x):
        return camber_mm/1000 * 4*(x/length)*(1-x/length)
    axle, load_text, load_formula = _cargo_axles(p, w, xg, cargo_xg)
    cross = [axle[0]/2] + [(axle[i-1]+axle[i])/2 for i in range(1,n)] + [axle[-1]/2]
    upward = [(i*a, f) for i,f in enumerate(cross)]
    reactions, supports, fa, fb = _bracket_contact(
        length, upward, w, xg, brackets, segments, camber, front, rear)
    beam = solve_piecewise_beam(length, upward+[(x,-f) for (x,_),f in zip(brackets,reactions)], segments, camber)
    positions, at = beam['breakpoints'], beam['at']
    moments = [(x,at(x)['moment_kNm']) for x in positions]
    posmax = max(moments, key=lambda z:z[1]); negmin = min(moments, key=lambda z:z[1])
    shear_steps, shear_sections, shear_max, shear_min, shear = _shear_envelope(positions, beam['forces'])
    elastic_samples, max_deflection, profile_extremes, curve = _deflection_profile(beam, length, camber_mm)
    checks = {key: None if limit is None else value <= limit for key, limit, value in (
        ('positive',limits['positive_limit'],max(0,posmax[1])),
        ('negative',limits['negative_limit'],max(0,-negmin[1])),
        ('shear',limits['shear_limit'],shear),
        ('deflection',limits['deflection_limit'],abs(max_deflection[1])))}
    extremes = {
        'moment': [{'x_m':x,'value':v,'regions_m':_extreme_regions(moments,v)} for x,v in (posmax,negmin)],
        'shear': [{'x_m':x,'value':v,'side':side,
                   'regions_m':_extreme_regions(((x,f) for x,f,_ in shear_sections),v)} for x,v,side in (shear_max,shear_min)],
        'deflection': [_displacement_record(elastic_samples,max_deflection)],
    }
    if profile_extremes:
        extremes['loaded_profile'] = profile_extremes
    block='挂车受力与变形'
    log.add('4-1','支点与货物重心位置','货物重心距前端 = 车架计算长度 / 2 − 货物重心纵向偏移',
            f'{length:.2f} / 2 − ({cargo_xg:.1f} / 1000) = {xg:.2f} m；前支点 {front:.2f} m；后支点 {rear:.2f} m',
            note='支点坐标从前端横梁向后为正；货物重心纵向偏移从车组中点向前为正。',block=block)
    log.add('4-11' if len(brackets)>2 else '4-1','货物托架反力',
            '力和力矩平衡，接触处位移相容，托架仅受压' if len(brackets)>2 else '按竖向力与力矩平衡分配',
            '\n'.join(f"托架 {i}  |  距前端 {s['x_m']:.3f} m  |  高差 {s['offset_mm']:+.2f} mm  |  反力 {s['force_kN']:.2f} kN  |  间隙 {s['gap_mm']:.3f} mm" for i,s in enumerate(supports,1)),block=block)
    if camber_mm or zones:
        log.add('4-10','预拱与分段刚度','弹性挠度按各段 M / EI 积分',
                f'跨中无初应力预拱 {camber_mm:+.2f} mm\n'+'\n'.join(f'{s.start:.2f} 至 {s.end:.2f} m  |  EI {s.ei:.2f} kN·m²' for s in segments),
                note='加强段按共曲率叠加刚度。内力限值须与该工况的纵梁体系口径一致。',block=block)
    log.add('2-4','液压回路与逐轴货物荷载',load_formula,load_text+'；逐轴：'+ '、'.join(f'{v:.2f}' for v in axle)+' kN',block=block)
    log.add('4-4','车架纵向弯矩','各横梁力矩之和减去货物支点力矩之和',f'最大正弯矩 {posmax[1]:.2f} kN·m，位置 {posmax[0]:.2f} m；最小弯矩 {negmin[1]:.2f} kN·m，位置 {negmin[0]:.2f} m',block=block)
    log.add('4-9','最大绝对剪力','截面一侧集中力的代数和',f'{shear:.2f}',round(shear,2),'kN',block=block)
    log.add('4-10','最大相对变形','对弯矩除以抗弯刚度积分，端点相对挠度为零',f'弹性模量 {e:g} MPa；整车惯性矩 {inertia:g} mm⁴；位置 {max_deflection[0]:.2f} m',round(max_deflection[1],2),'mm',note='相对端点连线；不含悬架及道路变形',block=block)
    if profile_extremes:
        log.add('4-10','加载后线形极值','加载后线形 = 弹性位移 + 初始预拱；分段求斜率为零的位置并比较端点',
                '\n'.join(f"{name} {item['value']:+.3f} mm，距前端 " +
                          '、'.join(f'{x:.3f} m' for x,_ in item['regions_m'])
                          for name,item in zip(('最高点','最低点'),profile_extremes)),
                note='加载后线形用于查看车架相对端点连线的状态。变形限值按弹性位移校核。',block=block)
    log.add('—','限值比较','分别比较正弯矩、负弯矩、绝对剪力与绝对变形','；'.join(f'{name}：'+('未校核' if checks[key] is None else '满足' if checks[key] else '不满足') for key,name in [('positive','正弯矩'),('negative','负弯矩'),('shear','剪力'),('deflection','变形')]),note='限值须为厂家提供的整车口径；仅覆盖纵向静力模型',block=block)
    stiffness = {} if not zoned or not zones else {
        'reinforcement_zones':[{'start_m':start,'end_m':end,'added_ei_kNm2':added} for start,end,added in zones],
        'rigidity_sections':[{'start_m':s.start,'end_m':s.end,'ei_kNm2':s.ei} for s in segments],
    }
    return {'front_force_kN':fa,'rear_force_kN':fb,'axle_loads_kN':axle,
            'positive_moment_kNm':max(0,posmax[1]),'negative_moment_kNm':min(0,negmin[1]),'shear_kN':shear,
            'deflection_mm':max_deflection[1],'deflection_position_m':max_deflection[0], 'checks':checks,
            'length_m':length, 'front_m':front, 'rear_m':rear, 'cargo_xg_m':xg,'cargo_weight_kN':w,
            'crossbeam_loads_kN':cross, 'spacing_m':a, 'supports':supports, 'camber_mm':camber_mm,
            'reinforcement_m':zones[0][:2] if len(zones)==1 else None,
            'curve':curve, 'shear_steps':shear_steps, 'limits':limits, 'extremes':extremes, **stiffness}
