"""Published observations, separate from training examples and design limits.
Sources, scope and units are recorded in docs/四阶段验证记录.md.
"""
from pathlib import Path
import math
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app.core.experimental_beam import RigiditySegment, solve_piecewise_beam
from app.core.hydraulic_layout import HydraulicLayout
from config import g


def beam_records():
    # J. Scientific and Engineering Research 2016, 3(2), 214-234, Tables 1 and 2.
    # Test coupon 30 x 5 mm. Span 1 m, E=201 GPa. EI in kN m².
    rigidity = 201e6 * .030 * .005**3 / 12
    for positions,measured in [
        ((.5,),(.31,.66,.98,1.30,1.62,1.97)),
        ((.25,.75),(.45,.93,1.39,1.85,2.27,2.76)),
    ]:
        for index,obs in enumerate(measured,1):
            force = .981*index
            loads = [(x,-force/1000) for x in positions]
            solution = solve_piecewise_beam(1.,loads,[RigiditySegment(0.,1.,rigidity)])
            predicted = -solution['at'](.5)['elastic_m']*1000
            yield len(positions),force,obs,predicted


def trailer_records():
    # Indian Gazette S.O.20(E), Appendix A, TRT-S-10220. Equal sharing is a
    # cross-check of the published test loads, not a measurement of every wheel.
    weight = (26.86+81.14)*g
    layout = HydraulicLayout.from_model(dict(column_gaps_m='1.82',suspension_grid=['AA']*2+['BC']*4),2,6,1.54)
    eq = layout.equilibrium()
    shares = eq.shares(0.,0.,weight)
    loads = [weight*shares[key]/eq.counts[key] for _,_,key in layout.positions()]
    return [('总质量 t',108.,math.fsum(loads)/g),
            ('每半轴试验载荷 t',9.,max(loads)/g),('单胎试验载荷 kg',2250.,max(loads)*1000/(4*g))]


def main():
    for label,reference,model in trailer_records():
        print(f'{label}  记录 {reference:g}  等分复算 {model:.6f}')
    rows = list(beam_records())
    for count,force,observed,calculated in rows:
        print(f'{count} 点加载，每点 {force:.3f} N  实测 {observed:.2f} mm  计算 {calculated:.5f} mm  偏差 {calculated-observed:+.5f} mm')
    errors = [v-m for _,_,m,v in rows]
    print(f'最大绝对差 {max(map(abs,errors)):.6f} mm，均方根差 {math.sqrt(math.fsum(e*e for e in errors)/len(errors)):.6f} mm')
    print('以上对照限于已列试验与假设，不推定实际车辆的稳定性。')


if __name__=='__main__':
    main()
