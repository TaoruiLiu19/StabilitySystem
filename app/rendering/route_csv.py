"""Machine-readable route checks with UTF-8 CSV output."""
import csv
from io import StringIO


def export_route_csv(hydraulic):
    route = hydraulic.get('route_sections') if hydraulic else None
    if not route:
        raise ValueError('请先填写并计算路段工况')
    dest = StringIO(newline='')
    writer = csv.writer(dest)
    groups = [c['group'] for c in hydraulic['circuits']]
    limits = hydraulic.get('circuit_limits_kN')
    rating_names = [f'{key} 回路额定单悬架 / kN' for key in groups] if limits else ['单悬架额定载荷 / kN']
    rating_values = [limits[key] for key in groups] if limits else [hydraulic['limit_kN']]
    writer.writerow(['路段','工况','道路纵坡 / %','道路横坡 / %','制动惯性力 / kN','有符号侧风 / kN',
                     '风力作用高 / m','法向总荷载 / kN','最小边线余量 / mm','给定附着系数',
                     '附着需求','附着判定','支承判定',*rating_names,
                     *(f'{key} 回路单悬架 / kN' for key in groups)])
    for s in route['sections']:
        name = s['name']
        if name.startswith(('=','+','-','@','＝','＋','－','＠')):
            name = "'"+name
        for c in s['cases']:
            writer.writerow([name,c['name'],s['longitudinal_pct'],s['cross_pct'],c['brake_kN'],c['wind_kN'],
                             s['wind_height_m'],s['normal_kN'],c['margin_m']*1000,s['adhesion'],
                             c['adhesion_required'],c['adhesion_state'],c['support_state'],*rating_values,
                             *(c['per_suspension_kN'][key] if c['support_state']!='支承范围外' else None for key in groups)])
    return dest.getvalue().encode('utf-8-sig')
