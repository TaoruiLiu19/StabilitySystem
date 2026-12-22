"""Small planar statics and convex geometry utilities."""
import math


def dot(a, b):
    return a[0]*b[0] + a[1]*b[1]


def cross(a, b):
    return a[0]*b[1] - a[1]*b[0]


def difference(a, b):
    return a[0]-b[0], a[1]-b[1]


def triangle_shares(a, b, c, point):
    ab,ac,ap = difference(b,a),difference(c,a),difference(point,a)
    area = cross(ab,ac)
    b_share,c_share = cross(ap,ac)/area,cross(ab,ap)/area
    return 1.-b_share-c_share,b_share,c_share


def convex_hull(points):
    """Return distinct boundary vertices in counterclockwise order."""
    points = sorted(set(points))
    if len(points) <= 2:
        return points

    def chain(sequence):
        result = []
        for point in sequence:
            while len(result) > 1 and cross(difference(result[-1],result[-2]),difference(point,result[-1])) <= 0:
                result.pop()
            result.append(point)
        return result

    return chain(points)[:-1] + chain(reversed(points))[:-1]


def polygon_margin(points, location):
    """Signed least normal distance from a point to a convex hull edge."""
    hull = convex_hull(points)
    return min(cross(difference(b,a),difference(location,a))/math.dist(a,b)
               for a,b in zip(hull,hull[1:]+hull[:1]))


def vector_dot(a, b):
    return math.fsum(x*y for x, y in zip(a, b))
