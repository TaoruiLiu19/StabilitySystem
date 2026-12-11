"""Piecewise Euler-Bernoulli beam and compression-only cargo contact.

Upward forces and displacement are positive. Supports restrain vertical
translation at 0 and L; rotation is free. Concentrated loads use kN, m,
rigidity uses kN m². Camber is a stress-free initial displacement profile.
"""
from bisect import bisect_right
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class RigiditySegment:
    start: float
    end: float
    ei: float


def solve_piecewise_beam(length, loads, segments, camber=None):
    if not math.isfinite(length) or length <= 0:
        raise ValueError('梁长度必须为有限正数')
    loads = list(loads)
    segments = list(segments)
    if not segments:
        raise ValueError('必须提供分段刚度')
    cursor = 0.0
    for seg in segments:
        if not all(math.isfinite(v) for v in (seg.start, seg.end, seg.ei)) or abs(seg.start-cursor)>1e-9 or seg.end<=seg.start or seg.ei<=0:
            raise ValueError('刚度分段必须连续、递增且刚度为正')
        cursor=seg.end
    if abs(cursor-length)>1e-9:
        raise ValueError('刚度分段必须覆盖全梁')
    for x, force in loads:
        if not math.isfinite(x) or not math.isfinite(force) or not 0<=x<=length:
            raise ValueError('荷载位置或大小无效')
    # Reactions at x=0,L by static equilibrium, independently of stiffness.
    right = -sum(x*f for x,f in loads)/length
    left = -sum(f for _,f in loads)-right
    forces = [(0.0,left),*loads,(length,right)]
    points=sorted(set([0.0,length]+[x for x,_ in loads]+[s.start for s in segments]+[s.end for s in segments]))
    def moment(x):
        return sum(f*max(0.0,x-p) for p,f in forces)
    # Integrate exact linear M/EI over each interval. A constant rotation
    # is then added to satisfy zero relative displacement at both endpoints.
    states=[(0.0,0.0,0.0)]
    slope=0.0; displacement=0.0
    for x0,x1 in zip(points,points[1:]):
        seg=next(s for s in segments if s.start<=x0+1e-10 and s.end>=x1-1e-10)
        h=x1-x0; m0=moment(x0); m1=moment(x1)
        displacement += slope*h + (2*m0+m1)*h*h/(6*seg.ei)
        slope += (m0+m1)*h/(2*seg.ei)
        states.append((x1,slope,displacement))
    rotation_correction=-displacement/length
    def value_at(x):
        if not math.isfinite(x) or not 0<=x<=length:
            raise ValueError('计算位置超出梁长')
        i=min(bisect_right(points, x)-1, len(points)-2)
        x0=points[i]; h=x-x0
        seg=next(s for s in segments if s.start<=x0+1e-10 and s.end>=points[i+1]-1e-10)
        m0=moment(x0); v=sum(f for p,f in forces if p<=x0)
        _,theta,y0=states[i]
        elastic=y0+theta*h+m0*h*h/(2*seg.ei)+v*h**3/(6*seg.ei)+rotation_correction*x
        if x == 0. or x == length:
            elastic = 0.
        initial=0.0 if camber is None else camber(x)
        if not math.isfinite(initial): raise ValueError('预拱函数产生无效值')
        elastic_slope=theta+m0*h/seg.ei+v*h*h/(2*seg.ei)+rotation_correction
        return {'x_m':x,'moment_kNm':moment(x),'elastic_m':elastic,'initial_m':initial,
                'total_m':elastic+initial,'elastic_slope':elastic_slope}

    def displacement_extrema(initial_slope=None):
        """Return breakpoints and roots of the elastic or total slope.

        The optional initial slope is linear on each interval, as with
        parabolic camber, so the combined slope remains quadratic.
        """
        candidates = points[:]

        def slope_at(x):
            elastic = value_at(x)['elastic_slope']
            return elastic if initial_slope is None else elastic + initial_slope(x)

        for x0, x1 in zip(points, points[1:]):
            h = x1 - x0
            t0, tm, t1 = (slope_at(x) for x in (x0, x0+h/2, x1))
            # Slope is quadratic within each interval. Solve in normalized coordinates.
            qa, qb, qc = 2*(t1+t0-2*tm), 4*tm-3*t0-t1, t0
            scale=max(abs(qa),abs(qb),abs(qc))
            if not scale:
                continue
            qa, qb, qc = qa/scale, qb/scale, qc/scale
            if abs(qa)<1e-12:
                roots=[-qc/qb] if abs(qb)>1e-12 else []
            else:
                discriminant=qb*qb-4*qa*qc
                if discriminant<0:
                    continue
                q=-.5*(qb+math.copysign(math.sqrt(discriminant),qb))
                roots=[q/qa,qc/q] if q else [0.]
            # Keep a root at a breakpoint as that existing section.
            candidates.extend(x0+h*t for t in roots if 1e-12 < t < 1-1e-12)
        return sorted(set(candidates))

    return {'left_kN':left,'right_kN':right,'forces':forces,'breakpoints':points,
            'at':value_at,'displacement_extrema':displacement_extrema}


def solve_unilateral_supports(length, loads, supports, segments):
    """Experimental contact: upward-positive beam; supports can only push.

    supports are (x_m, support_level_m) relative to a common datum. Loads
    act on the beam; levels are prescribed. Returns contact reactions and
    nodal displacements; no vehicle/rigid cargo interaction is implied.
    Uses exhaustive active sets, limited to 8 supports, and checks both force
    and clearance inequalities. Nodal positions include all discontinuities.
    """
    import itertools
    import numpy as np
    supports=list(supports); loads=list(loads); segments=list(segments)
    # Reuse strict section and load validation.
    solve_piecewise_beam(length, loads, segments)
    if not 2 <= len(supports) <= 8:
        raise ValueError('试验模型仅支持 2 至 8 个支点')
    if any(not math.isfinite(x) or not math.isfinite(level) or not 0<=x<=length for x,level in supports):
        raise ValueError('支点位置或高度无效')
    if len({x for x,_ in supports})!=len(supports):
        raise ValueError('支点位置不能重复')
    nodes=sorted(set([0.0,length]+[x for x,_ in loads]+[x for x,_ in supports]+[v for s in segments for v in (s.start,s.end)]))
    indices={x:i for i,x in enumerate(nodes)}
    size=2*len(nodes); stiffness=np.zeros((size,size)); force=np.zeros(size)
    for x,f in loads: force[2*indices[x]]+=f
    for j,(x0,x1) in enumerate(zip(nodes,nodes[1:])):
        seg=next(s for s in segments if s.start<=x0+1e-10 and s.end>=x1-1e-10)
        h=x1-x0
        local=seg.ei/h**3*np.array([[12,6*h,-12,6*h],[6*h,4*h*h,-6*h,2*h*h],[-12,-6*h,12,-6*h],[6*h,2*h*h,-6*h,4*h*h]])
        ix=[2*j,2*j+1,2*j+2,2*j+3]
        stiffness[np.ix_(ix,ix)]+=local
    scale=max(1.,sum(abs(f) for _,f in loads))
    tol_force=scale*1e-8; tol_distance=1e-9
    for count in range(len(supports),1,-1):
        for active in itertools.combinations(range(len(supports)),count):
            fixed=[2*indices[supports[i][0]] for i in active]
            free=[i for i in range(size) if i not in fixed]
            u=np.zeros(size); u[fixed]=[supports[i][1] for i in active]
            try: u[free]=np.linalg.solve(stiffness[np.ix_(free,free)],force[free]-stiffness[np.ix_(free,fixed)]@u[fixed])
            except np.linalg.LinAlgError: continue
            if not np.all(np.isfinite(u)): continue
            reactions=stiffness@u-force
            contact=[float(reactions[2*indices[x]]) if i in active else 0.0 for i,(x,_) in enumerate(supports)]
            gaps=[float(u[2*indices[x]]-level) for x,level in supports]
            if min(contact)<-tol_force or min(gaps)<-tol_distance: continue
            if abs(sum(contact)+sum(f for _,f in loads))>tol_force: continue
            if abs(sum(contact[i]*x for i,(x,_) in enumerate(supports))+sum(x*f for x,f in loads))>tol_force*max(1.,length): continue
            return {'nodes_m':nodes,'displacements_m':[float(u[2*i]) for i in range(len(nodes))], 'reactions_kN':contact,'clearances_m':gaps,'active':list(active)}
    raise ValueError('支点接触无稳定解；请检查荷载与支点位置')


def solve_rigid_cargo_contact(length, upward_loads, weight, cg, brackets, segments, camber=None):
    """Trial model: rigid cargo above a beam, 2–8 compression-only brackets.

    brackets=(x, bottom offset relative to cargo reference line), all metres.
    Beam and cargo vertical displacement are positive upward. Upward loads
    must already satisfy the cargo weight and moment equilibrium. Camber is
    the unloaded, stress-free beam shape. End displacements are a gauge: the
    free vehicle's absolute translation and rotation cannot be inferred here.
    No product safety decision should be made from this trial kernel.
    """
    import itertools
    import numpy as np
    loads=list(upward_loads); brackets=list(brackets); segments=list(segments)
    solve_piecewise_beam(length, loads, segments)
    if not math.isfinite(weight) or weight<=0 or not math.isfinite(cg) or not 0<=cg<=length:
        raise ValueError('货物质量或重心位置无效')
    if not 2<=len(brackets)<=8 or len({x for x,_ in brackets})!=len(brackets):
        raise ValueError('支点须为 2 至 8 个不同的位置')
    if any(not math.isfinite(x) or not math.isfinite(offset) or not 0<=x<=length for x,offset in brackets):
        raise ValueError('托架位置或高差无效')
    tol=1e-7*max(1.,weight)
    if any(f<0 for _,f in loads) or abs(sum(f for _,f in loads)-weight)>tol or abs(sum(x*f for x,f in loads)-weight*cg)>tol*max(1.,length):
        raise ValueError('悬架作用力与货物重力未达到力和力矩平衡')
    nodes=sorted(set([0.,length]+[x for x,_ in loads]+[x for x,_ in brackets]+[v for seg in segments for v in (seg.start,seg.end)]))
    indexes={x:i for i,x in enumerate(nodes)}; ndof=2*len(nodes)+2; z=ndof-2; rotation=ndof-1
    k=np.zeros((ndof,ndof)); f=np.zeros(ndof)
    for x,force in loads: f[2*indexes[x]]+=force
    f[z]=-weight; f[rotation]=-weight*cg
    for j,(x0,x1) in enumerate(zip(nodes,nodes[1:])):
        segment=next(seg for seg in segments if seg.start<=x0+1e-10 and seg.end>=x1-1e-10)
        h=x1-x0
        ke=segment.ei/h**3*np.array([[12,6*h,-12,6*h],[6*h,4*h*h,-6*h,2*h*h],[-12,-6*h,12,-6*h],[6*h,2*h*h,-6*h,4*h*h]])
        ids=[2*j,2*j+1,2*j+2,2*j+3]; k[np.ix_(ids,ids)]+=ke
    free=[i for i in range(ndof) if i not in (0,2*(len(nodes)-1))]
    unloaded=[0. if camber is None else float(camber(x)) for x,_ in brackets]
    if not all(math.isfinite(v) for v in unloaded): raise ValueError('预拱无效')
    for count in range(len(brackets),1,-1):
        for active in itertools.combinations(range(len(brackets)),count):
            constraints=np.zeros((count,ndof)); target=np.zeros(count)
            for row,i in enumerate(active):
                x,offset=brackets[i]; constraints[row,2*indexes[x]]=1; constraints[row,z]=-1; constraints[row,rotation]=-x
                target[row]=offset-unloaded[i]
            c=constraints[:,free]; matrix=np.block([[k[np.ix_(free,free)],c.T],[c,np.zeros((count,count))]])
            try: solved=np.linalg.solve(matrix,np.r_[f[free],target])
            except np.linalg.LinAlgError: continue
            if not np.all(np.isfinite(solved)): continue
            u=np.zeros(ndof); u[free]=solved[:len(free)]; multipliers=solved[len(free):]
            reactions=[0.]*len(brackets)
            for i,lam in zip(active,multipliers): reactions[i]=float(lam)
            gaps=[float(u[z]+u[rotation]*x+offset-u[2*indexes[x]]-unloaded[i]) for i,(x,offset) in enumerate(brackets)]
            if min(reactions)<-tol or min(gaps)<-1e-9: continue
            if abs(sum(reactions)-weight)>tol or abs(sum(reactions[i]*x for i,(x,_) in enumerate(brackets))-weight*cg)>tol*max(1.,length): continue
            return {'nodes_m':nodes,'beam_displacements_m':[float(u[2*i]) for i in range(len(nodes))],
                    'bracket_forces_kN':reactions,'clearances_m':gaps,'active':list(active),
                    'cargo_translation_m':float(u[z]),'cargo_rotation':float(u[rotation])}
    raise ValueError('托架接触没有满足平衡与非穿透的解')


def partition_composite_moment(moment_kNm, members):
    """Trial perfect-bond, common-curvature moment sharing by EI.

    members: list of (name, E_MPa, I_mm4), each inertia about the same
    neutral axis and no longitudinal slip. Does not evaluate stresses,
    eccentric neutral-axis shifts, contact pressure or connection strength.
    """
    if not math.isfinite(moment_kNm) or len(members)<2:
        raise ValueError('弯矩或构件数量无效')
    stiffness=[]
    for name,e,inertia in members:
        if not isinstance(name,str) or not name or not math.isfinite(e) or not math.isfinite(inertia) or e<=0 or inertia<=0:
            raise ValueError('构件名称、弹性模量或惯性矩无效')
        stiffness.append(e*inertia*1e-9)
    if len({member[0] for member in members})!=len(members): raise ValueError('构件名称重复')
    total=sum(stiffness)
    return {'total_EI_kNm2':total,'moments_kNm':{member[0]:moment_kNm*ei/total for member,ei in zip(members,stiffness)}}
