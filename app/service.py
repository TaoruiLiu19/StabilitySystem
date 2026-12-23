"""Public client API. One independent calculation snapshot per call."""
import math
from dataclasses import asdict

from app.core.hydraulic_layout import HydraulicLayout, calculate_hydraulic_layout, circuit_groups
from app.core.model_input import (
    ACCUMULATOR_FIELDS, CASE_DOCUMENT_FIELDS, CURVE_REPLACES, GRADING_DEFAULTS,
    HYDRAULIC_LABELS, INTEGERS, MAX_CASE_DOCUMENT_LENGTH, NONPOSITIVE_ALLOWED,
    NUMBERS, STANDARD_MODES, SWITCH_DEFAULTS, GradingParameters, ModelInput, SolverParameters,
    calculation_basis as _calculation_basis, parse_hydraulic_model, parse_model,
)
from app.core.preflight import check_beam_input, check_manual_layout, preview_hydraulic_layout
from app.core.stability import StabilitySolver
from app.project_file import check_project
# Public aliases retained for clients that imported these names before R3.
from app.core import calibration as CAL
from app.core.collapse_contact import parse_mechanical_stops
from app.core.plane import convex_hull
from app.core.route_loads import parse_route_loads
from app.core.route_sections import parse_route_sections
from app.core.suspension_rating import parse_suspension_ratings
from config import APP_VERSION, SOLVER_VERSION, K1, TABLE_3_2_MU_S, TABLE_3_4_WIND, TERRAIN_DESC


def calculate_raw(model):
    check_project(model)
    p = parse_model(model)
    out = calculate_hydraulic_layout(p) if 'hydraulic_layout' in p else StabilitySolver(p).run()
    _attach_beam(model, p, out)
    _assess(p, out)
    return p, out


def _attach_beam(model, p, out):
    enabled = model.get('beam_enabled', False)
    if not isinstance(enabled, bool):
        raise ValueError('挂车受力与变形开关必须为布尔值')
    if enabled:
        from app.core.beam import calculate_beam
        out['results']['structural'] = calculate_beam(p, model, out['steps'])


def _assess(p, out):
    """Assess before adding the informational legacy coefficient warning."""
    from app.core.assessment import assessment
    r = out['results']
    r['calculation_basis'] = _calculation_basis(p)
    r['assessment'] = assessment(p,r,out['warns'])
    if 'original_k1' in p:
        out['warns'].append(f"原模型 k1={p['original_k1']:g}，本次统一按 k1={K1:g} 复算。")
    if 'level' in r:
        r['level_advice'] = r['assessment']['advice']


def calculate(model):
    _, out = calculate_raw(model)
    return serialize_result(out)


def _clean(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def serialize_result(out):
    return _clean({'results': out['results'], 'warnings': out['warns'],
                   'steps': [asdict(step) for step in out['steps']]})
