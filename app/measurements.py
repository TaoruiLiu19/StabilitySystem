"""Pair observed values with quantities from exactly one model snapshot."""
import csv
from hashlib import sha256
from io import StringIO
import json
import math

from app.service import calculate_raw

HEAD = ['模型摘要','测点','单位','实测值','记录来源']


def quantities(model):
    params,out = calculate_raw(model)
    r = out['results']
    points = {('车货总质量','t'):params['m1_t']+params['m2_t']}
    if 'hydraulic' in r:
        h = r['hydraulic']
        for phase,label in [('level','水平'),('route','给定坡面')]:
            if h['states'][phase]=='支承范围外':
                continue
            for row in h['axle_loads']['rows']:
                points[(f"{label}车货合计第{row['axle']}轴线",'kN')] = row[phase]['force_kN']
            for c in h['circuits']:
                points[(f"{label}车货合计{c['group']}回路",'kN')] = c[phase+'_kN']
        g = h.get('stability')
        if g:
            for label,value,unit in (
                ('实际车体横倾角ψ实际', (g.get('actual') or {}).get('psi_deg'), '°'),
                ('实际车板倾角（不含β0）', (g.get('actual') or {}).get('deck_tilt_deg'), '°'),
                ('等效左右受力点间距b', g.get('side',{}).get('b_eff_mm'), 'mm'),
            ):
                if isinstance(value,(int,float)) and math.isfinite(value):
                    points[(label,unit)] = value
        for case in h.get('failure_cases',[]):
            for key,load in case.get('per_suspension_kN',{}).items():
                points[(f"失压序列 {case['group']}回路失压后 {key}回路单悬架",'kN')] = load
    else:
        for key,v in r['initial_reactions_kN'].items():
            points[('水平车货合计'+key+'回路','kN')] = v
        actual = r.get('actual_lateral') or {}
        for label,value,unit in (
            ('实际车体横倾角ψ实际', actual.get('psi_deg'), '°'),
            ('实际车板倾角（不含β0）', actual.get('deck_tilt_deg'), '°'),
        ):
            if isinstance(value,(int,float)) and math.isfinite(value):
                points[(label,unit)] = value
    if (beam:=r.get('structural')):
        for i,v in enumerate(beam['axle_loads_kN'],1):
            points[(f'仅货物第{i}轴线','kN')] = v
        for i,bracket in enumerate(beam['supports'],1):
            points[(f'托架{i}反力','kN')] = bracket['force_kN']
        points[(f"弹性变形距前端{beam['deflection_position_m']:.6f}m向上为正",'mm')] = beam['deflection_mm']
    snapshot = {k:v for k,v in model.items() if k not in ('saved_at','format','schema_version')}
    digest = sha256(json.dumps(snapshot,ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
    return digest,points


def measure(request):
    model = request['model']
    digest,points = quantities(model)
    if 'table' not in request:
        data = StringIO()
        writer = csv.writer(data)
        writer.writerow(HEAD)
        for name,unit in points:
            writer.writerow([digest,name,unit,'',''])
        return {'template':data.getvalue()}
    table = request['table']
    if not isinstance(table,str):
        raise ValueError('请选择实测 CSV')
    rows = csv.reader(StringIO(table.lstrip('\ufeff')))
    if next(rows,None)!=HEAD:
        raise ValueError('实测表头不符，请下载本次模型的模板')
    checks = []
    seen = set()
    for index,row in enumerate(rows,2):
        if not any(row):
            continue
        if len(row)!=5 or row[0]!=digest:
            raise ValueError(f'第 {index} 行与当前工程不符，请核对版本及工况')
        _,name,unit,value,source = row
        key = (name,unit)
        if key not in points or key in seen:
            raise ValueError(f'第 {index} 行测点重复或单位不一致')
        seen.add(key)
        if not value.strip():
            continue
        try:
            observed = float(value)
            if not math.isfinite(observed) or not source.strip():
                raise ValueError
        except ValueError:
            raise ValueError(f'第 {index} 行请填写有限实测值和记录来源') from None
        predicted = points[key]
        delta = predicted-observed
        ratio = 100*delta/abs(observed) if observed else None
        if not math.isfinite(delta) or (ratio is not None and not math.isfinite(ratio)):
            raise ValueError(f'第 {index} 行差值超出可计算范围')
        checks.append(dict(point=name,unit=unit,observed=observed,predicted=predicted,
                           delta=delta,relative_pct=ratio,source=source.strip()))
    if not checks:
        raise ValueError('请至少填写一个实测值及记录来源')
    return {'model_sha256':digest,'project':str(model.get('case_name') or '未命名工程'),'checks':checks}
