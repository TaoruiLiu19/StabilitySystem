"""Multi-circuit hydraulic support equilibrium (6+ circuits, twin trailers).

The model is a small-displacement energy minimisation:
* each hydraulic circuit is an equivalent linear vertical spring K (kN/mm)
  acting at its suspension-resultant position with rest height e (mm);
* circuits connected by an open valve group share pressure, so they are
  merged into one pressure group whose force is proportional to suspension
  count (equal load per identical suspension);
* for two side-by-side trailers, each trailer has its own vertical plane
  (vertical, pitch and roll) and the trailers are joined by vertical shear
  springs and a relative-roll (torsional) spring.
Only compressive support reactions are retained by an active-set iteration.
"""
from dataclasses import dataclass
import math

from .four_circuit import CircuitSpring


# ----------------------------------------------------------------------
# Small dense linear algebra
# ----------------------------------------------------------------------
def _solve_linear(matrix, rhs):
    n = len(rhs)
    a = [list(map(float, row)) + [float(rhs[i])] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[pivot][col]) < 1e-12:
            raise ValueError('多回路支承刚度矩阵奇异，请检查刚度、回路互联和布置')
        if pivot != col:
            a[col], a[pivot] = a[pivot], a[col]
        inv = 1.0 / a[col][col]
        for j in range(col, n + 1):
            a[col][j] *= inv
        for r in range(n):
            if r == col:
                continue
            factor = a[r][col]
            if abs(factor) < 1e-18:
                continue
            for j in range(col, n + 1):
                a[r][j] -= factor * a[col][j]
    return [a[i][n] for i in range(n)]


def _add_outer(matrix, indices, vector, stiffness):
    for i, vi in zip(indices, vector):
        for j, vj in zip(indices, vector):
            matrix[i][j] += stiffness * vi * vj


@dataclass
class _Support:
    keys: tuple
    point: tuple
    count: int
    stiffness: float
    offset: float
    body: int | None


class MultiCircuitEquilibrium:
    last_state: dict | None

    def __init__(self, points, counts, springs, pressure_groups=None,
                 trailer_of=None, coupling=None, coupling_points=None):
        self.points = dict(points)
        self.counts = dict(counts)
        self.springs = dict(springs)
        groups = [tuple(g) for g in (pressure_groups or [(key,) for key in points])]
        self.pressure_groups = tuple(groups)
        self.trailer_of = dict(trailer_of) if trailer_of else None
        self.coupling = dict(coupling or {})
        self.coupling_points: tuple[float, ...] = tuple(coupling_points or ())
        self.last_state = None
        self.twinned = bool(self.trailer_of) and all(
            len({self.trailer_of[k] for k in group}) == 1 for group in self.pressure_groups)

    # ------------------------------------------------------------------
    def _supports(self, exclude=frozenset()):
        supports = []
        for group in self.pressure_groups:
            members = [key for key in group if key not in exclude]
            if not members:
                continue
            total_count = sum(self.counts[key] for key in members)
            if total_count <= 0:
                continue
            total_stiffness = math.fsum(self.springs[key].stiffness_kN_mm for key in members)
            x = math.fsum(self.counts[key] * self.points[key][0] for key in members) / total_count
            y = math.fsum(self.counts[key] * self.points[key][1] for key in members) / total_count
            e = (math.fsum(self.springs[key].stiffness_kN_mm * self.springs[key].rest_offset_mm
                           for key in members) / total_stiffness)
            body = None
            if self.twinned and self.trailer_of is not None:
                bodies = {self.trailer_of[key] for key in group}
                body = next(iter(bodies)) if len(bodies) == 1 else None
            supports.append(_Support(tuple(members), (x, y), total_count,
                                     total_stiffness, e, body))
        return supports

    def _solve_single(self, supports, x, y, normal):
        # Unknowns: downward plane d(x,y) = c + ux*x + uy*y  [mm, mm/m].
        if not supports:
            return {}
        a = [[0.0] * 3 for _ in range(3)]
        b = [normal, normal * x, normal * y]
        for s in supports:
            h = (1.0, s.point[0], s.point[1])
            _add_outer(a, (0, 1, 2), h, s.stiffness)
            for i in range(3):
                b[i] -= s.stiffness * s.offset * h[i]
        q = _solve_linear(a, b)
        reactions = {}
        for s in supports:
            d = q[0] + q[1] * s.point[0] + q[2] * s.point[1]
            reactions[s.keys] = s.stiffness * (d + s.offset)
        return reactions

    def _solve_twin(self, supports, x, y, normal):
        # Unknowns: [c0, ux0, uy0, c1, ux1, uy1].
        a = [[0.0] * 6 for _ in range(6)]
        share = float(self.coupling.get('load_share', 0.5))
        weights = (share, 1.0 - share)
        b = [0.0] * 6
        for body, w in enumerate(weights):
            offset = 3 * body
            b[offset] += normal * w
            b[offset + 1] += normal * w * x
            b[offset + 2] += normal * w * y
        for s in supports:
            body = s.body if s.body is not None else 0
            offset = 3 * body
            h = (1.0, s.point[0], s.point[1])
            _add_outer(a, (offset, offset + 1, offset + 2), h, s.stiffness)
            for i in range(3):
                b[offset + i] -= s.stiffness * s.offset * h[i]
        # Vertical coupling springs at front/rear connector locations.
        kz = float(self.coupling.get('vertical_kN_mm', 0.0))
        if kz > 0 and self.coupling_points:
            each = kz / len(self.coupling_points)
            offset_mm = float(self.coupling.get('height_offset_mm', 0.0))
            for xc in self.coupling_points:
                v = (-1.0, -xc, 0.0, 1.0, xc, 0.0)
                _add_outer(a, range(6), v, each)
                for i in range(6):
                    b[i] -= each * offset_mm * v[i]
        # Relative roll / torsional spring.
        k_phi = float(self.coupling.get('roll_kNm_per_deg', 0.0))
        if k_phi > 0:
            # kN·m/deg -> kN·mm per (mm/m)^2 coefficient:
            # k_rad = k_phi*180/pi [kN·m/rad]; angle = uy_diff/1000;
            # energy = 0.5*k_rad*1000*(uy_diff/1000)^2 = 0.5*(k_rad/1000)*uy_diff^2.
            k_eff = (k_phi * 180.0 / math.pi) / 1000.0
            v = (0.0, 0.0, -1.0, 0.0, 0.0, 1.0)
            _add_outer(a, range(6), v, k_eff)
        q = _solve_linear(a, b)
        self.last_state = {
            'relative_vertical_mm': q[3] - q[0],
            'relative_roll_deg': math.degrees((q[5] - q[2]) / 1000.0),
            'relative_pitch_deg': math.degrees((q[4] - q[1]) / 1000.0),
            'deck_height_mm': float(self.coupling.get('height_offset_mm', 0.0)),
        }
        reactions = {}
        for s in supports:
            body = s.body if s.body is not None else 0
            off = 3 * body
            d = q[off] + q[off + 1] * s.point[0] + q[off + 2] * s.point[1]
            reactions[s.keys] = s.stiffness * (d + s.offset)
        return reactions

    def _shares_excluding(self, x, y, normal, *, compression_only=True, exclude=frozenset()):
        supports = self._supports(exclude)
        if not supports:
            return {key: 0.0 for key in self.points}
        active = list(supports)
        solver = self._solve_twin if self.twinned else self._solve_single
        result = None
        for _ in range(len(supports) + 2):
            try:
                result = solver(active, x, y, normal)
            except ValueError:
                # Fall back to the full signed solution for diagnostics.
                result = solver(supports, x, y, normal)
                active = supports
                break
            if not compression_only:
                break
            negative = [s for s in active
                        if result.get(s.keys, 0.0) < -1e-7 * max(1.0, abs(normal))]
            if not negative:
                break
            reactions = result
            worst = min(negative, key=lambda s: reactions[s.keys])
            active = [s for s in active if s is not worst]
            if not active:
                result = solver(supports, x, y, normal)
                break
        # Distribute a pressure group's reaction to its member circuits.
        fractions = {key: 0.0 for key in self.points}
        if result is None:
            return fractions
        for s in supports:
            force = result.get(s.keys, 0.0)
            for key in s.keys:
                if s.keys and key in self.points:
                    fractions[key] = force * (self.counts[key] / s.count) / normal if normal else 0.0
        return fractions

    def shares(self, x: float, y: float, normal: float, *, compression_only: bool = True) -> dict[str, float]:
        return self._shares_excluding(x, y, normal, compression_only=compression_only)

    def shares_without(self, failed, x, y, normal):
        return self._shares_excluding(x, y, normal, compression_only=True, exclude=frozenset((failed,)))

    def loss_distances(self, x, y):
        # For 6 circuits with mechanical limits not modelled, report distance to hull.
        from .plane import polygon_margin
        return {key: max(0.0, polygon_margin(self.points.values(), (x, y)))
                for key in self.points}


def parse_interconnects(text, groups):
    """Parse 'A-D,B-E' or 'A,D;B,E' into pressure groups."""
    if text is None or (isinstance(text, str) and not text.strip()):
        return tuple((key,) for key in groups)
    if isinstance(text, (list, tuple)):
        raw_groups = []
        for item in text:
            if isinstance(item, str):
                raw_groups.append([part.strip() for part in item.replace('，', ',').replace('、', ',').replace('+', ',').split(',') if part.strip()])
            elif isinstance(item, (list, tuple)):
                raw_groups.append([str(part).strip() for part in item])
            else:
                raise ValueError('阀组互联格式应为 A-D,B-E')
    elif isinstance(text, str):
        group_texts = [part.strip() for part in text.replace('；', ';').split(';') if part.strip()]
        raw_groups = []
        for part in group_texts:
            parts = [p.strip() for p in part.replace('，', ',').replace('、', ',').replace('/', ',').replace('+', ',').replace('-', ',').split(',') if p.strip()]
            raw_groups.append(parts)
    else:
        raise ValueError('阀组互联格式应为 A-D,B-E')
    parent = {key: key for key in groups}
    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra
    for members in raw_groups:
        if len(members) < 2:
            raise ValueError('阀组互联每行至少填写两个回路，例如 A-D')
        for key in members:
            if key not in parent:
                raise ValueError(f'阀组互联包含未知回路：{key}')
        for key in members[1:]:
            union(members[0], key)
    merged = {}
    for key in groups:
        merged.setdefault(find(key), []).append(key)
    # Preserve logical order A..F.
    return tuple(sorted(merged.values(), key=lambda g: [list(groups).index(k) for k in g]))


def parse_coupling(model, layout, groups):
    """Parse twin-trailer connection parameters for 6-circuit models."""
    twinned = bool(model.get('twin_trailer_enabled', False))
    coupling = {
        'vertical_kN_mm': float(model.get('twin_coupling_vertical_kN_mm') or 0.0),
        'roll_kNm_per_deg': float(model.get('twin_coupling_roll_kNm_per_deg') or 0.0),
        'height_offset_mm': float(model.get('twin_deck_height_mm') or 0.0),
        'load_share': float(model.get('twin_load_share_left') or 0.5),
        'traction_kN': float(model.get('twin_traction_force_kN') or 0.0),
    }
    for key, label in (('vertical_kN_mm', '车组连接竖向刚度'), ('roll_kNm_per_deg', '车组连接扭转刚度')):
        value = coupling[key]
        if not math.isfinite(value) or value < 0:
            raise ValueError(f'{label}须为非负有效数字')
    if not (0.0 < coupling['load_share'] < 1.0):
        raise ValueError('左车荷载分配比例须在 0 与 1 之间')
    if coupling['traction_kN'] and not math.isfinite(coupling['traction_kN']):
        raise ValueError('牵引连接力须为有效数字')
    if len(groups) != 6:
        return None
    trailer_of = None
    if twinned and layout.column_y and len(layout.column_y) == 4:
        # Left trailer: columns 0,1 and circuits A/B/C; right trailer: columns 2,3, D/E/F.
        trailer_of = {}
        for key in 'ABC':
            trailer_of[key] = 0
        for key in 'DEF':
            trailer_of[key] = 1
        # Reject assignments that put right-trailer suspensions into A/B/C columns.
        left_circuits = {'A', 'B', 'C'}
        right_circuits = {'D', 'E', 'F'}
        for row in layout.grid:
            for j, cell in enumerate(row):
                if cell == '-':
                    continue
                if j < 2 and cell not in left_circuits:
                    raise ValueError(f'横向拼车：左侧（第 1-2 纵列）悬架应仅使用 A/B/C 回路，当前发现 {cell} 回路')
                if j >= 2 and cell not in right_circuits:
                    raise ValueError(f'横向拼车：右侧（第 3-4 纵列）悬架应仅使用 D/E/F 回路，当前发现 {cell} 回路')
    elif twinned:
        raise ValueError('横向拼车须使用 4 纵列与 6 回路（每台车 3 个独立回路）')
    # Coupling x positions at the extreme axle stations (front and rear).
    points = (min(layout.station_x), max(layout.station_x)) if layout.station_x else ()
    return {'coupling': coupling, 'trailer_of': trailer_of,
            'coupling_points': points, 'twinned': twinned}
