"""Two cargo supports, two suspension rows; forces are whole-vehicle totals."""
import math
from config import g
from .support import MODE_3P_FRONT


def calculate_beam(p, model, log):
    def number(key, name, optional=False):
        value = model.get(key)
        if optional and (value is None or str(value).strip() == ''):
            return None
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError(f'{name}：请填写有效数字') from None
        if not math.isfinite(value) or (value <= 0 and key not in ('beam_front_m', 'beam_cargo_xg_mm')):
            raise ValueError(f'{name}：请输入大于零的有限数值')
        return value

    if p['manual_points']:
        raise ValueError('挂车受力计算需要自动编点，手工合力位置无法确定各轴的回路分配')
    front = number('beam_front_m', '前货物支点位置')
    rear = number('beam_rear_m', '后货物支点位置')
    cargo_xg = number('beam_cargo_xg_mm', '货物重心纵向偏移')
    e = number('beam_e_mpa', '弹性模量')
    inertia = number('beam_i_mm4', '整车纵梁总惯性矩')
    limits = {key: number('beam_'+key, label, True) for key, label in (
        ('positive_limit', '允许正弯矩'), ('negative_limit', '允许负弯矩'),
        ('shear_limit', '允许剪力'), ('deflection_limit', '允许变形'))}
    n, a, n1, n2 = p['n'], p['a_m'], p['n1'], p['n2']
    length = n*a
    xg = length/2 - cargo_xg/1000
    if not 0 <= front < rear <= length:
        raise ValueError('货物支点位置应从前端横梁起算，前支点小于后支点，且均在车架范围内')
    if not front <= xg <= rear:
        raise ValueError('货物重心必须位于两个货物支点之间')
    w = p['m1_t']*g
    fa, fb = w*(rear-xg)/(rear-front), w*(xg-front)/(rear-front)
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
    cross = [axle[0]/2] + [(axle[i-1]+axle[i])/2 for i in range(1,n)] + [axle[-1]/2]
    forces = [(i*a, f) for i,f in enumerate(cross)] + [(front,-fa),(rear,-fb)]
    positions = sorted(set([0.,length,front,rear] + [i*a for i in range(n+1)]))
    def moment(x): return sum(f*max(x-pos, 0) for pos,f in forces)
    moments = [(x,moment(x)) for x in positions]
    posmax = max(moments, key=lambda z:z[1]); negmin = min(moments, key=lambda z:z[1])
    shear = max(abs(sum(f for pos,f in forces if pos <= x+1e-10)) for x in positions)
    # E [MPa] I [mm^4] -> kN m^2. Integrate curvature exactly.
    ei = e*inertia*1e-9
    c1 = -sum(f*max(length-pos,0)**3 for pos,f in forces)/(6*ei*length)
    def deflection(x): return (sum(f*max(x-pos,0)**3 for pos,f in forces)/(6*ei)+c1*x)*1000
    candidates = positions[:]
    for left,right in zip(positions, positions[1:]):
        active = [(pos,f) for pos,f in forces if pos <= left+1e-10]
        aa = sum(f for pos,f in active)/(2*ei)
        bb = -sum(f*pos for pos,f in active)/ei
        cc = c1+sum(f*pos*pos for pos,f in active)/(2*ei)
        if abs(aa)<1e-15:
            roots = [-cc/bb] if abs(bb)>1e-15 else []
        else:
            disc = bb*bb-4*aa*cc
            roots = [(-bb-math.sqrt(max(0,disc)))/(2*aa),(-bb+math.sqrt(max(0,disc)))/(2*aa)] if disc >= -1e-14 else []
        candidates.extend(x for x in roots if left < x < right)
    max_deflection = max(((x,deflection(x)) for x in candidates), key=lambda z:abs(z[1]))
    checks = {key: None if limit is None else value <= limit for key, limit, value in (
        ('positive',limits['positive_limit'],max(0,posmax[1])),
        ('negative',limits['negative_limit'],max(0,-negmin[1])),
        ('shear',limits['shear_limit'],shear),
        ('deflection',limits['deflection_limit'],abs(max_deflection[1])))}
    block='挂车受力与变形'
    log.add('4-1','货物支点力','前支点力 = 货重 × 重心至后支点距离 / 支点间距',f'货重 {w:.2f} kN；前支点 {fa:.2f} kN；后支点 {fb:.2f} kN',note='支点位置由前端横梁起算；仅考虑货物静载',block=block)
    log.add('2-4','液压回路与逐轴货物荷载','按回路力和力矩平衡，并按回路轴数分配',f'一点组 {ra:.2f} kN；两点组合计 {w-ra:.2f} kN；逐轴：'+ '、'.join(f'{v:.2f}' for v in axle)+' kN',block=block)
    log.add('4-4','车架纵向弯矩','各横梁力矩之和减去货物支点力矩之和',f'最大正弯矩 {posmax[1]:.2f} kN·m，位置 {posmax[0]:.2f} m；最小弯矩 {negmin[1]:.2f} kN·m，位置 {negmin[0]:.2f} m',block=block)
    log.add('4-9','最大绝对剪力','截面一侧集中力的代数和',f'{shear:.2f}',round(shear,2),'kN',block=block)
    log.add('4-10','最大相对变形','对弯矩除以抗弯刚度积分，端点相对挠度为零',f'弹性模量 {e:g} MPa；整车惯性矩 {inertia:g} mm⁴；位置 {max_deflection[0]:.2f} m',round(max_deflection[1],2),'mm',note='相对端点连线；不含悬架及道路变形',block=block)
    log.add('—','限值比较','分别比较正弯矩、负弯矩、绝对剪力与绝对变形','；'.join(f'{name}：'+('未校核' if checks[key] is None else '满足' if checks[key] else '不满足') for key,name in [('positive','正弯矩'),('negative','负弯矩'),('shear','剪力'),('deflection','变形')]),note='限值须为厂家提供的整车口径；仅覆盖纵向静力模型',block=block)
    return {'front_force_kN':fa,'rear_force_kN':fb,'axle_loads_kN':axle,'positive_moment_kNm':max(0,posmax[1]),'negative_moment_kNm':min(0,negmin[1]),'shear_kN':shear,'deflection_mm':max_deflection[1],'deflection_position_m':max_deflection[0], 'checks':checks, 'length_m':length, 'front_m':front, 'rear_m':rear, 'cargo_xg_m':xg, 'crossbeam_loads_kN':cross, 'spacing_m':a, 'curve':[{'x':x,'moment':moment(x),'deflection':deflection(x)} for x in sorted(set(positions + [length*i/200 for i in range(201)]))]}
