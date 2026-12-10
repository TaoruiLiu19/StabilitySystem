"""Export exact evaluated longitudinal beam stations for checking the plots."""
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
    output = StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(SECTION_COLUMNS)
    for shear in structural['shear_steps']:
        point = points[shear['x']]
        writer.writerow((
            shear['x'], point['moment'], shear['left_kN'], shear['right_kN'],
            point['deflection'], point['loaded_profile_mm'],
        ))
    return output.getvalue().encode('utf-8-sig')
