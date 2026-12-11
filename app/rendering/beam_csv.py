"""Export beam breakpoints and displacement control sections."""
from bisect import bisect_right
import csv
from io import StringIO


SECTION_FILENAME = '纵梁截面明细.csv'
SECTION_COLUMNS = (
    '距前端横梁 / m',
    '弯矩 / kN·m',
    '前侧切向力 / kN',
    '后侧切向力 / kN',
    '弹性变形 / mm',
    '加载后线形 / mm',
)


def export_beam_csv(structural):
    if not structural:
        raise ValueError('请先启用挂车受力与变形计算')
    points = {point['x']: point for point in structural['curve']}
    steps = structural['shear_steps']
    stations = [step['x'] for step in steps]
    rows = set(stations)
    for kind in ('deflection','loaded_profile'):
        for entry in structural['extremes'].get(kind, ()):
            rows.update(x for region in entry.get('regions_m', [(entry['x_m'],entry['x_m'])]) for x in region)
    output = StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(SECTION_COLUMNS)
    for x in sorted(rows):
        point = points[x]
        shear = steps[bisect_right(stations,x)-1]
        front = shear['left_kN'] if shear['x']==x else shear['right_kN']
        writer.writerow((
            x, point['moment'], front, shear['right_kN'],
            point['deflection'], point['loaded_profile_mm'],
        ))
    return output.getvalue().encode('utf-8-sig')
