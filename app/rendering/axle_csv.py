"""Export vehicle and cargo reactions by suspension position and axle line."""
import csv
from io import StringIO


AXLE_FILENAME = '逐轴与逐悬架静载.csv'
AXLE_COLUMNS = (
    '轴线', '纵列', '回路', '启用悬架数', '轴线纵向坐标 / m', '纵列横向坐标 / m',
    '水平面法向力 / kN', '水平面状态', '给定坡面法向力 / kN', '给定坡面状态',
)


def export_axle_csv(hydraulic):
    if not hydraulic or 'axle_loads' not in hydraulic:
        raise ValueError('逐轴静载明细适用于逐悬架编点')
    data = hydraulic['axle_loads']
    output = StringIO(newline='')
    writer = csv.writer(output)
    limits = hydraulic.get('circuit_limits_kN')
    writer.writerow((*AXLE_COLUMNS,'采用单悬架额定载荷 / kN') if limits else AXLE_COLUMNS)
    blank_rating = [None] if limits else []
    for row in data['rows']:
        for column, (y,cell) in enumerate(zip(data['columns_m'],row['cells']),1):
            writer.writerow([row['axle'],column,cell['group'],int(cell['group'] is not None),row['x_m'],y,
                             cell['level']['force_kN'],cell['level']['state'],
                             cell['route']['force_kN'],cell['route']['state'],
                             *([limits.get(cell['group'])] if limits else [])])
        level, route = row['level']['force_kN'], row['route']['force_kN']
        writer.writerow([row['axle'],'轴线合计',None,row['enabled'],row['x_m'],None,
                         level,'支承范围外' if level is None else None,
                         route,'支承范围外' if route is None else None,*blank_rating])
    writer.writerow(['全车合计',None,None,sum(row['enabled'] for row in data['rows']),None,None,
                     data['total_kN']['level'],hydraulic['states']['level'],
                     data['total_kN']['route'],hydraulic['states']['route'],*blank_rating])
    return output.getvalue().encode('utf-8-sig')
