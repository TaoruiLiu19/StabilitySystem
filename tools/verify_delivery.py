"""Run the included models through the CLI, review export and model reload."""
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*args):
    process = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'cli.py'), *map(str, args)],
                             cwd=ROOT, capture_output=True, encoding='utf-8', errors='replace')
    if process.returncode:
        raise ValueError(process.stderr.strip() or '命令行未能完成操作')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_png(data, name):
    from PIL import Image

    try:
        with Image.open(io.BytesIO(data),formats=['PNG']) as image:
            image.verify()
        with Image.open(io.BytesIO(data),formats=['PNG']) as image:
            colors = image.convert('RGB').getextrema()
    except (OSError, SyntaxError, ValueError) as error:
        raise ValueError(f'PNG 图纸无法完整解码：{name}') from error
    require(any(lo!=hi for lo,hi in colors), f'PNG 图纸为空白：{name}')


def check_beam_table(package, beam):
    from app.rendering.beam_csv import SECTION_COLUMNS, SECTION_FILENAME

    require(SECTION_FILENAME in package.namelist(),'缺少纵梁截面明细 CSV')
    with io.StringIO(package.read(SECTION_FILENAME).decode('utf-8-sig'),newline='') as stream:
        reader = csv.reader(stream)
        require(tuple(next(reader,[]))==SECTION_COLUMNS,'纵梁截面明细的表头或单位有误')
        rows = list(reader)
    steps = {step['x']:step for step in beam['shear_steps']}
    controls = {x for name in ('deflection','loaded_profile') for entry in beam['extremes'].get(name, ())
                for region in entry['regions_m'] for x in region}
    positions = sorted(steps.keys() | controls)
    require(len(rows)==len(positions),'纵梁截面明细的截面数量不一致')
    points = {point['x']:point for point in beam['curve']}
    for row, x in zip(rows,positions):
        point = points[x]
        if x in steps:
            left,right = steps[x]['left_kN'],steps[x]['right_kN']
        else:
            left = right = steps[max(position for position in steps if position<x)]['right_kN']
        expected = [x,point['moment'],left,right,point['deflection'],point['loaded_profile_mm']]
        require(list(map(float,row))==expected, f"纵梁截面明细在 {point['x']:g} m 处与复算值不一致")


def check_settled_table(package, hydraulic):
    from app.rendering.settled_trace import SETTLED_COLUMNS, SETTLED_FILENAME, settled_cases
    from math import fsum, hypot

    cases = dict(settled_cases(hydraulic))
    ratings = hydraulic.get('circuit_limits_kN')
    individual = hydraulic.get('stop_property_overrides')
    columns = (*SETTLED_COLUMNS,*(['采用单悬架额定载荷 / kN'] if ratings else []),
               *(['采用限位刚度 / kN/mm','采用限位允许载荷 / kN'] if individual else []))
    require((SETTLED_FILENAME in package.namelist())==bool(cases), '失压静载明细与工况不一致')
    if not cases:
        return
    with io.StringIO(package.read(SETTLED_FILENAME).decode('utf-8-sig'),newline='') as stream:
        reader = csv.reader(stream)
        require(tuple(next(reader,[]))==columns, '失压静载明细单位或表头有误')
        rows = list(reader)
    require(all(len(row)==len(columns) for row in rows), '失压静载明细列数有误')
    require({row[0] for row in rows}==cases.keys(), '失压静载明细缺失回路')
    for group, static in cases.items():
        group_rows = [row for row in rows if row[0]==group]
        if 'per_suspension_kN' not in static:
            require(len(group_rows)==1 and not group_rows[0][7], f'{group} 回路未解静载却显示了法向力')
            continue
        total, *supports = group_rows
        target = hydraulic['normal_kN']
        require(total[3]=='合计' and float(total[15])==target, f'{group} 回路目标法向力有误')
        px, py = static['projection_m']
        fx, mx, my = [], [], []
        stops = {f"限位 {p['axle']} 轴 / {p['column']} 列":p for p in static['contacts']}
        for row in supports:
            force, x, y = float(row[7]), float(row[9]), float(row[10])
            if ratings:
                rating = ratings.get(row[3].removesuffix(' 回路')) if row[3].endswith(' 回路') else None
                value = row[len(SETTLED_COLUMNS)]
                require((float(value) if value else None)==rating, '失压静载明细的回路额定值有误')
            if individual:
                point = stops.get(row[3],{})
                require((float(row[-2]) if row[-2] else None)==point.get('stiffness_kN_mm')
                        and (float(row[-1]) if row[-1] else None)==point.get('limit_kN'), '失压静载明细的限位参数有误')
            fx.append(force)
            mx.append(force*(x-px))
            my.append(force*(y-py))
            require((float(row[13]),float(row[14]))==(mx[-1],my[-1]), f'{group} 回路的力矩明细不一致')
        require(abs(fsum(fx)-target)<1e-6 and hypot(fsum(mx),fsum(my))<1e-6,
                f'{group} 回路的法向力或力矩未闭合')


def check_axle_table(package, hydraulic):
    from app.rendering.axle_csv import AXLE_COLUMNS, AXLE_FILENAME
    from math import fsum, isclose

    require(AXLE_FILENAME in package.namelist(), '缺少逐轴与逐悬架静载 CSV')
    ratings = hydraulic.get('circuit_limits_kN')
    columns = (*AXLE_COLUMNS,'采用单悬架额定载荷 / kN') if ratings else AXLE_COLUMNS
    with io.StringIO(package.read(AXLE_FILENAME).decode('utf-8-sig'),newline='') as stream:
        reader = csv.reader(stream)
        require(tuple(next(reader,[]))==columns, '逐轴静载的表头或单位有误')
        rows = list(reader)
    require(all(len(row)==len(columns) for row in rows), '逐轴静载的列数有误')
    data = hydraulic['axle_loads']
    count = len(data['columns_m'])
    require(len(rows)==(count+1)*len(data['rows'])+1, '逐轴静载的行数不符')

    def number(value):
        return float(value) if value else None

    for index, axle in enumerate(data['rows']):
        first = index*(count+1)
        cells = rows[first:first+count]
        total = rows[first+count]
        require(total[:2]==[str(axle['axle']),'轴线合计'], '逐轴静载的轴线合计排序有误')
        for column,(record,cell) in enumerate(zip(cells,axle['cells']),1):
            require(record[:3]==[str(axle['axle']),str(column),cell['group'] or ''], '逐轴静载的编点与模型不一致')
            require(number(record[4])==axle['x_m'] and number(record[5])==data['columns_m'][column-1],
                    '悬架坐标与模型不一致')
            if ratings:
                require(number(record[-1])==ratings.get(cell['group']), '逐悬架明细的回路额定值有误')
            for phase,offset in (('level',6),('route',8)):
                expected = cell[phase]
                require((number(record[offset]),record[offset+1])==(expected['force_kN'],expected['state']),
                        '逐悬架载荷与计算结果不一致')
        for phase,offset in (('level',6),('route',8)):
            loads = [number(cell[offset]) for cell in cells]
            subtotal = None if None in loads else fsum(loads)
            require(number(total[offset])==subtotal, '轴线合计与分项载荷不一致')
    for phase,offset in (('level',6),('route',8)):
        total = number(rows[-1][offset])
        require(total==data['total_kN'][phase], '全车合计与逐轴载荷结果不一致')
        if total is not None:
            require(isclose(total,data['target_kN'][phase],rel_tol=1e-8), '逐轴合力与目标法向荷载不平衡')


def check_artifacts(package, result):
    from docx import Document
    from ezdxf import read
    from PIL import Image

    names = set(package.namelist())
    expected_cad = {'编点图'}
    if 'structural' in result:
        expected_cad.update(('装载布置图', '纵梁受力简图', '弯矩图', '切向力图', '变形图'))
        check_beam_table(package,result['structural'])
    hydraulic = result.get('hydraulic')
    if hydraulic:
        check_axle_table(package,hydraulic)
        check_settled_table(package,hydraulic)
        if hydraulic.get('failure_cases'):
            expected_cad.add('失压筛查图')
        if hydraulic.get('collapse'):
            expected_cad.add('塌点接触图')
        if any('support_m' in case.get('settled', {}) for case in hydraulic.get('collapse', [])):
            expected_cad.add('失压后静载图')
        if hydraulic.get('route_sections'):
            require('路段工况明细.csv' in names, '缺少路段工况明细 CSV')
            route = hydraulic['route_sections']
            if ratings := hydraulic.get('circuit_limits_kN'):
                with io.StringIO(package.read('路段工况明细.csv').decode('utf-8-sig'),newline='') as stream:
                    rows = list(csv.DictReader(stream))
                require(len(rows)==sum(len(section['cases']) for section in route['sections']), '路段明细工况数有误')
                require(all(float(row.get(f'{group} 回路额定单悬架 / kN') or 'nan')==rating
                            for row in rows for group,rating in ratings.items()), '路段明细的回路额定值有误')
            controllers = {item['section'] for field in ('geometry', 'load', 'adhesion')
                           if (item := route['summary'][field]) is not None}
            expected = {f'图纸/路段{number:02d}-力学工况图.png': f"第 {number} 路段 · {section['name']}"
                        for number, section in enumerate(route['sections'], 1) if section['name'] in controllers}
            actual = {name for name in names if name.startswith('图纸/路段') and name.endswith('-力学工况图.png')}
            require(actual == expected.keys(), '控制路段图纸与计算结果不一致')
            for name, title in expected.items():
                with Image.open(io.BytesIO(package.read(name))) as image:
                    require(image.info.get('Title') == title, f'路段图纸标题不一致：{name}')
    road_path = '图纸/给定坡面-力学工况图.png'
    require((road_path in names) == bool(hydraulic and hydraulic.get('road_loads')),
            '给定坡面专项图启用状态不一致')
    core_drawings = ['图纸/编点图.png', '图纸/几何校核图.png', '图纸/稳定性受力图.png']
    with Image.open(io.BytesIO(package.read(core_drawings[2]))) as image:
        require(image.info.get('Title') == '受力与载荷图 · 水平回路静载', '第三张基础图不是水平静载')
    require([name for name in package.namelist() if name in core_drawings] == core_drawings,
            '基础图 PNG 缺失或顺序错误')
    require(len({sha256(package.read(name)).digest() for name in core_drawings}) == 3,
            '基础图须为独立图纸')
    for name in expected_cad:
        require(all(f'图纸/{name}.{ext}' in names for ext in ('png', 'dxf')), f'缺少图纸：{name}')
    report_images = set()
    for name in names:
        if name.endswith('.png'):
            image = package.read(name)
            check_png(image,name)
            report_images.add(sha256(image).digest())
        elif name.endswith('.dxf'):
            with io.TextIOWrapper(io.BytesIO(package.read(name)), encoding='utf-8') as stream:
                dwg = read(stream)
            space = dwg.modelspace()
            require(dwg.header['$INSUNITS'] == 4 and len(space) and not dwg.audit().errors,
                    f'DXF 内容或毫米单位检查失败：{name}')
            if name in ('图纸/编点图.dxf','图纸/装载布置图.dxf'):
                outline = space.query('LWPOLYLINE[layer=="TRAILER_OUTLINE"]')
                require(any(entity.closed for entity in outline) and space.query('DIMENSION'),
                        f'DXF 缺少车体外框或可编辑尺寸：{name}')
    report_data = package.read('计算报告.docx')
    document = Document(io.BytesIO(report_data))
    require(document.tables and any('计算过程' in p.text for p in document.paragraphs),
            'Word 计算报告缺少参数表或计算过程')
    descriptions = [shape._inline.docPr.get('descr') for shape in document.inline_shapes]
    require(descriptions[:2] == ['编点图', '几何校核图'] and len(descriptions) >= 3
            and descriptions[2] == '受力与载荷图 · 水平回路静载', 'Word 基础图名称或顺序错误')
    require(('道路工况图 · 给定坡面' in descriptions) == (road_path in names),
            'Word 给定坡面专项图启用状态不一致')
    if result.get('structural', {}).get('extremes', {}).get('loaded_profile'):
        labels = {row.cells[0].text for table in document.tables for row in table.rows}
        require({'线形最高点','线形最低点'}<=labels, 'Word 计算报告缺少加载后线形极值')
    with ZipFile(io.BytesIO(report_data)) as report:
        require(report.testzip() is None, 'Word 计算报告有损坏的内容')
        embedded = {sha256(report.read(name)).digest() for name in report.namelist()
                    if name.startswith('word/media/')}
    # Word stores identical images only once. Compare the distinct content.
    require(embedded==report_images, 'Word 内嵌图纸与归档 PNG 不一致')


def verify_example(path, workspace, lesson=None):
    from app.project_file import ProjectFile
    from app.training import verify_lesson
    from backend.review_archive import verify_review_archive

    archive = workspace / 'review.zip'
    model_path = workspace / '输入模型.stab_model'
    replay = workspace / 'replay.json'
    run_cli('export', path, '--type', 'review_zip', '-o', archive)
    verified = verify_review_archive(archive)
    require(verified['same_engine'] and verified['replay']=='match', '接收端核验或复算失败')
    with ZipFile(archive) as package:
        require(package.testzip() is None, '复核资料包文件损坏')
        manifest = json.loads(package.read('文件清单.json'))
        require(set(package.namelist()) == set(manifest['files']) | {'文件清单.json'}, '资料与文件清单不一致')
        for name, entry in manifest['files'].items():
            data = package.read(name)
            require(len(data) == entry['bytes'] and sha256(data).hexdigest() == entry['sha256'],
                    f'文件长度或摘要与清单不一致：{name}')
        model_path.write_bytes(package.read(model_path.name))
        stored = ProjectFile().open(model_path)
        example = json.loads(path.read_text(encoding='utf-8-sig'))
        require(all(stored.get(key) == val for key, val in example.items()
                    if key not in ('format', 'schema_version')), '资料包中的输入与算例不一致')
        run_cli('calculate', model_path, '-o', replay)
        calculated = json.loads(package.read('计算结果.json'))
        require(calculated == json.loads(replay.read_bytes()), '重新打开模型后复算结果不一致')
        if lesson:
            verify_lesson(lesson, calculated['results'])
        check_artifacts(package, calculated['results'])
        return len(package.namelist())


def main():
    sys.path.insert(0, str(ROOT))
    from app.training import read_lessons

    example_dir = ROOT / 'examples'
    examples = sorted(example_dir.glob('*.stab_model'))
    if not examples:
        print('未找到内置算例。请检查 examples 文件夹。')
        return 1
    try:
        lessons = read_lessons(example_dir)
        require(lessons and set(lessons) <= {path.stem for path in examples}, '练习目录中的模型文件不齐全')
    except (OSError, ValueError) as error:
        print(error)
        return 1
    failures = 0
    with TemporaryDirectory(prefix='wenxing-verification-') as folder:
        workspace = Path(folder)
        for index, path in enumerate(examples, 1):
            try:
                count = verify_example(path, workspace, lessons.get(path.stem))
            except Exception as error:
                failures += 1
                print(f'[{index}/{len(examples)}] {path.stem} · 验证失败：{error}', flush=True)
            else:
                print(f'[{index}/{len(examples)}] {path.stem} · 复算一致，已验证 {count} 项归档文件', flush=True)
    print(f'交付验证完成。通过 {len(examples)-failures} 项，失败 {failures} 项。')
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
