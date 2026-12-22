"""Read solver coordinates before applying sheet-specific rotations or reflections."""


def circuit_points_m(hydraulic):
    return {c['group']: (c['x_m'], c['y_m']) for c in hydraulic['circuits']}


def standard_points_m(result):
    return {k: (result[f'x{k}_mm']/1000, result[f'y{k}_mm']/1000) for k in 'ABC'}


def centre_m(result):
    return result['xg_mm']/1000, result['yg_mm']/1000
