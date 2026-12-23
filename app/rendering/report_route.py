"""Road load and route section chapters."""
from app.presentation import professional_text
from .report_style import _p, _table


def _report_route_loads(doc, road, groups):
    _p(doc, '坡面力学校核', 12, True)
    adhesion = f"{road['adhesion']:.3f}" if road['adhesion'] is not None else '未填写'
    _p(doc, f"制动减速度 {road['brake_mps2']:+.2f} m/s²，侧风合力 {road['wind_kN']:.2f} kN"
            f"（{professional_text(road['wind_mode'])}），风力作用点高出稳定面 {road['wind_height_m']:.2f} m。道路附着系数 {adhesion}。", 11)
    _p(doc, '回路各栏为单悬架法向载荷，单位 kN。', 10.5)
    rows = [[c['name'],*(f"{c['per_suspension_kN'][g]:.2f}" if c['support_state']!='支承范围外' else '—' for g in groups),c['support_state'],
             f"{c['adhesion_required']:.3f}",c['adhesion_state']] for c in road['cases']]
    _table(doc, rows, header=['工况',*groups,'支承判定','附着需求','整体附着'])
    if road['wind_thresholds']:
        _p(doc, '指定制动下侧风首次边界（未计安全系数）', 11, True)
        rows = [[e['direction'], f"{e['wind_kN']:.2f} kN" if e['wind_kN'] is not None else '—',e['reason']]
                for e in road['wind_thresholds']]
        _table(doc,rows,header=['风力方向','边界侧风','控制项'])


def _report_route_sections(doc, route):
    _p(doc,'多路段工况对比',12,True)
    summary = route['summary']
    _p(doc,f"按同一车货状态计算 {len(route['sections'])} 个勘测路段。{summary['alert_count']} 个路段需复核，"
           f"{summary['unchecked_count']} 个路段的附着待核。",11)
    rows = []
    conditions = []
    for section in route['sections']:
        result = section['summary']
        load, adhesion = result['load'],result['adhesion']
        alerts = list(result['alerts'])
        if adhesion is None:
            alerts.append('附着待核')
        rows.append([section['name'],f"{result['geometry']['margin_m']*1000:+.1f}",
                     f"{load['load_kN']:.2f}" if load else '—',f"{adhesion['ratio']:.1%}" if adhesion else '—',
                     '、'.join(alerts) or '静力筛查满足'])
        conditions.append([section['name'],f"{section['longitudinal_pct']:+.2f} / {section['cross_pct']:+.2f}",
                           f"{section['brake_mps2']:+.2f}",f"{section['wind_kN']:.2f} / {section['wind_height_m']:.2f}",
                           f"{section['adhesion']:.3f}" if section['adhesion'] is not None else '未测'])
    _table(doc,conditions,header=['路段','纵坡 / 横坡（%）','制动 / m/s²','侧风 kN / 作用高 m','附着系数'])
    _table(doc,rows,header=['路段','最小边线余量 / mm','控制悬架载荷 / kN','附着利用率','判定'])

    geometry, load, adhesion = (summary[key] for key in ('geometry','load','adhesion'))
    _p(doc,f"最小边线余量 {geometry['margin_m']*1000:+.1f} mm，{geometry['section']} · {geometry['case']}。",11)
    if load:
        rating = f" / 额定 {load['limit_kN']:g} kN" if 'limit_kN' in load else ''
        _p(doc,f"最高单悬架载荷利用率 {load['ratio']:.1%}，载荷 {load['load_kN']:.2f} kN{rating}。"
               f"{load['section']} · {load['case']} · {load['group']} 回路。",11)
    if adhesion:
        _p(doc,f"已填写附着系数的路段中，最高附着利用率 {adhesion['ratio']:.1%}，{adhesion['section']} · {adhesion['case']}。",11)
    _p(doc,'支承范围外的工况保留边线余量和附着需求，悬架峰值统计采用能建立支承平衡的工况。',11)
