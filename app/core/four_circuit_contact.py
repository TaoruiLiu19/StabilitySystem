"""Four-circuit pressure loss: elastic load transfer followed by first contact.

The transfer step uses fixed plan geometry and small vertical displacements.
If a surviving group unloads, the two still-loaded group points define a
fixed spatial axis for a gravity-driven, complete-loss contact check.
"""
import math

from .collapse_contact import contact_reactions, requested_settled_analysis
from .contact_equilibrium import settled_contacts
from .plane import convex_hull, cross, difference, polygon_margin, triangle_shares


_FRACTION_TOL = 1e-9
_TRAVEL_TOL_M = 1e-9


def _dot(a,b):
    return math.fsum(x*y for x,y in zip(a,b))


def _cross(a,b):
    return a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]


def _delta(a,b):
    return tuple(x-y for x,y in zip(a,b))


def _lift_plane(points, motion):
    a,b,c = points
    d0,dx,dy = (math.fsum(s*d for s,d in zip(triangle_shares(a,b,c,p),motion))
                for p in ((0.,0.),(1.,0.),(0.,1.)))
    return d0,dx-d0,dy-d0


def _rotation_curve(point, origin, axis):
    arm = _delta(point,origin)
    projection = _dot(arm,axis)
    center = tuple(origin[i]+projection*axis[i] for i in range(3))
    normal_arm = _delta(point,center)
    return center,normal_arm,_cross(axis,normal_arm)


def _on_curve(curve, angle):
    center, cosine, sine = curve
    return tuple(a+b*math.cos(angle)+c*math.sin(angle) for a,b,c in zip(center,cosine,sine))


def _first_descent(curve, target_z):
    center, cosine, sine = (v[2] for v in curve)
    radius = math.hypot(cosine,sine)
    if radius <= _TRAVEL_TOL_M:
        return None
    normalized = (target_z-center)/radius
    if not -1. <= normalized <= 1.:
        return None
    phase = math.atan2(sine,cosine)
    falling_root = (phase+math.acos(normalized)) % math.tau
    if math.tau-falling_root <= _FRACTION_TOL:
        falling_root = 0.
    if falling_root < math.pi/2:
        return falling_root
    return None


def _descends(curve, until):
    center, cosine, sine = (v[2] for v in curve)
    bottom = (math.atan2(sine,cosine)+math.pi) % math.tau
    end_height = _on_curve(curve,until)[2]
    minimum = min(center+cosine,end_height)
    if bottom <= until:
        minimum = min(minimum,center-math.hypot(cosine,sine))
    return minimum < -_TRAVEL_TOL_M


def _tilted_point(point, plane, elevation=0.):
    offset, dx, dy = plane
    x,y = point
    return x+elevation*dx,y+elevation*dy,elevation-(offset+dx*x+dy*y)


def _project_gravity(point, grade):
    return point[0]+point[2]*grade[0],point[1]+point[2]*grade[1]


def _location(stop):
    return stop['x_m'],stop['y_m']


def _record_failure(eq, scenario, stops, grade, cg, height, normal, limit, initial):
    failed = scenario['group']
    remaining = scenario['remaining']
    positions = tuple(eq.points[key] for key in remaining)
    record = {'group':failed,'contacts':[], 'pivot':[], 'pivot_m':[]}
    if min(initial.values()) <= _FRACTION_TOL:
        record['state'] = '失压前已有回路卸载或超出支承范围'
        return record
    ab,ac = difference(positions[1],positions[0]),difference(positions[2],positions[0])
    if abs(cross(ab,ac)) <= 1e-8*max(math.hypot(*ab),math.hypot(*ac))**2:
        record['state'] = '剩余回路共线，无法求载荷转移'
        return record

    full = dict(zip(remaining,triangle_shares(*positions,scenario['projection_m'])))
    drops = {key:initial[key]/(initial[key]-full[key]) for key in remaining if full[key]<-_FRACTION_TOL}
    rocking_starts = min(drops.values(),default=1.)
    unloads = [key for key,value in drops.items() if abs(value-rocking_starts)<_FRACTION_TOL]
    delta = [normal*(full[key]-initial[key])/eq.springs[key].stiffness_kN_mm/1000
             for key in remaining]
    full_plane = _lift_plane(positions,delta)
    confirmed = stops['stops']
    unknown = stops.get('unknown',[])

    def downward(stop):
        x,y = _location(stop)
        offset,dx,dy = full_plane
        return offset+dx*x+dy*y

    reached = [(stop['gap_mm']/1000/down,stop) for stop in confirmed
               if (down:=downward(stop)) > _TRAVEL_TOL_M]
    earliest = min((v for v,_ in reached),default=math.inf)
    if earliest <= rocking_starts+_FRACTION_TOL:
        fraction = min(earliest,rocking_starts)
        contacts = [stop for approach,stop in reached if abs(approach-earliest)<=_FRACTION_TOL]
        plane = tuple(fraction*v for v in full_plane)
        unknown_stops = [stop for stop in unknown if fraction*downward(stop)>_TRAVEL_TOL_M]
        shares = {key:initial[key]+fraction*(full[key]-initial[key]) for key in remaining}
        load_paths = [eq.points[key] for key,share in shares.items() if share>_FRACTION_TOL]
        if fraction < 1-_FRACTION_TOL:
            load_paths.append(eq.points[failed])
        record.update(stage='载荷转移阶段',release_fraction=fraction,contacts=contacts,
                      projection_m=_project_gravity(_tilted_point(cg,plane,height),grade),
                      load_paths_m=convex_hull(load_paths),unknown_stops=unknown_stops,
                      failed_remaining_kN=normal*initial[failed]*(1-fraction),
                      transfer_per_suspension_kN={key:normal*max(0.,share)/eq.counts[key]
                                                 for key,share in shares.items()})
        record['state'] = '限位数据不完整' if unknown_stops else '载荷转移阶段首触'
        if requested_settled_analysis(stops):
            record['settled'] = settled_contacts(stops,eq,failed,initial,scenario['projection_m'],normal,limit,plane=plane)
        return record

    unknown_stops = [stop for stop in unknown if rocking_starts*downward(stop)>_TRAVEL_TOL_M]
    record['unknown_stops'] = unknown_stops
    record['release_fraction'] = rocking_starts
    if not unloads:
        record.update(stage='载荷转移阶段', projection_m=scenario['projection_m'],
                      load_paths_m=list(positions), remaining_state=scenario['state'])
        record['state'] = '限位数据不完整' if unknown_stops else '载荷转移完成，未触限位'
        return record
    if len(unloads)!=1:
        record['state'] = '多个剩余回路同时卸载，转轴待核'
        return record

    pivot = [key for key in remaining if key not in unloads]
    record['pivot'] = pivot
    record['pivot_m'] = [eq.points[key] for key in pivot]
    record['stage'] = '绕剩余两点转动'
    plane = tuple(rocking_starts*v for v in full_plane)
    a,b = (_tilted_point(eq.points[key],plane) for key in pivot)
    moved_cg = _tilted_point(cg,plane,height)
    arm = _delta(b,a)
    axis = tuple(v/math.hypot(*arm) for v in arm)
    torque = _dot(axis,_cross(_delta(moved_cg,a),(*grade,-1.)))
    if abs(torque)<=1e-9:
        record['state'] = '转轴上重力矩接近零，转向待核'
        return record
    if torque<0:
        axis = tuple(-v for v in axis)
    released = _rotation_curve(_tilted_point(eq.points[unloads[0]],plane),a,axis)
    if released[2][2] < -_TRAVEL_TOL_M:
        record['state'] = '预计转向会压回已卸载回路'
        return record

    trials = []
    for stop in confirmed:
        curve = _rotation_curve(_tilted_point(_location(stop),plane),a,axis)
        angle = _first_descent(curve,-stop['gap_mm']/1000)
        if angle is not None:
            trials.append((angle,stop,curve))
    angle = min((entry[0] for entry in trials),default=math.pi/2)
    recontact = _first_descent(released,_on_curve(released,0.)[2])
    if recontact is not None and recontact < angle-_FRACTION_TOL:
        record['state'] = '已卸载回路可能先恢复接触，需续算'
        return record
    record['unknown_stops'] = [stop for stop in unknown
                               if _descends(_rotation_curve(_tilted_point(_location(stop),plane),a,axis),angle)]
    if not trials:
        record['state'] = '限位数据不完整' if record['unknown_stops'] else '未找到可达限位'
        return record
    contacts = []
    for value,stop,curve in trials:
        if abs(value-angle)<=_FRACTION_TOL:
            x,y,_ = _on_curve(curve,angle)
            contacts.append({**stop,'projected_m':(x,y)})
    projection = _project_gravity(_on_curve(_rotation_curve(moved_cg,a,axis),angle),grade)
    support = convex_hull([*record['pivot_m'],*(p['projected_m'] for p in contacts)])
    record.update(angle_deg=math.degrees(angle),contacts=contacts,projection_m=projection,support_m=support)
    if len(support)>=3:
        record['margin_m'] = polygon_margin(support,projection)
        contact_reactions(record,eq,pivot,normal,limit,stops['limit_kN'])
    else:
        record['state'] = '限位支承退化'
    if requested_settled_analysis(stops):
        def at_first_contact(point):
            return _on_curve(_rotation_curve(_tilted_point(point,plane),a,axis),angle)

        record['settled'] = settled_contacts(stops,eq,failed,initial,projection,normal,limit,
                                             reference_pose=at_first_contact)
    return record


def analyse_four_circuit_contact(config,eq,scenarios,cg,height,grade,normal,limit):
    projection = cg[0]+height*grade[0],cg[1]+height*grade[1]
    initial = eq.shares(*projection,normal)
    return [_record_failure(eq,case,config,grade,cg,height,normal,limit,initial) for case in scenarios]
