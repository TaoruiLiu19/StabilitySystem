"""Cross-surface guarantees for the drawing catalog."""
import io
import json
from pathlib import Path
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from zipfile import ZipFile

from PIL import Image
from docx import Document
from backend.server import Handler

ROOT = Path(__file__).resolve().parents[1]
BASE = [
    ('support', '编点图', '编点图'),
    ('geometry', '几何校核图', '几何校核图'),
    ('forces', '受力与载荷图', '稳定性受力图'),
]


class DrawingCatalogChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/api/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, path, payload):
        req = Request(self.url+path, data=payload, headers={'Content-Type':'application/json'})
        with urlopen(req, timeout=60) as response:
            return response.read()

    def test_same_base_order_across_vehicles_with_distinct_route_instance_policy(self):
        for suffix in ('*平板挂车_两点在前', '*三纵列_多路段工况对比'):
            p = next((ROOT/'examples').glob(suffix+'.stab_model'))
            payload = json.dumps(json.loads(p.read_text(encoding='utf-8-sig')), ensure_ascii=False).encode()
            with self.subTest(project=p.stem):
                shown = json.loads(self.request('calculate-presentation', payload))
                raw = json.loads(self.request('calculate', payload))
                self.assertNotIn('drawing_catalog', raw)
                catalog = shown['drawing_catalog']
                self.assertEqual([(entry['kind'],entry['label']) for entry in catalog if entry['scope']=='base'],
                                 [(kind,label) for kind,label,_ in BASE])
                self.assertEqual(shown['results']['assessment']['state'], raw['results']['assessment']['state'])
                with ZipFile(io.BytesIO(self.request('export/review_zip', payload))) as package:
                    self.assertEqual(json.loads(package.read('计算结果.json')), raw)
                    doc = package.read('计算报告.docx')
                    document = Document(io.BytesIO(doc))
                    captions = [shape._inline.docPr.get('descr') or '' for shape in document.inline_shapes]
                    self.assertEqual(captions[:3], ['编点图','几何校核图','受力与载荷图 · 水平回路静载'])
                    word_images = [document.part.related_parts[shape._inline.xpath('.//a:blip/@r:embed')[0]].blob
                                   for shape in document.inline_shapes]
                    embedded = set(word_images)
                    for index, (kind, _, stem) in enumerate(BASE):
                        png = self.request('export/'+kind, payload)
                        self.assertEqual(png, package.read(f'图纸/{stem}.png'))
                        self.assertEqual(png, word_images[index])
                        if kind == 'forces':
                            with Image.open(io.BytesIO(png)) as image:
                                self.assertIn('水平回路静载', image.info['Title'])
                    route = raw['results'].get('hydraulic', {}).get('route_sections')
                    if not route:
                        continue
                    controlling_names = {entry['section'] for key in ('geometry','load','adhesion')
                                         if (entry := route['summary'].get(key)) is not None}
                    controlling = {i for i,s in enumerate(route['sections'],1) if s['name'] in controlling_names}
                    other = [i for i,s in enumerate(route['sections'],1) if s['name'] not in controlling_names]
                    self.assertTrue(other, '路段回归算例需要至少一个非控制路段')
                    routes = {f'图纸/路段{i:02d}-力学工况图.png' for i in controlling}
                    self.assertEqual({name for name in package.namelist() if name.startswith('图纸/路段')}, routes)
                    for name in routes:
                        self.assertIn(package.read(name), embedded)
                    for i in other:
                        png = self.request(f'export/route_forces?section={i}', payload)
                        with Image.open(io.BytesIO(png)) as image:
                            self.assertEqual(image.info['Title'], f"第 {i} 路段 · {route['sections'][i-1]['name']}")
                        self.assertNotIn(png, embedded)
