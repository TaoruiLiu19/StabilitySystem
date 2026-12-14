"""Small-displacement equilibrium on compression-only supports and stops."""
import math

from .plane import convex_hull, polygon_margin
from .suspension_rating import suspension_rating


def _dot(a, b):
    return math.fsum(x*y for x,y in zip(a,b))


def _solve3(matrix, rhs):
    rows = [list(row)+[value] for row,value in zip(matrix,rhs)]
    tolerance = max(abs(v) for row in matrix for v in row)*1e-13
    for i in range(3):
        pivot = max(range(i,3),key=lambda j:abs(rows[j][i]))
        if abs(rows[pivot][i]) <= tolerance:
            return None
        rows[i],rows[pivot] = rows[pivot],rows[i]
        lead = rows[i][i]
        rows[i] = [v/lead for v in rows[i]]
        for j in range(3):
            if j != i:
                factor = rows[j][i]
                rows[j] = [a-factor*b for a,b in zip(rows[j],rows[i])]
    return tuple(row[-1] for row in rows)


def _tangent(elements):
    return [[math.fsum(k*a[i]*a[j] for a,k,_ in elements) for j in range(3)] for i in range(3)]


def solve_contact_equilibrium(points, stiffness, clearance, projection, normal, plane):
    """Return a force-balanced state or a reason a stable solution is unavailable.

    Clearance is signed, in mm. A preloaded support has clearance -R0/K;
    a stop has positive clearance. Plane input is mm, mm/m, mm/m.
    """
    hull = convex_hull(points)
    if len(hull)<3 or polygon_margin(hull,projection)<=1e-8:
        return {'state':'重心投影超出可承载范围或位于边界'}
    span = max(math.dist(p,projection) for p in points)
    px,py = projection
    axes = [(1.,(x-px)/span,(y-py)/span) for x,y in points]
    elements = list(zip(axes,stiffness,clearance))
    full_tangent = _tangent(elements)
    target = (normal,0.,0.)
    tolerance = max(normal,1.)*1e-9
    offset,dx,dy = plane
    q = offset+dx*px+dy*py,dx*span,dy*span

    def evaluate(state):
        closures = [_dot(a,state)-gap for a,_,gap in elements]
        loads = [k*max(0.,closure) for (_,k,_),closure in zip(elements,closures)]
        residual = tuple(math.fsum(a[j]*f for a,f in zip(axes,loads))-target[j] for j in range(3))
        return closures,loads,residual

    for _ in range(80):
        closures,loads,residual = evaluate(q)
        if math.hypot(*residual) <= tolerance:
            bearing = convex_hull(p for p,f in zip(points,loads) if f>tolerance)
            if len(bearing)<3 or polygon_margin(bearing,projection)<=1e-8:
                return {'state':'承压点支承范围退化'}
            return {'loads_kN':loads,'closures_mm':closures,'support_m':bearing,
                    'margin_m':polygon_margin(bearing,projection),
                    'vertical_residual_kN':abs(residual[0]),
                    'moment_residual_kNm':span*math.hypot(*residual[1:]),
                    'tilt_deg':math.degrees(math.atan(math.hypot(*q[1:])/span/1000.))}

        active = [e for e,close in zip(elements,closures) if close>=0.]
        direction = _solve3(_tangent(active),[-v for v in residual])
        if direction is None:
            direction = _solve3(full_tangent,[-v for v in residual])
        if direction is None:
            break

        # Along a line the energy derivative is monotone and piecewise linear.
        # Locate its first zero by stepping across the support changes exactly.
        changes = []
        slope = 0.
        derivative = _dot(residual,direction)
        for (axis,k,_),close in zip(elements,closures):
            velocity = _dot(axis,direction)
            rate = k*velocity**2
            if close>0. or (close==0. and velocity>0.):
                slope += rate
            if velocity and close*velocity<0.:
                changes.append((-close/velocity,rate if velocity>0. else -rate))
        step = 0.
        for boundary,change in sorted(changes):
            if derivative+slope*(boundary-step)>=0.:
                break
            derivative += slope*(boundary-step)
            step,slope = boundary,slope+change
        if derivative>=0. or slope<=0.:
            break
        step -= derivative/slope
        q = tuple(value+step*d for value,d in zip(q,direction))
    return {'state':'未能确认法向力和力矩平衡'}


def settled_contacts(config, eq, failed, initial, projection, normal, limit, *,
                     reference_pose=None, plane=(0.,0.,0.)):
    """Evaluate the fully depressurized endpoint in the given reference pose.

    A rotated reference includes both the plan locations and the normal
    travel accumulated before contact. The failed spring is removed.
    """
    if config.get('unknown'):
        return {'state':'限位资料不完整，无法计算完全失压后的承载'}
    stops = config['stops']
    stop_stiffness = [p.get('stiffness_kN_mm',config.get('stiffness_kN_mm')) for p in stops]
    if None in stop_stiffness:
        return {'state':'限位刚度不完整，无法计算完全失压后的承载'}
    remaining = [key for key in eq.points if key!=failed]
    original = [eq.points[key] for key in remaining]+[(p['x_m'],p['y_m']) for p in stops]
    poses = [reference_pose(p) if reference_pose is not None else (*p,0.) for p in original]
    points = [p[:2] for p in poses]
    springs = [eq.springs[key].stiffness_kN_mm for key in remaining]
    stiffness = springs+stop_stiffness
    unloaded = [-normal*initial[key]/k for key,k in zip(remaining,springs)]+[p['gap_mm'] for p in stops]
    clearance = [gap+1000*pose[2] for gap,pose in zip(unloaded,poses)]
    result = solve_contact_equilibrium(points,stiffness,clearance,projection,normal,[1000*v for v in plane])
    if 'loads_kN' not in result:
        return result

    loads = result.pop('loads_kN')
    closures = result.pop('closures_mm')
    count = len(remaining)
    circuits = {key:f/eq.counts[key] for key,f in zip(remaining,loads[:count])}
    stop_limit = config['limit_kN']
    failure_point = eq.points[failed]
    if reference_pose is not None:
        failure_point = reference_pose(failure_point)[:2]
    individual = config.get('property_overrides')
    contacts = []
    for point, xy, force, closure, stiffness_value in zip(stops,points[count:],loads[count:],closures[count:],stop_stiffness):
        if force<=max(normal,1.)*1e-9:
            continue
        contact = {**point,'projected_m':xy,'force_kN':force,'compression_mm':closure}
        if individual:
            contact.update(stiffness_kN_mm=stiffness_value,limit_kN=point.get('limit_kN',stop_limit))
        contacts.append(contact)
    reengaged = [key for key,gap,load in zip(remaining,clearance[:count],loads[:count])
                 if gap>=-1e-6 and load>max(normal,1.)*1e-9]
    overloaded_circuits = [k for k,f in circuits.items() if f>suspension_rating(limit,k)+1e-8*normal]
    overloaded_stops = [p for p in contacts if (rating:=p.get('limit_kN',stop_limit)) is not None
                        and p['force_kN']>rating+1e-8*normal]
    if overloaded_circuits or overloaded_stops:
        state = '完全失压后有支承超载'
    elif any(p.get('limit_kN',stop_limit) is None for p in contacts):
        state = '已求静载，限位承载力待核'
    else:
        state = '完全失压后静载满足'
    return {**result,'state':state,'group':failed,'per_suspension_kN':circuits,'contacts':contacts,
            'reference':'first_contact' if reference_pose is not None else 'transport',
            'circuit_points_m':{**dict(zip(remaining,points[:count])),failed:failure_point},
            'reengaged_circuits':reengaged,
            'projection_m':projection,'total_stops_kN':math.fsum(p['force_kN'] for p in contacts),
            'overloaded_circuits':overloaded_circuits,'overloaded_stops':overloaded_stops}
