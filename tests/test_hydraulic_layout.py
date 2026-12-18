import csv
import io
import importlib.util
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from app.service import calculate
from backend.export import render

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def example(columns):
    suffix = {'三':'三回路','四':'停用第二轴线'}[columns]
    path = EXAMPLES / f'练习_{columns}纵列_{suffix}.stab_model'
    return json.loads(path.read_text(encoding='utf-8'))


class HydraulicLayoutTests(unittest.TestCase):
    def test_book_example_2_1_cargo_only_reactions(self):
        model = example('三')
        model.update(column_count='2纵列', explicit_layout=True, column_gaps_m='1.78',
                     n=10, a_m=1.5, suspension_grid=['AA']*3+['BC']*7, m1_t=200,
                     xg_mm=-1000, beam_cargo_xg_mm=-1000, beam_front_m=5, beam_rear_m=11)
        axle = calculate(model)['results']['structural']['axle_loads_kN']
        self.assertAlmostEqual(sum(axle[:3]),326.6666666667)
        self.assertAlmostEqual(sum(axle[3:])/2,816.6666666667)

    def test_three_columns_closed_middle_suspensions(self):
        result = calculate(example('三'))['results']
        h = result['hydraulic']
        a, b, c = h['circuits']
        self.assertEqual([entry['count'] for entry in (a, b, c)], [6, 2, 2])
        self.assertEqual([(entry['x_m'],entry['y_m']) for entry in (a,b,c)], [(1.5,0),(-1.5,-1.8),(-1.5,1.8)])
        for got,expected in zip((a,b,c), (490,245,245)):
            self.assertAlmostEqual(got['level_kN'],expected)
        angle = {item['direction']: item['angle_deg'] for item in h['geometry']}
        self.assertAlmostEqual(angle['向右'], math.degrees(math.atan(.9/2.5)))
        self.assertAlmostEqual(angle['向前'], math.degrees(math.atan(1.5/2.5)))
        self.assertEqual(h['states']['level'], '静载满足')
        self.assertAlmostEqual(h['loss_distance_m']['A'], 1.5)

    def test_four_columns_closed_axis_and_combined_gradient(self):
        result = calculate(example('四'))['results']
        h = result['hydraulic']
        a, b, c = h['circuits']
        self.assertEqual([entry['count'] for entry in (a,b,c)], [4,4,4])
        self.assertEqual([a['x_m'],b['x_m'],c['x_m']], [2.25,-1.5,-1.5])
        self.assertAlmostEqual(c['y_m'],1.8)
        normal = 980 / math.sqrt(1 + .04**2 + .05**2)
        ra = normal * 1.6/3.75  # Moment about the rear edge, with forward projection +0.10 m.
        diff = normal * .125/1.8  # Transverse moments give R_C - R_B.
        for got,expected in zip((a,b,c), (ra, (normal-ra-diff)/2, (normal-ra+diff)/2)):
            self.assertAlmostEqual(got['route_kN'],expected)
        self.assertAlmostEqual(h['loss_distance_m']['A'],1.6)
        collapse = h['collapse'][0]
        self.assertAlmostEqual(collapse['angle_deg'],math.degrees(math.asin(.12/3.75)))
        self.assertEqual([(p['axle'],p['column']) for p in collapse['contacts']],[(1,3)])
        axle = result['structural']['axle_loads_kN']
        for got,expected in zip(axle,(313.6,0,235.2,235.2)):
            self.assertAlmostEqual(got,expected)

    def test_axle_trace_uses_gross_load_and_preserves_known_zero_when_unsupported(self):
        model = example('四')
        h = calculate(model)['results']['hydraulic']
        data = h['axle_loads']
        normal = 980 / math.sqrt(1+.04**2+.05**2)
        front = normal*(1.5+.1)/3.75
        self.assertEqual([row['enabled'] for row in data['rows']], [4,0,4,4])
        for row,expected in zip(data['rows'], (front,0.,(normal-front)/2,(normal-front)/2)):
            self.assertAlmostEqual(row['route']['force_kN'],expected)
        self.assertAlmostEqual(data['total_kN']['level'],980.)
        self.assertAlmostEqual(data['total_kN']['route'],normal)
        self.assertAlmostEqual(sum(row['route']['force_kN']*row['x_m'] for row in data['rows']),normal*.1)
        self.assertAlmostEqual(sum(cell['route']['force_kN']*y for row in data['rows']
                                   for cell,y in zip(row['cells'],data['columns_m'])),normal*.125)
        records = list(csv.DictReader(io.StringIO(render(model,'axle_csv').decode('utf-8-sig'))))
        self.assertAlmostEqual(float(records[-1]['给定坡面法向力 / kN']),normal)
        self.assertEqual({record['给定坡面状态'] for record in records if record['轴线']=='2' and record['纵列'].isdigit()},
                         {'停用'})

        model.update(beam_enabled=False,yg_mm=3000)
        h = calculate(model)['results']['hydraulic']
        data = h['axle_loads']
        self.assertIsNone(data['total_kN']['route'])
        self.assertIsNone(data['rows'][0]['cells'][0]['route']['force_kN'])
        self.assertEqual(data['rows'][1]['route']['force_kN'],0.)
        records = list(csv.DictReader(io.StringIO(render(model,'axle_csv').decode('utf-8-sig'))))
        self.assertEqual(records[0]['给定坡面法向力 / kN'],'')
        self.assertEqual(records[0]['给定坡面状态'],'支承范围外')
        self.assertEqual(records[5]['给定坡面法向力 / kN'],'0.0')

    def test_support_boundary_and_invalid_circuits(self):
        model = example('四')
        model.update(beam_enabled=False, suspension_limit_kN=10)
        self.assertEqual(calculate(model)['results']['hydraulic']['states']['route'], '超过额定载荷')
        model['yg_mm'] = 3000
        result = calculate(model)['results']['hydraulic']
        self.assertEqual(result['states']['route'], '支承范围外')
        self.assertTrue(all(s['angle_deg'] is None for s in result['geometry']))
        model['suspension_grid'] = ['ABCA'] * 4
        with self.assertRaisesRegex(ValueError,'共线'):
            calculate(model)
        model['suspension_grid'] = ['AAAA'] * 4
        with self.assertRaisesRegex(ValueError,'至少启用'):
            calculate(model)

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib not installed')
    def test_static_chart_omits_load_bars_outside_the_support_polygon(self):
        from matplotlib.axes import Axes

        model = example('四')
        model.update(beam_enabled=False,yg_mm=3000)
        with patch.object(Axes,'bar',autospec=True,side_effect=Axes.bar) as bars:
            chart = render(model,'forces')
        self.assertTrue(chart.startswith(b'\x89PNG\r\n\x1a\n'))
        bars.assert_not_called()

    @unittest.skipUnless(all(importlib.util.find_spec(name) for name in ('ezdxf','docx','matplotlib')), 'export dependencies not installed')
    def test_cad_and_report_use_actual_suspensions(self):
        import ezdxf
        model = example('四')
        model['beam_enabled'] = False
        dxf = ezdxf.read(io.TextIOWrapper(io.BytesIO(render(model,'support_dxf')), encoding='utf-8'))
        self.assertFalse(dxf.audit().has_errors)
        self.assertEqual(len(dxf.modelspace().query('LWPOLYLINE[layer=="GROUP_OFF"]')),4)
        with ZipFile(io.BytesIO(render(model,'report'))) as report:
            xml = report.read('word/document.xml').decode('utf-8')
            self.assertIn('单回路失压静态筛查',xml)
            self.assertIn('给定坡面：静载满足',xml)
            self.assertIn('1600.0 mm',xml)
            self.assertIn('塌点后首次机械接触',xml)
            self.assertIn('车货合计逐轴静载',xml)
            media = [report.read(name) for name in report.namelist() if name.startswith('word/media/')]
            self.assertEqual(len(media),4)
            self.assertIn(render(model,'geometry'),media)
            self.assertTrue(render(model,'collapse') in media, '独立 PNG 应与报告内的塌点图一致')
