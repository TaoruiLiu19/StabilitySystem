"""Unilateral linear support compatibility for four independent circuits."""
from dataclasses import dataclass
from itertools import combinations
import math

from .plane import cross, difference, triangle_shares
from .suspension_rating import suspension_rating


@dataclass(frozen=True)
class CircuitSpring:
    stiffness_kN_mm: float
    rest_offset_mm: float


def parse_circuit_springs(model, groups):
    if len(groups) == 3:
        return {}
    source = model.get('circuit_springs')
    if not isinstance(source, dict):
        raise ValueError('回路刚度：四回路或六回路须填写每组等效竖向刚度')
    springs = {}
    for key in groups:
        row = source.get(key)
        try:
            raw_k = row['stiffness_kN_mm']
            raw_h = row.get('rest_offset_mm')
            if isinstance(raw_k,bool) or isinstance(raw_h,bool):
                raise ValueError
            stiffness = float(raw_k)
            offset = float(raw_h) if raw_h not in (None,'') else 0.
        except (TypeError,ValueError,KeyError):
            raise ValueError(f'回路刚度：请填写 {key} 回路整组刚度和支承高度差') from None
        if not math.isfinite(stiffness) or stiffness <= 0 or not math.isfinite(offset):
            raise ValueError(f'回路刚度：{key} 回路刚度须为正值，高度差须为有效数字')
        springs[key] = CircuitSpring(stiffness,offset)
    return springs


@dataclass(frozen=True)
class FourCircuitEquilibrium:
    points: dict
    counts: dict
    springs: dict
    basis: tuple
    null_vector: dict

    @classmethod
    def from_supports(cls, points, counts, springs):
        basis = max(combinations(points,3),
                    key=lambda t: abs(cross(difference(points[t[1]],points[t[0]]),
                                            difference(points[t[2]],points[t[0]]))))
        a,b,c = (points[key] for key in basis)
        span = max(math.dist(p,q) for p,q in combinations(points.values(),2))
        if abs(cross(difference(b,a),difference(c,a))) <= 1e-8*span**2:
            raise ValueError('悬架布置：回路合力位置共线或接近共线')
        remainder = next(key for key in points if key not in basis)
        null_vector = {key:-fraction for key,fraction in zip(basis,triangle_shares(a,b,c,points[remainder]))}
        null_vector[remainder] = 1.
        return cls(points,counts,springs,basis,null_vector)

    def shares(self, x: float, y: float, normal: float, *, compression_only: bool = True) -> dict[str, float]:
        """Return reaction fractions using the given normal load in kN.

        The equilibrium equations leave one unknown reaction. Compatibility
        minimizes complementary energy in that one-dimensional affine space.
        Compression-only support constrains the unknown to a closed interval.
        Outside the footprint the signed linear solution is diagnostic only.
        """
        a,b,c = (self.points[key] for key in self.basis)
        base = dict(zip(self.basis,triangle_shares(a,b,c,(x,y))))
        direction = self.null_vector
        flexibility = {key:1/spring.stiffness_kN_mm for key,spring in self.springs.items()}
        offset = {key:spring.rest_offset_mm for key,spring in self.springs.items()}
        scale = math.fsum(flexibility[k]*direction[k]**2 for k in direction)
        free = math.fsum(direction[k]*(offset[k]/normal - flexibility[k]*base.get(k,0.))
                         for k in direction)/scale
        t = free
        if compression_only:
            lower,upper = 0.,1.
            feasible = True
            for key,value in base.items():
                coefficient = direction[key]
                if coefficient > 1e-14:
                    lower = max(lower,-value/coefficient)
                elif coefficient < -1e-14:
                    upper = min(upper,-value/coefficient)
                elif value < -1e-10:
                    feasible = False
            if feasible and lower <= upper + 1e-10:
                t = min(max(free,lower),upper)
        return {key: base.get(key,0.) + direction[key]*t for key in self.points}


def failure_static_checks(eq, point, force, limit):
    """Remove each circuit in turn and check the remaining three-point plane."""
    result = []
    for failed in eq.points:
        remaining = [key for key in eq.points if key != failed]
        a,b,c = (eq.points[key] for key in remaining)
        span = max(math.dist(p,q) for p,q in combinations((a,b,c),2))
        area = abs(cross(difference(b,a),difference(c,a)))
        case = {'group':failed,'remaining':remaining,'projection_m':point,'per_suspension_kN':{},'circuits_kN':{}}
        result.append(case)
        if area <= 1e-8*span**2:
            case['state'] = '剩余支承共线'
            continue
        shares = triangle_shares(a,b,c,point)
        if min(shares)<-1e-9:
            case['state'] = '超出剩余支承范围'
            continue
        case['circuits_kN'] = {key:max(0.,v)*force for key,v in zip(remaining,shares)}
        case['per_suspension_kN'] = {key:value/eq.counts[key] for key,value in case['circuits_kN'].items()}
        case['state'] = ('剩余支承边界' if min(shares)<=1e-9 else
                         '剩余回路超载' if any(load>suspension_rating(limit,key)+1e-9*force
                                             for key,load in case['per_suspension_kN'].items()) else
                         '剩余三点静载满足')
    return result
