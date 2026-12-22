"""One assessment shared by the desktop, comparison, JSON and Word."""
from .route_loads import SUPPORT_OK

PASS, FAIL, REVIEW, OFF = '满足', '不满足', '待核', '未启用'


def road_peak(h):
    road = h['road_loads']
    if not road:
        return None
    ratings = h.get('circuit_limits_kN', {})
    candidates = []
    for case in road['cases']:
        if case['support_state']=='支承范围外':
            continue
        for group,load in case['per_suspension_kN'].items():
            limit = ratings.get(group,h['limit_kN'])
            candidates.append(dict(group=group,case=case['name'],load=load,limit=limit,ratio=load/limit))
    return max(candidates,key=lambda c:c['ratio'],default=None)


def assessment(p, r, warnings):
    rows = []

    def add(key,label,detail,state,display=None):
        if isinstance(state,bool):
            state = PASS if state else FAIL
        rows.append(dict(key=key,label=label,detail=detail,state=state,display=display or state))

    h = r.get('hydraulic')
    if h:
        for key,label in [('level','水平静载'),('route','给定坡面静载')]:
            state = h['states'][key]
            ratio,group = max((c[key+'_per_suspension_kN']/h.get('circuit_limits_kN',{}).get(c['group'],h['limit_kN']),c['group'])
                              for c in h['circuits'])
            detail = f'{group} 回路最高利用率 {ratio:.1%}' if state!='支承范围外' else '无有效静载'
            if key=='level' and h['minimum_angle_deg'] is not None:
                detail += f" · 最小几何角 {h['minimum_angle_deg']:.3f}°"
            add(key,label,f'{state} · {detail}',state=='静载满足')
        road = h['road_loads']
        if road:
            peak = road_peak(h)
            bad = [c for c in road['cases'] if c['support_state']!=SUPPORT_OK or c['adhesion_state']=='整体附着不足']
            detail = (f"{peak['case']} · {peak['group']} 回路 {peak['load']:.2f} / {peak['limit']:g} kN"
                      if peak else '无有效静载')
            if bad:
                detail += f"；{len(bad)} 项异常，含 {bad[0]['name']}（{bad[0]['support_state']}，{bad[0]['adhesion_state']}）"
            add('road','给定坡面力学筛查',detail,not bad)
            if (road.get('wind_estimate') or {}).get('above_table'):
                add('wind_table','侧风查表高度','超过教材最高档',REVIEW)
            mu = road['adhesion']
            demand = max(c['adhesion_required'] for c in road['cases'])
            add('adhesion','整体附着',f"需求 {demand:.4f}，给定 {mu if mu is not None else '未填'}",
                REVIEW if mu is None else all(c['adhesion_state']!='整体附着不足' for c in road['cases']))
        else:
            add('road','坡面力学筛查','仅计算静载',OFF)
        if h['route_sections']:
            route = h['route_sections']['summary']
            edge = route['geometry']
            count, pending = route['alert_count'], route['unchecked_count']
            add('routes','多路段力学筛查',
                f"最小余量 {edge['margin_m']*1000:.1f} mm · {edge['section']} · {edge['case']}",
                FAIL if count else REVIEW if pending else PASS,
                f"{FAIL if count else REVIEW} · {count} 段需复核，{pending} 段附着待核" if count or pending else PASS)
            if any((s.get('wind_estimate') or {}).get('above_table') for s in h['route_sections']['sections']):
                add('route_wind_table','路段查表高度','有路段超过教材最高档',REVIEW)
            if count and pending:
                add('routes_pending','路段附着资料',f"{pending} 段未填写附着系数",REVIEW)
        st = h.get('stability')
        if st:
            actual = st.get('actual') or {}
            psi_txt = (f"{actual['psi_deg']:+.2f}°" if actual.get('psi_deg') is not None
                       else str(actual.get('state','未求得')))
            low = st.get('low_side') or {}
            heavy = low.get('heaviest_circuit')
            detail = (f"αk={st['ak_deg']:.2f}°，ψk={st['psik_deg']:.2f}°，β1={st['beta1_deg']:.2f}°，"
                      f"β2={st['beta2_deg']:.2f}°，给定横坡下 ψ实际={psi_txt}，等级 {st['level']}")
            if low.get('slope_low_side'):
                detail += f"；低侧 {low['slope_low_side']}"
            if heavy:
                detail += f"，承载最大回路 {heavy}"
            add('lateral', '横坡附加倾斜分级', detail, bool(st.get('lateral_ok')) and actual.get('psi_deg') is not None)
        for case in h['failure_cases']:
            state = case['state']
            ok_state = state in ('剩余三点静载满足', '剩余回路静载满足')
            add('loss_'+case['group'],case['group']+' 失压 · 无限位筛查',state,
                PASS if ok_state else REVIEW if h['collapse'] else FAIL)
        if not h['collapse']:
            add('contact','失压限位接触','未核对首触及接触后承载',OFF)
        for case in h['collapse']:
            state = case.get('remaining_state',case['state'])
            settled = case.get('settled',{}).get('state')
            states = [state] + ([settled] if settled else [])
            ok = {'静力条件满足','剩余三点静载满足','完全失压后静载满足'}
            hard = ('超载','失稳','边界','超出','未找到可达限位')
            status = FAIL if any(t in x for t in hard for x in states) else (
                PASS if states[-1] in ok and not case.get('unknown_stops') else REVIEW)
            add('contact_'+case['group'],case['group']+' 失压 · 限位',' · '.join(states),status)
    else:
        angle = r['alpha_deg']
        cross = f"给定 {p['tan_alpha_pct']:+.2f}%（{angle:+.2f}°），允许 {r['ak_deg']:.2f}°"
        if p['tan_alpha_pct']<0:
            cross = f"给定 {p['tan_alpha_pct']:g}%，按幅值 {angle:.2f}°，允许 {r['ak_deg']:.2f}°"
        actual = r.get('actual_lateral') or {}
        if actual.get('psi_deg') is None:
            cross += ' · ' + actual.get('state', '实际倾角未求得')
        add('cross','给定横坡',cross,r['lateral_ok'] and actual.get('psi_deg') is not None)
        units = r['initial_unit_kN']
        add('initial','水平单悬架静载','车货合计 · '+'，'.join(f'{k} {v:.2f}' for k,v in units.items())+
            f" kN，限值 {r['initial_limit_kN']:g} kN",r['initial_ok'])
        add('grade','双向纵坡',f"给定幅值 {r['gamma_deg']:.3f}°，上坡 {r['uphill_deg']:.3f}°，下坡 {r['downhill_deg']:.3f}°",
            r['longitudinal_ok'])
        add('wind','侧风校核',f"计算侧风 {r['Fw_kN']:.2f} kN，允许 {r['Fw_allow_kN']:.2f} kN",r['wind_ok'])
        add('collapse','塌点校核',f"第 {r['collapse_axle']} 轴右侧，重心高度 {r['H_mm']:.1f} mm，临界 {r['Hp_mm']:.1f} mm",r['collapse_ok'])
        if p.get('manual_points'):
            add('stop','手工编点限位','假定 C 回路位于对应外端轴，需核实实际限位位置',REVIEW)
        add('rating','教材稳定性等级',f"{r['level']} · 最小几何角 {r['minimum_angle_deg']:.3f}°（{r['critical_edge']} 边）",
            FAIL if r['level']=='不足' else REVIEW if r['level'] in ('Ⅰ1','Ⅰ2') else PASS)
        if abs(p['xg_mm'])>1e-9:
            old = r.get('wind_textbook_kN')
            other = f"{old:.3f} kN" if old is not None else "反力越界，未采用"
            add('wind_basis','偏心侧风口径',f"平衡式 {r['wind_balance_kN']:.3f} kN，教材停车式 {other}，取有效较小值",REVIEW)
        if 'strict_state' in r:
            add('strict','严格口径','两侧位移差迭代，尚需同工况实测验证',REVIEW)
        for i,warning in enumerate(warnings):
            add('warning_'+str(i),'参数适用性',warning,REVIEW)
    beam = r.get('structural')
    if beam:
        for key,label,field,unit in [('positive','正弯矩','positive_moment_kNm','kN·m'),
                                    ('negative','负弯矩','negative_moment_kNm','kN·m'),
                                    ('shear','剪力','shear_kN','kN'),('deflection','弹性变形','deflection_mm','mm')]:
            checked = beam['checks'][key]
            limit = beam['limits'][key+'_limit']
            add('beam_'+key,'车架 · '+label,
                f"{beam[field]:.3f} {unit}，限值幅度 {limit if limit is not None else '未填'}",
                REVIEW if checked is None else checked)
    else:
        add('beam','车架限值','未计算纵梁受力与变形',OFF)
    failed = [row['label'] for row in rows if row['state']==FAIL]
    pending = [row['label'] for row in rows if row['state']==REVIEW]
    status = FAIL if failed else REVIEW if pending else PASS
    advice = []
    if failed:
        advice.append('以下项目不满足，需调整后复算。'+'、'.join(failed))
    if pending:
        advice.append('尚需核实以下项目。'+'、'.join(pending))
    advice.append('结论仅覆盖已核项目，未启用项目不参与判定。请结合实车资料和运输方案复核。')
    return dict(state=status,rows=rows,failed=failed,pending=pending,advice=advice)
