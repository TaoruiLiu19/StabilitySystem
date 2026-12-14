"""在项目根目录运行 python -B -X utf8 审查记录_20261214/复现检查.py

只读取随附算例，在内存中改变参数，打印观察值。无写入，无工程裁决。
"""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.service import calculate
from app.comparison import compare_models


def load(name):
    path = ROOT / 'examples' / (name + '.stab_model')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def run(label, check):
    print('\n' + label)
    try:
        check()
    except (ValueError, TypeError, KeyError, ArithmeticError) as exc:
        print(type(exc).__name__, str(exc))


def show(model, fields):
    answer = calculate(model)
    r = answer['results']
    print({k: r.get(k) for k in fields.split()}, 'warnings', answer['warnings'])
    return answer


a = load('例3-1_平板挂车_两点在前')
b = load('例3-3初算_一点在前_储能器开启')
c = load('例3-3措施后_两点在前_关闭储能器')
d = load('练习_三纵列_坡面侧风与制动')


def explicit(m):
    grid = ['BC']*8 + ['AA']*4
    if m['mode'] == b['mode']:
        grid.reverse()
    return calculate(dict(m, explicit_layout=True, suspension_grid=grid,
                          column_gaps_m='1.78', suspension_limit_kN=180,
                          collapse_enabled=True, collapse_gap_mm=220))['results']['hydraulic']


def support():
    m = dict(a, m1_t=95, xg_mm=3500)
    h = explicit(m)
    print(h['states'], [(s['group'], s['x_m'], s['level_kN']) for s in h['circuits']])
    show(m, 'xA_mm xB_mm xg_mm level lateral_ok wind_ok collapse_ok level_advice')


def slopes():
    for base in (b, c):
        for slope in (5, -5):
            show(dict(base, tan_alpha_pct=slope), 'alpha_deg ak_deg lateral_ok Fw_allow_kN')


def strict():
    for mode in ('原书口径', '严格口径'):
        print(mode)
        answer = show(dict(c, Nmax_kN=300, beta1_mode=mode),
                      'ak_deg beta1_deg beta2_deg psik_deg level lateral_ok')
        print(next(s for s in answer['steps'] if s['sid']=='3-31'))


def failure():
    for mode in (a['mode'], b['mode']):
        m = dict(a, mode=mode, hg_m=3.2)
        show(m, 'mode H_mm theta_deg Hp_mm collapse_ok')
        case = next(s for s in explicit(m)['collapse'] if s['group']=='C')
        print('逐悬架首触', case['angle_deg'], case['contacts'][0]['axle'],
              case['height_range_m'], case['state'])


def manual():
    for mode in (a['mode'], b['mode']):
        show(dict(a, manual=True, mp_xA=6000, mp_yA=0, mp_xB=-3000, mp_xC=-3000,
                  mp_yB=-890, mp_yC=890, mode=mode), 'mode xA_mm xB_mm ak_deg level')


def wind():
    m = dict(a, m1_t=100, xg_mm=1000, tan_alpha_pct=7, wind_level='12级')
    show(m, 'level Fw_kN Fw_allow_kN lateral_ok wind_ok collapse_ok level_advice')
    if '--word' in sys.argv:
        from backend.export import render
        from io import BytesIO
        from docx import Document
        doc = Document(BytesIO(render(m, 'report')))
        for table in doc.tables:
            for row in table.rows:
                if row.cells[0].text == '侧风校核':
                    print([cell.text for cell in row.cells])
        print([p.text for p in doc.paragraphs if '按常规' in p.text])


def compare():
    m = dict(d, suspension_limit_kN=160)
    n = dict(m, route_wind_kN=65)
    for model in (m,n):
        cases = calculate(model)['results']['hydraulic']['road_loads']['cases']
        right = next(row for row in cases if row['name']=='向右侧风')
        print(right['wind_kN'], right['per_suspension_kN']['C'], right['support_state'])
    data = compare_models(dict(baseline=m, current=n))
    rows = [r for group in data['groups'] for r in group['rows']]
    print('总行数',len(rows),'变化行',[r for r in rows if r['baseline']!=r['current']],
          '提示',data['notices'])


if __name__ == '__main__':
    for label, fn in (
        ('01 支承范围', support), ('02 横坡符号', slopes), ('03 严格口径', strict),
        ('04 镜像编点的 C 回路塌点', failure), ('05 手工坐标与模式', manual),
        ('06 侧风和建议', wind), ('07 单坡面方案对比', compare),
        ('08 纵坡输出', lambda: show(a, 'gk_deg longitudinal_ok level')),
        ('09 布尔量充当质量', lambda: show(dict(a, m1_t=True), 'mg_kN level')),
    ):
        run(label, fn)
