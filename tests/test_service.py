import csv
import json
import threading
import unittest
import importlib.util
import io
import zipfile
from hashlib import sha256
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app.service import calculate
from backend.server import Handler

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = list((ROOT / 'examples').glob('*.stab_model'))

def sample():
    return json.loads(EXAMPLES[0].read_text(encoding='utf-8-sig'))

class ServiceTests(unittest.TestCase):
    @unittest.skipUnless(all(importlib.util.find_spec(m) for m in ('docx', 'ezdxf', 'matplotlib')),
                         'Word export dependencies not installed')
    def test_strict_word_matches_allowable_steps_and_curve_source(self):
        from docx import Document
        from backend.export import render
        path = next((ROOT/'examples').glob('例3-1*.stab_model'))
        model = json.loads(path.read_text(encoding='utf-8-sig'))
        model.update(beta1_mode='严格口径', tyre_curve='0:0,50:62.5')
        del model['Kp_mm_per_kN']
        doc = Document(io.BytesIO(render(model, 'report')))
        cells = {row.cells[i].text: row.cells[i+1].text for table in doc.tables
                 for row in table.rows for i in range(0,len(row.cells)-1,2)}
        self.assertEqual(cells['轮胎斜率 Kp'], '采用实测曲线')
        self.assertEqual(cells['允许状态轮胎角 β1'], '0.73°')
        self.assertEqual(cells['允许状态储能器角 β2'], '0.00°')
        self.assertEqual(cells['倾覆允许横坡 αk1'], '3.29°')
        self.assertEqual(cells['允许横坡 αk'], '3.29°')
        text = [p.text for p in doc.paragraphs]
        self.assertIn('代入\tmin(3.29, 10.34)', text)
        self.assertGreaterEqual(text.count('结果\t3.29 °'), 2)

    @unittest.skipUnless(importlib.util.find_spec('docx') and importlib.util.find_spec('ezdxf')
                         and importlib.util.find_spec('matplotlib'),
                         'Word export dependencies not installed')
    def test_word_report_exposes_given_slope_verdict_and_retains_source_records(self):
        from docx import Document
        from app.service import calculate_raw
        from backend.export import render

        initial = ROOT/'examples'/'例3-3措施后_两点在前_关闭储能器.stab_model'
        model = json.loads(initial.read_text(encoding='utf-8-sig'))
        evidence = {'case_revision':'QA-03 Rev.2','case_cargo_source':'教材练习货物清单 A-07',
                    'case_vehicle_source':'练习挂车载荷表 01','case_road_source':'教材例 3-3 给定道路条件'}
        changed = {**model,**evidence}
        self.assertEqual(calculate(changed),calculate(model))
        params, _ = calculate_raw(changed)
        self.assertTrue(evidence.items()<=params['case'].items())
        doc = Document(io.BytesIO(render(changed,'report')))
        from config import SOLVER_VERSION
        self.assertTrue(any(SOLVER_VERSION in p.text for p in doc.paragraphs))
        summary = [[cell.text for cell in row.cells] for row in doc.tables[0].rows]
        self.assertEqual(summary[1],['给定横坡','给定 +5.00%（+2.86°），允许 1.04°','不合格'])
        self.assertIn('方案 QA-03 Rev.2',[paragraph.text for paragraph in doc.paragraphs])
        sources = {row.cells[0].text:row.cells[1].text for row in doc.tables[1].rows}
        self.assertEqual(sources['车辆与限值资料'],evidence['case_vehicle_source'])
        self.assertEqual(sources['道路勘测资料'],evidence['case_road_source'])
        with self.assertRaisesRegex(ValueError,'货物资料最多 160 个字'):
            calculate({**model,'case_cargo_source':'样'*161})

    @unittest.skipUnless(importlib.util.find_spec('docx') and importlib.util.find_spec('ezdxf')
                         and importlib.util.find_spec('matplotlib'),
                         'Word export dependencies not installed')
    def test_word_report_lists_controlling_route_and_actual_structural_limits(self):
        from docx import Document
        from backend.export import render

        example = ROOT/'examples'/'练习_三纵列_多路段工况对比.stab_model'
        model = json.loads(example.read_text(encoding='utf-8-sig'))
        model.update(beam_enabled=True,beam_front_m=2,beam_rear_m=4,beam_cargo_xg_mm=0,
                     beam_e_mpa=205000,beam_i_mm4=1500000000,beam_positive_limit=280,
                     beam_negative_limit=150,beam_shear_limit=210)
        model.pop('beam_deflection_limit',None)
        hydraulic = calculate(model)['results']['hydraulic']
        doc = Document(io.BytesIO(render(model,'report')))
        summary = {row.cells[0].text:[cell.text for cell in row.cells[1:]] for row in doc.tables[0].rows}
        route = hydraulic['route_sections']['summary']
        self.assertIn(route['geometry']['section'],summary['多路段力学筛查'][0])
        self.assertIn(f"{route['alert_count']} 段需复核",summary['多路段力学筛查'][1])
        limits = next(table for table in doc.tables if '采用限值' in [cell.text for cell in table.rows[0].cells])
        rows = {row.cells[0].text:[cell.text for cell in row.cells] for row in limits.rows}
        self.assertEqual(rows['最大正弯矩'][1],'294.00 kN·m')
        self.assertEqual(rows['最大正弯矩'][-2:],['≤ 280 kN·m','不满足'])
        self.assertEqual(rows['最小负弯矩'][-2:],['≥ −150 kN·m','满足'])
        self.assertEqual(rows['控制点变形'][-2:],['未填写','未校核'])

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'Pillow not installed')
    def test_delivery_gate_rejects_incomplete_or_blank_pngs(self):
        from PIL import Image
        from tools.verify_delivery import check_png

        image = Image.new('RGB',(8,8),'white')

        def encoded():
            output = io.BytesIO()
            image.save(output,format='PNG')
            return output.getvalue()

        with self.assertRaisesRegex(ValueError,'无法完整解码'):
            check_png(encoded()[:8],'不完整.png')
        with self.assertRaisesRegex(ValueError,'图纸为空白'):
            check_png(encoded(),'空白.png')
        image.putpixel((2,3),(31,88,146))
        check_png(encoded(),'可读取.png')

    def test_bundled_lessons_and_their_reference_values(self):
        from app.training import read_lessons, verify_lesson

        lessons = read_lessons(ROOT/'examples')
        paths = {path.stem:path for path in EXAMPLES}
        self.assertEqual(set(lessons), set(paths))
        for name, lesson in lessons.items():
            with self.subTest(name=name):
                model = json.loads(paths[name].read_text(encoding='utf-8-sig'))
                self.assertEqual(model['training_case'],name)
                self.assertTrue(lesson['steps'] and lesson['checks'] and lesson['basis'])
                self.assertTrue(lesson['preview']['topic'].strip() and lesson['preview']['reason'].strip())
                self.assertIn(lesson['preview']['state'], ('满足', '不满足', '待核'))
                verify_lesson(lesson,calculate(model)['results'])

    def test_structural_calculation_is_part_of_shared_service(self):
        model = sample()
        length = float(model['a_m']) * int(model['n'])
        model.update(beam_enabled=True, beam_front_m=length/4,
                     beam_rear_m=length*3/4, beam_cargo_xg_mm=0,
                     beam_e_mpa=200000, beam_i_mm4=1e10)
        result = calculate(model)
        self.assertIn('structural', result['results'])
        self.assertTrue(any(step['block'] == '挂车受力与变形' for step in result['steps']))
        json.dumps(result, allow_nan=False)

    def test_all_original_examples_run(self):
        original_examples = [path for path in EXAMPLES if path.stem.startswith('例')]
        self.assertEqual(len(original_examples), 4)
        for path in original_examples:
            result = calculate(json.loads(path.read_text(encoding='utf-8-sig')))
            self.assertTrue(result['results']['level'])
            self.assertGreater(len(result['steps']), 10)
            json.dumps(result, allow_nan=False)

    def test_invalid_inputs_rejected(self):
        for changes in ({'m1_t': 'nan'}, {'n1': '2.5'}, {'n1': '1'}, {'wind_level': '200级'}, {'mode': '四点支承'}, {'mode': '长货车组', 'manual': True}, {'column_count': '3纵列'}, {'column_count': '4纵列'}, {'yg_mm': '1'}, {'q_tyre': '1.5'}, {'acc_on': 'false'}, {'H0_m': '100'}, {'dmin_m': '100'}):
            model = sample(); model.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError): calculate(model)

    def test_collapse_results_and_unphysical_lowering(self):
        model = sample()
        for height, expected in ((2, True), (20, False)):
            model['hg_m'] = height
            result = calculate(model)
            self.assertIs(result['results']['collapse_ok'], expected)
            self.assertEqual(result['results']['H_mm'] < result['results']['Hp_mm'], expected)
            step = next(x for x in result['steps'] if x['title'] == '塌点稳定性校核')
            self.assertIn('<' if expected else '≥', step['substituted'])
        for minimum_height in (100, 0.001):
            candidate = sample()
            candidate['dmin_m'] = minimum_height
            if minimum_height == 0.001:
                candidate['s_tyre_m'] = 100
            with self.assertRaisesRegex(ValueError, '塌点'):
                calculate(candidate)

    def test_calculation_steps_show_actual_substitution_and_comparison(self):
        def steps(prefix):
            file = next(path for path in EXAMPLES if path.stem.startswith(prefix))
            return calculate(json.loads(file.read_text(encoding='utf-8-sig')))['steps']

        beam_example = steps('例4-1')
        braking = next(step for step in beam_example if step['sid'] == '3-16')
        mass_text, acceleration_text = braking['substituted'].split(' × ')
        mass, acceleration = float(mass_text.split()[0]), float(acceleration_text.split()[0])
        self.assertAlmostEqual(mass * acceleration, braking['value'], places=2)
        height = next(step for step in beam_example if step['sid'] == '3-1')
        height_m = float(height['substituted'].split('≈')[-1].split()[0])
        self.assertAlmostEqual(height_m * 1000, height['value'], places=1)
        failed = next(step for step in steps('例3-3初算') if step['title'] == '道路横坡校核')
        self.assertIn(' > ', failed['substituted'])
        self.assertIn('不合格', failed['note'])

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.thread.join(); cls.server.server_close()

    def test_beam_section_csv_has_exact_stations_and_both_shear_limits(self):
        from app.rendering.beam_csv import SECTION_COLUMNS

        example = ROOT/'examples'/'例4-1_四托架与纵梁加强.stab_model'
        request = Request(self.url+'/api/export/beam_csv',data=example.read_bytes(),
                          headers={'Content-Type':'application/json'})
        with urlopen(request) as response:
            self.assertEqual(response.headers.get_content_type(),'text/csv')
            payload = response.read()
        self.assertTrue(payload.startswith(b'\xef\xbb\xbf'))
        reader = csv.reader(io.StringIO(payload.decode('utf-8-sig'),newline=''))
        self.assertEqual(tuple(next(reader)),SECTION_COLUMNS)
        rows = {float(row[0]):list(map(float,row[1:])) for row in reader}
        self.assertAlmostEqual(rows[6][0],3000.)
        self.assertAlmostEqual(rows[7][0],4125.)
        self.assertAlmostEqual(rows[10][0],8375.)
        self.assertAlmostEqual(rows[10][1],1625.)
        self.assertAlmostEqual(rows[10][2],-875.)
        self.assertAlmostEqual(rows[15][3],-278.604389,places=6)
        self.assertEqual(rows[15][3],rows[15][4])
    def test_end_to_end(self):
        with urlopen(self.url + '/') as r: self.assertIn('运输稳定性校核', r.read().decode())
        with urlopen(self.url + '/api/examples') as r:
            from app.training import read_lessons
            examples = json.load(r)
            self.assertEqual([item['name'] for item in examples], sorted(p.stem for p in EXAMPLES))
            lessons = read_lessons(ROOT/'examples')
            self.assertEqual({item['name']:item['lesson'] for item in examples if item['lesson']},lessons)
        req = Request(self.url + '/api/calculate', data=json.dumps(sample()).encode(), headers={'Content-Type':'application/json'})
        with urlopen(req) as r: self.assertIn('results', json.load(r))

    def test_route_survey_template_and_preview(self):
        with urlopen(self.url+'/api/route-table-template') as response:
            self.assertEqual(response.headers.get_content_type(),'text/csv')
            template = response.read()
            self.assertTrue(template.startswith(b'\xef\xbb\xbf'))
        url = self.url+'/api/route-table'
        row = '临时坡段,4%,-2,,0,,-\r\n'.encode()
        with urlopen(Request(url,data=template+row,headers={'Content-Type':'text/csv'})) as response:
            record = json.load(response)['rows'][0]
        self.assertEqual(record['line'],2)
        self.assertEqual(record['values']['longitudinal_pct'],4)
        self.assertEqual(record['values']['cross_pct'],-2)
        self.assertEqual(record['values']['wind_kN'],0)
        self.assertEqual(record['values']['adhesion'],'-')
        self.assertIsNone(record['values']['brake_mps2'])
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(url,data=template+row,headers={'Origin':'http://evil.example'}))
        self.assertEqual(error.exception.code,403)

    def test_bundled_manual_and_illustrations(self):
        with urlopen(self.url + '/docs.js') as response:
            payload = response.read().decode('utf-8')
        docs = json.loads(payload.removeprefix('window.STABILITY_DOCS=').strip().removesuffix(';'))
        self.assertEqual([d['id'] for d in docs], ['manual', 'intro', 'ch2', 'ch3', 'ch4', 'norms', 'drawings', 'verification'])
        self.assertIn('3562.5',docs[-1]['html'])
        self.assertIn('<mfrac>', docs[-1]['html'])
        self.assertIn('顶部搜索框', docs[0]['html'])
        self.assertEqual(docs[2]['html'].count('class="math-equation"'), 3)
        self.assertEqual(docs[3]['html'].count('class="math-equation"'), 4)
        self.assertEqual(docs[4]['html'].count('class="math-equation"'), 4)
        self.assertIn('<mfrac>', docs[3]['html'])
        self.assertIn('<mfrac>', docs[4]['html'])
        self.assertIn('<msub>', docs[2]['html'])
        self.assertIn('<pre><code>', docs[3]['html'])  # 未转换的公式仍保留原文
        import re
        images = re.findall(r'src="(/docs-images/[^"]+)"', docs[1]['html'])
        self.assertEqual(len(images), 9)
        for image in images:
            with urlopen(self.url + image) as response:
                self.assertTrue(response.read().startswith(b'\x89PNG\r\n\x1a\n'))
        with self.assertRaises(HTTPError) as error:
            urlopen(self.url + '/docs-images/not-allowed.png')
        self.assertEqual(error.exception.code, 404)
    def test_invalid_request_and_cross_origin(self):
        for origin, payload, code in [(None, b'{}', 400), ('http://evil.example', b'{}', 403)]:
            headers={'Content-Type':'application/json'}
            if origin: headers['Origin']=origin
            with self.assertRaises(HTTPError) as e: urlopen(Request(self.url+'/api/calculate', data=payload, headers=headers))
            self.assertEqual(e.exception.code, code)

    def test_layout_preview_reuses_calculation_geometry_without_requiring_road_data(self):
        paths = ('练习_三纵列_三回路.stab_model', '练习_四纵列_四回路与支承高差.stab_model')
        keys = ('column_count','circuit_count','n','a_m','column_gaps_m','suspension_grid','circuit_springs')
        for name in paths:
            complete = json.loads((ROOT/'examples'/name).read_text(encoding='utf-8-sig'))
            partial = {key: complete[key] for key in keys if key in complete}
            with self.subTest(example=name):
                request = Request(self.url+'/api/layout-preview', data=json.dumps(partial).encode())
                with urlopen(request) as response:
                    output = json.load(response)
                hydraulic = calculate(complete)['results']['hydraulic']
                for actual, expected in zip(output['circuits'],hydraulic['circuits']):
                    self.assertEqual(actual,{key:expected[key] for key in ('group','count','x_m','y_m')})
                self.assertEqual(output['footprint_m'],[list(point) for point in hydraulic['footprint_m']])
                self.assertEqual(len(output['station_x_m']),int(complete['n']))
                row = 'ABC' if partial['column_count']=='3纵列' else 'ABCD'
                partial['suspension_grid'] = [row] * int(partial['n'])
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(self.url+'/api/layout-preview', data=json.dumps(partial).encode()))
                self.assertEqual(error.exception.code,400)
                self.assertIn('共线',json.load(error.exception)['error'])

    @unittest.skipUnless(importlib.util.find_spec('ezdxf'), 'ezdxf not installed')
    def test_fault_drawing_query_filters_the_export(self):
        model = (ROOT/'examples'/'练习_四纵列_四回路失压接触.stab_model').read_text(encoding='utf-8-sig').encode()
        url = self.url+'/api/export/settled_dxf'
        with urlopen(Request(url+'?circuit=C',data=model)) as response:
            self.assertEqual(response.headers.get_content_type(),'application/dxf')
            content = response.read().decode()
        self.assertIn('C 回路失压',content)
        self.assertNotIn('A 回路失压',content)
        for query in ('?circuit=A&circuit=C','?circuit=E','?circuit='):
            with self.subTest(query=query), self.assertRaises(HTTPError) as error:
                urlopen(Request(url+query,data=model))
            self.assertEqual(error.exception.code,400)

    def test_beam_support_conversion_from_geometry_without_load_data(self):
        model = {'n':8,'a_m':1.5,'beam_cargo_xg_mm':1000,'reference':'cargo',
                 'positions':'1000,-2000','position_unit':'mm','height_unit':'mm'}
        request = Request(self.url+'/api/beam-support-conversion',data=json.dumps(model).encode())
        with urlopen(request) as response:
            data = json.load(response)
        self.assertEqual(data['cargo_x_m'],5.)
        self.assertEqual(data['fields'],{'beam_front_m':4.,'beam_rear_m':7.,'beam_extra_supports':''})

    def test_step_checks_use_only_entered_groups_and_share_calculation_constraints(self):
        def post(path, model):
            return urlopen(Request(self.url+'/api/'+path,data=json.dumps(model).encode()))

        manual = {'manual':True,'b_m':2,'mp_xA':1000,'mp_yA':0,
                  'mp_xB':-1000,'mp_yB':-1000,'mp_xC':-1000,'mp_yC':1000}
        with post('manual-layout-check',manual) as response:
            self.assertTrue(json.load(response)['valid'])
        for changes, expected in (
            ({'mp_xC':-900},'须对称'), ({'b_m':2.5},'与挂车纵列距一致'),
            ({'mp_xA':-1000},'不能共线'),
        ):
            with self.subTest(manual=changes):
                with self.assertRaises(HTTPError) as error:
                    post('manual-layout-check',{**manual,**changes})
                with error.exception as response:
                    self.assertEqual(response.code,400)
                    self.assertIn(expected,json.load(response)['error'])

        file = ROOT/'examples'/'练习_三纵列_三回路.stab_model'
        complete = json.loads(file.read_text(encoding='utf-8-sig'))
        beam = {key:value for key,value in complete.items() if not key.startswith('tan_')}
        with post('beam-input-check',beam) as response:
            self.assertTrue(json.load(response)['valid'])
        beam['suspension_grid'] = ['AAA','AAA','BB-','B-C']
        with self.assertRaises(HTTPError) as error:
            post('beam-input-check',beam)
        with error.exception as response:
            self.assertEqual(response.code,400)
            message = json.load(response)['error']
        self.assertIn('第 3 条轴线',message)
        self.assertIn('净扭矩',message)
        with self.assertRaises(ValueError) as full:
            calculate({**complete,**beam})
        self.assertEqual(str(full.exception),message)
        self.assertIn('hydraulic',calculate({**complete,**beam,'beam_enabled':False})['results'])

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib not installed')
    def test_section_drawing_query_uses_the_selected_route(self):
        from PIL import Image

        model = (ROOT/'examples'/'练习_三纵列_多路段工况对比.stab_model').read_text(encoding='utf-8-sig').encode()
        url = self.url+'/api/export/'
        for suffix, title in (('forces', '受力与载荷图 · 水平回路静载'),
                              ('route_forces', '给定坡面 · 力学工况'),
                              ('route_forces?section=4', '第 4 路段 · 临河横坡'),
                              ('forces?section=4', '第 4 路段 · 临河横坡')):
            with self.subTest(path=suffix), urlopen(Request(url+suffix, data=model)) as response:
                self.assertEqual(response.headers.get_content_type(), 'image/png')
                with Image.open(io.BytesIO(response.read())) as image:
                    self.assertEqual(image.info['Title'], title)
                    image.verify()
        for suffix in ('forces?section=0', 'forces?section=5', 'forces?section=A',
                       'forces?section=2&section=3', 'support?section=2'):
            with self.subTest(path=suffix):
                with self.assertRaises(HTTPError) as error:
                    urlopen(Request(url+suffix, data=model))
                self.assertEqual(error.exception.code, 400)
                error.exception.close()

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib not installed')
    def test_geometry_diagram_exports_as_png(self):
        """稳定性几何校核图（对应老系统「几何学校核」）须可单独导出。"""
        model = sample()
        req = Request(self.url + '/api/export/geometry', data=json.dumps(model).encode(),
                      headers={'Content-Type': 'application/json'})
        with urlopen(req) as response:
            self.assertEqual(response.headers.get_content_type(), 'image/png')
            body = response.read()
        self.assertTrue(body.startswith(b'\x89PNG\r\n\x1a\n'))

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib not installed')
    def test_cargo_beam_diagrams_export_as_png(self):
        model = json.loads((ROOT / 'docs' / '受力与变形演示.stab_model').read_text(encoding='utf-8-sig'))
        for kind in ('loading', 'beam_forces', 'moment', 'shear', 'deflection'):
            request = Request(self.url + '/api/export/' + kind, data=json.dumps(model).encode(), headers={'Content-Type':'application/json'})
            with urlopen(request) as response:
                self.assertEqual(response.headers.get_content_type(), 'image/png')
                self.assertTrue(response.read().startswith(b'\x89PNG\r\n\x1a\n'))
        model['beam_enabled'] = False
        with self.assertRaises(HTTPError) as error:
            urlopen(Request(self.url + '/api/export/shear', data=json.dumps(model).encode(), headers={'Content-Type':'application/json'}))
        self.assertEqual(error.exception.code, 400)

    @unittest.skipUnless(importlib.util.find_spec('docx') and importlib.util.find_spec('matplotlib') and importlib.util.find_spec('ezdxf'), 'export dependencies not installed')
    def test_export_report_and_diagram(self):
        for kind in ('support', 'geometry', 'forces', 'report'):
            req = Request(self.url + '/api/export/' + kind, data=json.dumps(sample()).encode(), headers={'Content-Type':'application/json'})
            with urlopen(req) as response:
                body = response.read()
            if kind == 'report':
                with zipfile.ZipFile(io.BytesIO(body)) as doc:
                    xml = doc.read('word/document.xml').decode('utf-8')
                    self.assertIn('完整计算过程', xml)
                    self.assertIn('稳定性级别', xml)
                    self.assertIn('校核摘要', xml)
                    self.assertIn('w:tblHeader', xml)
                    self.assertIn('w:cantSplit', xml)
                    self.assertIn('w:val="subscript"', xml)
                    self.assertIn('w:instr="PAGE"', doc.read('word/footer1.xml').decode())
                    self.assertEqual(len([n for n in doc.namelist() if n.startswith('word/media/')]), 3)
                    for caption in ('编点图', '几何校核图', '受力与载荷图'):
                        self.assertIn(caption, xml)
            else:
                self.assertTrue(body.startswith(b'\x89PNG\r\n\x1a\n'))

    @unittest.skipUnless(importlib.util.find_spec('docx') and importlib.util.find_spec('matplotlib') and importlib.util.find_spec('ezdxf'), 'export dependencies not installed')
    def test_review_archive_can_be_recalculated_and_includes_matching_drawings(self):
        import ezdxf
        from app.project_file import MODEL_FORMAT
        from backend.review_archive import verify_review_archive
        path = ROOT / 'examples' / '练习_三纵列_多路段工况对比.stab_model'
        model = json.loads(path.read_text(encoding='utf-8-sig'))
        length = float(model['a_m']) * int(model['n'])
        model.update(beam_enabled=True, beam_front_m=length/4, beam_rear_m=length*3/4,
                     beam_cargo_xg_mm=0, beam_e_mpa=200000, beam_i_mm4=1e10)
        request = Request(self.url+'/api/export/review_zip', data=json.dumps(model).encode(),
                          headers={'Content-Type':'application/json'})
        with urlopen(request) as response:
            self.assertEqual(response.headers.get_content_type(), 'application/zip')
            contents = response.read()
        with TemporaryDirectory() as directory:
            archive = Path(directory)/'原包.zip'
            archive.write_bytes(contents)
            checked = verify_review_archive(archive)
            self.assertTrue(checked['same_engine'])
            self.assertEqual(checked['replay'],'match')
            self.assertEqual(checked['model']['route_sections'],model['route_sections'])
            with zipfile.ZipFile(archive) as source:
                files = {name:source.read(name) for name in source.namelist()}
            rebuilt = Path(directory)/'重新归档.zip'

            def write_archive(members):
                with zipfile.ZipFile(rebuilt,'w',compression=zipfile.ZIP_DEFLATED) as target:
                    for name, data in members.items():
                        target.writestr(name,data)

            report_name = '计算报告.docx'
            first_byte = bytes([files[report_name][0]^1])
            write_archive({**files,report_name:first_byte+files[report_name][1:]})
            with self.assertRaisesRegex(ValueError,'内容与清单不符.*计算报告'):
                verify_review_archive(rebuilt)
            write_archive({name:data for name,data in files.items() if name!=report_name})
            with self.assertRaisesRegex(ValueError,'缺少文件.*计算报告'):
                verify_review_archive(rebuilt)
            manifest = json.loads(files['文件清单.json'])
            self.assertEqual(manifest['calculation_basis'],
                             json.loads(files['计算结果.json'])['results']['calculation_basis'])
            changed = {**manifest, 'calculation_basis': {}}
            write_archive({**files,'文件清单.json':json.dumps(changed).encode()})
            self.assertIn('计算版本与参数来源', verify_review_archive(rebuilt)['differences'])
            manifest['engine_sha256'] = '0'*64
            write_archive({**files,'文件清单.json':json.dumps(manifest).encode()})
            checked = verify_review_archive(rebuilt)
            self.assertFalse(checked['same_engine'])
            self.assertEqual(checked['replay'],'match')
            archived_result = json.loads(files['计算结果.json'])
            archived_result['warnings'].append('其他版本的计算提示')
            updated_result = json.dumps(archived_result).encode()
            manifest['files']['计算结果.json'] = {'bytes':len(updated_result),'sha256':sha256(updated_result).hexdigest()}
            write_archive({**files,'计算结果.json':updated_result,'文件清单.json':json.dumps(manifest).encode()})
            checked = verify_review_archive(rebuilt)
            self.assertEqual(checked['replay'],'different')
            self.assertEqual(checked['differences'],['计算提示'])
        with zipfile.ZipFile(io.BytesIO(contents)) as package:
            from tools.verify_delivery import check_artifacts
            check_artifacts(package,json.loads(package.read('计算结果.json'))['results'])
            self.assertIsNone(package.testzip())
            manifest = json.loads(package.read('文件清单.json'))
            self.assertEqual(set(package.namelist()), set(manifest['files']) | {'文件清单.json'})
            self.assertEqual(len(manifest['engine_sha256']), 64)
            for name, info in manifest['files'].items():
                data = package.read(name)
                self.assertEqual(info, {'bytes':len(data), 'sha256':sha256(data).hexdigest()})
            saved = json.loads(package.read('输入模型.stab_model'))
            self.assertEqual(saved['format'], MODEL_FORMAT)
            self.assertEqual(saved['route_sections'], model['route_sections'])
            self.assertEqual(saved['beam_front_m'], model['beam_front_m'])
            replay = Request(self.url+'/api/calculate', data=json.dumps(saved).encode(),
                             headers={'Content-Type':'application/json'})
            with urlopen(replay) as response:
                self.assertEqual(json.loads(package.read('计算结果.json')), json.load(response))
            self.assertIn('桥头坡段', package.read('路段工况明细.csv').decode('utf-8-sig'))
            with zipfile.ZipFile(io.BytesIO(package.read('计算报告.docx'))) as report:
                xml = report.read('word/document.xml').decode()
                self.assertIn('桥头坡段', xml)
                self.assertIn('最大正弯矩', xml)
                self.assertIn('练习资料 · 用于熟悉计算与出图流程',xml)
            for title in ('编点图','装载布置图','纵梁受力简图','弯矩图','切向力图','变形图'):
                self.assertTrue(package.read(f'图纸/{title}.png').startswith(b'\x89PNG\r\n\x1a\n'))
                drawing = ezdxf.read(io.TextIOWrapper(
                    io.BytesIO(package.read(f'图纸/{title}.dxf')), encoding='utf-8'))
                self.assertTrue(len(drawing.modelspace()))
                self.assertFalse(drawing.audit().errors)
            self.assertNotIn('图纸/失压后静载图.dxf',package.namelist())

    @unittest.skipUnless(importlib.util.find_spec('ezdxf'), 'ezdxf not installed')
    def test_cad_dimensions_are_actual_input_dimensions(self):
        import ezdxf
        for path in EXAMPLES:
            model = json.loads(path.read_text(encoding='utf-8-sig'))
            req = Request(self.url + '/api/export/support_dxf', data=json.dumps(model).encode(), headers={'Content-Type':'application/json'})
            with urlopen(req) as response:
                drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(response.read()), encoding='utf-8', newline=None))
            self.assertEqual(drawing.header['$INSUNITS'], 4)
            self.assertFalse(drawing.audit().errors)
            dims = [d.get_measurement() for d in drawing.modelspace().query('DIMENSION')]
            gaps = [float(value) * 1000 for value in model.get('column_gaps_m','').split('，')] if 'column_gaps_m' in model else []
            width = sum(gaps) if gaps else float(model['b_m'])*1000
            axles, pitch = int(model['n']), float(model['a_m'])*1000
            expected = [(axles-1)*pitch]
            # Two axle lines share one span and pitch annotation.
            if axles > 2:
                expected.append(pitch)
            expected.append(width)
            if len(gaps)>1:
                expected.extend(gaps)
            if model.get('trailer_outline_enabled') is True:
                span_mm = (int(model['n']) - 1) * float(model['a_m']) * 1000
                expected.append(span_mm + float(model['trailer_front_overhang_m']) * 1000
                                + float(model['trailer_rear_overhang_m']) * 1000)
                expected.append(float(model['trailer_outline_width_m']) * 1000)
            for actual, want in zip(dims, expected): self.assertAlmostEqual(actual, want)
            self.assertEqual(len(dims), len(expected))
            self.assertTrue(all(d.override().get('dimlfac') == 1 for d in drawing.modelspace().query('DIMENSION')))
            outlines = [e for e in drawing.modelspace().query('LWPOLYLINE') if e.dxf.layer == 'TRAILER_OUTLINE']
            self.assertEqual(len(outlines), 1)
            self.assertTrue(outlines[0].closed)

if __name__ == '__main__': unittest.main()
