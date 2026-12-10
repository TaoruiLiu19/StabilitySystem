import json
import threading
import unittest
import importlib.util
import io
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from app.service import calculate
from backend.server import Handler

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = list((ROOT / 'examples').glob('*.stab_model'))

def sample():
    return json.loads(EXAMPLES[0].read_text(encoding='utf-8-sig'))

class ServiceTests(unittest.TestCase):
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
        self.assertEqual(len(EXAMPLES), 3)
        for path in EXAMPLES:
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

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True); cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.thread.join(); cls.server.server_close()
    def test_end_to_end(self):
        with urlopen(self.url + '/') as r: self.assertIn('运输稳定性校核', r.read().decode())
        with urlopen(self.url + '/api/examples') as r: self.assertEqual(len(json.load(r)), 3)
        req = Request(self.url + '/api/calculate', data=json.dumps(sample()).encode(), headers={'Content-Type':'application/json'})
        with urlopen(req) as r: self.assertIn('results', json.load(r))

    def test_bundled_manual_and_illustrations(self):
        with urlopen(self.url + '/docs.js') as response:
            payload = response.read().decode('utf-8')
        docs = json.loads(payload.removeprefix('window.STABILITY_DOCS=').strip().removesuffix(';'))
        self.assertEqual([d['id'] for d in docs], ['manual', 'intro', 'ch2', 'ch3', 'ch4', 'norms', 'drawings'])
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
        for kind in ('loading', 'beam_forces', 'moment', 'shear'):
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
        for kind in ('support', 'forces', 'report'):
            req = Request(self.url + '/api/export/' + kind, data=json.dumps(sample()).encode(), headers={'Content-Type':'application/json'})
            with urlopen(req) as response:
                body = response.read()
            if kind == 'report':
                with zipfile.ZipFile(io.BytesIO(body)) as doc:
                    xml = doc.read('word/document.xml').decode('utf-8')
                    self.assertIn('完整计算过程', xml)
                    self.assertIn('稳定性级别', xml)
                    self.assertEqual(len([n for n in doc.namelist() if n.startswith('word/media/')]), 2)
            else:
                self.assertTrue(body.startswith(b'\x89PNG\r\n\x1a\n'))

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
            expected = [(int(model['n'])-1)*float(model['a_m'])*1000, float(model['a_m'])*1000, float(model['b_m'])*1000]
            for actual, want in zip(dims, expected): self.assertAlmostEqual(actual, want)
            self.assertEqual(len(dims), 3)
            self.assertTrue(all(d.override().get('dimlfac') == 1 for d in drawing.modelspace().query('DIMENSION')))
            outlines = [e for e in drawing.modelspace().query('LWPOLYLINE') if e.dxf.layer == 'TRAILER_OUTLINE']
            self.assertEqual(len(outlines), 1)
            self.assertTrue(outlines[0].closed)

if __name__ == '__main__': unittest.main()
