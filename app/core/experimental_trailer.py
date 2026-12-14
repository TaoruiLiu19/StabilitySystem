"""Trial assembly: closed-axle hydraulic statics and rigid-cargo beam.

For research/regression only; never used by the application service.
"""
import math
from .experimental_hydraulics import solve_three_circuits
from .experimental_beam import solve_rigid_cargo_contact


def solve_trial_trailer(n, spacing, circuit_rows, weight_kN, cargo_x_from_front_m,
                        brackets, segments, camber=None):
    """circuit_rows: front to rear, each ((group,active),(group,active)).

    Both longitudinal rows must carry equal force at every axle; the beam
    idealization cannot represent transverse torsion. Units m, kN and kN m².
    """
    if isinstance(n,bool) or not isinstance(n,int) or n<2 or not math.isfinite(spacing) or spacing<=0 or len(circuit_rows)!=n:
        raise ValueError('轴数、轴距或悬架回路输入无效')
    length=n*spacing
    if not math.isfinite(cargo_x_from_front_m) or not 0<=cargo_x_from_front_m<=length:
        raise ValueError('货物重心位置超出范围')
    suspensions=[]
    for i,row in enumerate(circuit_rows):
        if len(row)!=2: raise ValueError('每轴必须提供左右悬架')
        x=length/2-(i+.5)*spacing
        for (group,active),y in zip(row,(-1.,1.)):
            suspensions.append((x,y,group,active))
    hydraulic=solve_three_circuits(suspensions,weight_kN,length/2-cargo_x_from_front_m,0.)
    per=hydraulic['per_suspension_kN']; axles=[]
    for row in circuit_rows:
        sides=[per[group] if active else 0. for group,active in row]
        if abs(sides[0]-sides[1])>1e-8*max(1.,weight_kN):
            raise ValueError('左右悬架荷载不对称，当前纵梁模型不适用')
        axles.append(sum(sides))
    cross=[axles[0]/2]+[(axles[i-1]+axles[i])/2 for i in range(1,n)]+[axles[-1]/2]
    loads=[(i*spacing,f) for i,f in enumerate(cross)]
    contact=solve_rigid_cargo_contact(length,loads,weight_kN,cargo_x_from_front_m,brackets,segments,camber)
    return {'hydraulics':hydraulic,'axle_cargo_kN':axles,'crossbeam_loads_kN':cross,'contact':contact}
