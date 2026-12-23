"""Partial checks share the parser rules without requiring a complete project."""
from .collapse_contact import parse_mechanical_stops
from .hydraulic_layout import HydraulicLayout
from .model_input import (STANDARD_MODES, _explicit_columns, _hydraulic_number,
                          _layout_dimensions, _manual_support_points, _trailer_outline)
from .plane import convex_hull
from .suspension_rating import parse_suspension_ratings


def check_manual_layout(model):
    if _explicit_columns(model) is not None or model.get('manual') is not True:
        raise ValueError('此检查适用于手工输入的标准三点编点')
    _manual_support_points(model,_hydraulic_number(model,'b_m','左右纵列距'))
    return {'valid':True}


def check_beam_input(model):
    """Run the same longitudinal analysis before later input groups are filled."""
    from app.core.beam import calculate_beam
    from app.core.calcstep import CalcLog

    if model.get('beam_enabled') is not True:
        raise ValueError('请先启用挂车受力与变形计算')
    axles, pitch = _layout_dimensions(model)
    p = {'n':axles, 'a_m':pitch, 'm1_t':_hydraulic_number(model, 'm1_t')}
    columns = _explicit_columns(model)
    if columns is not None:
        layout = HydraulicLayout.from_model(model,columns,axles,pitch)
        p['hydraulic_layout'] = layout
        if layout.springs:
            p.update({key: _hydraulic_number(model, key) for key in ('m2_t', 'xg_mm', 'yg_mm')})
    else:
        if model.get('manual'):
            p['manual_points'] = _manual_support_points(model,_hydraulic_number(model,'b_m','左右纵列距'))
        p['mode'] = model.get('mode')
        if p['mode'] not in STANDARD_MODES:
            raise ValueError('请选择标准三点编点方式')
        n1 = _hydraulic_number(model,'n1','一点组轴数')
        n2 = _hydraulic_number(model,'n2','两点组轴数')
        if not (n1.is_integer() and n2.is_integer() and n1+n2==axles):
            raise ValueError('两组轴数须为正整数，且合计等于总轴数')
        p.update(n1=int(n1), n2=int(n2))
    calculate_beam(p,model,CalcLog())
    return {'valid':True}


def preview_hydraulic_layout(model):
    columns = _explicit_columns(model)
    if columns is None:
        raise ValueError('编点检查适用于逐悬架编点')
    n, pitch = _layout_dimensions(model)
    layout = HydraulicLayout.from_model(model, columns, n, pitch)
    equilibrium = layout.equilibrium()
    parse_mechanical_stops(model, layout)
    if model.get('circuit_suspension_limits_kN') is not None:
        default = _hydraulic_number(model, 'suspension_limit_kN')
        parse_suspension_ratings(model['circuit_suspension_limits_kN'],equilibrium.points,default)
    outline = _trailer_outline(model, n, pitch, layout.column_y[-1] - layout.column_y[0])
    return {
        'station_x_m': layout.station_x,
        'column_y_m': layout.column_y,
        'circuits': [{'group': group, 'x_m': x, 'y_m': y, 'count': equilibrium.counts[group]}
                     for group, (x, y) in equilibrium.points.items()],
        'footprint_m': convex_hull(equilibrium.points.values()),
        'trailer_outline_mm': outline,
    }
