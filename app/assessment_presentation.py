"""Professional assessment wording and follow-up actions; no engineering verdicts are recalculated."""
from app.core.assessment import PASS, FAIL, REVIEW, OFF, road_peak
from app.core.route_loads import SUPPORT_OK
from app.drawing_catalog import drawing_catalog_payload
from app.presentation import professional_text

RATINGS = {PASS: '合格', FAIL: '不合格', REVIEW: '待核定', OFF: '未启用'}

# These are review actions for the reported condition, not field instructions.
ACTIONS = {
    'cross': '复测控制路段横坡，复核车货组合重心与编点；调整路线或车货方案后复算横坡。',
    'initial': '核对超限回路、实际轴荷及额定载荷；调整车货载荷分配或选用经核定的配置，再复算各回路静载。',
    'grade': '复核控制方向的实测纵坡与制动条件；调整路线或运输方案后重新校核上、下坡。',
    'wind': '复核侧风合力、作用高度与计算工况；重新评估风况控制或路线方案后复算，不以调高限值替代整改。',
    'collapse': '核对最不利限位位置、下沉量与车货重心；复核支承方案后重算失压限位工况。',
    'stop': '提供实际限位位置和可用下沉量，核对 C 回路外端轴的计算假设后复算。',
    'wind_basis': '核实纵向偏心、迎风面积、侧风合力与作用高度；依据项目风载资料复核控制结果。',
    'strict': '补充同工况两侧位移或车板倾角实测记录，核对所用标定曲线后复算。',
    'wind_table': '补充项目侧风荷载与作用高度，采用经复核的侧向合力重新计算，不能以最高查表档代替核定。',
    'adhesion': '核对该路段实际路面及运输时的干湿条件，取得适用的附着系数后重新校核制动与抗滑。',
    'lateral': '核对低侧、控制回路及横坡实测值，复核车货重心和悬架标定；调整方案后复算横坡。',
}
WIND_HEIGHT = ACTIONS['wind_table']
SUPPORT_ACTION = '复测控制工况坡度，核对车货组合重心、编点与有效支承；调整经核定的车货或路线方案后复算。'
LOAD_ACTION = '核对超限回路、有效悬架数及额定载荷；复核载荷分配或车辆配置，调整后复算。'
BEAM_LIMIT_SOURCE = {
    'positive':'纵梁正弯矩允许值', 'negative':'纵梁负弯矩允许值',
    'shear':'纵梁允许剪力', 'deflection':'纵梁允许挠度',
}
BEAM_RECHECK = {
    'positive':'复核货物支承点、载荷分配与纵梁抗弯能力',
    'negative':'复核支承位置、悬伸段荷载与纵梁抗弯能力',
    'shear':'复核集中载荷位置、支承布置与纵梁抗剪能力',
    'deflection':'复核支承间距、纵梁刚度与所用工况',
}


def _road_actions(issues):
    return ' '.join(action for triggered, action in (
        (any(x in issues for x in ('支承范围外','支承边界','卸载')), SUPPORT_ACTION),
        ('超载' in issues or '超过额定载荷' in issues, LOAD_ACTION),
        ('附着不足' in issues, ACTIONS['adhesion']),
    ) if triggered) or SUPPORT_ACTION

def assessment_for_display(results):
    raw = results['assessment']
    h = results.get('hydraulic')
    rows = []
    for original in raw['rows']:
        row = original.copy()
        key, state = row['key'], row['state']
        label = '横向稳定性分级' if key == 'rating' else professional_text(row['label'])
        detail = professional_text(row['detail'])
        shown = professional_text(row['display'])
        rating = RATINGS[state] + shown[len(state):] if shown.startswith(state) else shown
        action = None
        if state in (FAIL, REVIEW):
            action = ACTIONS.get(key)
            if key in ('route','level') and h:
                peak = max(h['circuits'], key=lambda c: (c[key+'_per_suspension_kN']/h.get('circuit_limits_kN',{}).get(c['group'],h['limit_kN']),c['group']))
                if h['states'][key] == '支承范围外':
                    detail = '合力投影超出支承范围；无有效静载。'
                else:
                    limit = h.get('circuit_limits_kN',{}).get(peak['group'],h['limit_kN'])
                    detail += f"；{peak['group']} 回路单悬架 {peak[key+'_per_suspension_kN']:.2f} / {limit:g} kN"
                action = _road_actions(h['states'][key])
            elif key == 'road' and h:
                cases = [c for c in h['road_loads']['cases'] if c['support_state']!=SUPPORT_OK or c['adhesion_state']=='整体附着不足']
                issues = [f"{c['name']}（{c['support_state']}，{c['adhesion_state']}）" for c in cases]
                peak = road_peak(h)
                detail = ('；'.join(issues) or detail) + (f"；控制荷载：{peak['case']} · {peak['group']} 回路单悬架 {peak['load']:.2f} / {peak['limit']:g} kN" if peak else '')
                action = _road_actions('；'.join(issues))
            elif key == 'adhesion':
                action = ('补录该路段实际路面条件下经核定的附着系数，再复算制动与抗滑；未核定前不作通过判定。'
                          if state == REVIEW else
                          '复核附着系数及路面状况，重新评估路线或制动工况后复算抗滑。')
            elif key in ('routes','routes_pending','route_wind_table') and h:
                sections = h['route_sections']['sections']
                if key == 'route_wind_table':
                    affected = '、'.join(s['name'] for s in sections if (s.get('wind_estimate') or {}).get('above_table'))
                    detail, action = f'{affected}：风力作用高度超过估算上限', WIND_HEIGHT
                elif key == 'routes' and state == FAIL:
                    issues = [f"{s['name']}：{'、'.join(s['summary']['alerts'])}" for s in sections if s['summary']['alerts']]
                    detail += '；'+'；'.join(issues)
                    action = _road_actions('；'.join(issues))
                else:
                    pending = '、'.join(s['name'] for s in sections if s['adhesion'] is None)
                    detail += f'；缺少附着系数：{pending}'
                    action = '补录上述路段在对应干湿条件下经核定的附着系数，再复算制动与抗滑。'
            elif key.startswith('loss_'):
                action = ('核对该回路失压后实车的限位几何与承载资料；复核限位接触结果，不将无限位筛查作为通过依据。' if state == REVIEW else
                          '复核该回路失压后的支承与载荷重分布；调整经核定的支承配置，补做机械限位校核后复算。')
            elif key.startswith('contact_'):
                action = ('补齐该回路失压校核所需的限位位置、可用行程、额定承载力及接触刚度等缺失数据后复算。' if state == REVIEW else
                          '核查该回路首触位置、可用行程、限位承载能力及接触后反力；调整支承或限位方案后复算。')
            elif key == 'rating':
                detail += f"；允许横坡 {results['ak_deg']:.2f}°，允许横倾角 {results['psik_deg']:.2f}°"
                action = ('复核组合重心高度、支承范围及悬架数据；调整装载或车辆编点方案后重新分级，并复算坡面与失压工况。' if state == FAIL else
                          '核定拟行路段实测横坡、横坡控制方式及监测安排；以核定后的车货条件和控制工况复算。')
            elif key.startswith('beam_'):
                item = key.removeprefix('beam_')
                action = (f'补录由车辆技术资料或经确认的结构计算提供的{BEAM_LIMIT_SOURCE[item]}，再核定本项。' if state == REVIEW else
                          f'{BEAM_RECHECK[item]}，调整装载或结构方案后复算，不以调高录入限值替代整改。')
            elif key == 'wind_table':
                detail = '风力作用高度超过估算上限'
            action = action or '针对本项列明的参数或模型适用性问题补充核定依据，修正后复算。'
        rows.append({**row,'label':label,'detail':detail,'rating':rating,'action':action})
    failed = [row['label'] for row in rows if row['state']==FAIL]
    pending = [row['label'] for row in rows if row['state']==REVIEW]
    guidance = ('不合格项完成整改并复算；待核定项补齐依据后仍须核定。' if failed else
                '补齐待核定项所列依据后复算；现阶段不能认定全部已启用项目合格。' if pending else
                '保留本次输入、限值及依据；车辆、装载、道路或工况变化时重新验算。')
    scope = '评级仅适用于本次已启用的验算项目和所列工况，未启用项目不参与判定，不代替现场复核及运输审批。'
    return {**raw,'rating':RATINGS[raw['state']],'rows':rows,'failed':failed,'pending':pending,'advice':[guidance,scope]}


def calculate_with_presentation(model):
    from app.service import calculate
    return present(calculate(model))


def present(out):
    out['results']['assessment'] = assessment_for_display(out['results'])
    out['drawing_catalog'] = drawing_catalog_payload()
    if 'level_advice' in out['results']:
        out['results']['level_advice'] = []
    return out
