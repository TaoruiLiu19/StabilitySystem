import csv
import importlib.util
import io
import json
import math
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from app.route_table import parse_route_table, route_table_template
from app.service import calculate
from backend.export import render
from tests.test_hydraulic_layout import EXAMPLES


def windy_model():
    path = EXAMPLES / '练习_三纵列_坡面侧风与制动.stab_model'
    return json.loads(path.read_text(encoding='utf-8'))


def route_result(model):
    return calculate(model)['results']['hydraulic']['road_loads']


def section_model():
    path = EXAMPLES / '练习_三纵列_多路段工况对比.stab_model'
    return json.loads(path.read_text(encoding='utf-8'))


class RouteLoadTests(unittest.TestCase):
    def test_survey_table_routes_equal_manual_input_and_validate_source_lines(self):
        model = section_model()
        before = calculate(model)['results']['hydraulic']['route_sections']
        rows = model['route_sections']
        header = route_table_template().decode('utf-8-sig')
        source = io.StringIO(header,newline='')
        source.seek(0,io.SEEK_END)
        writer = csv.writer(source)
        keys = ('name','longitudinal_pct','cross_pct','brake_mps2','wind_kN','wind_height_m','adhesion')
        for row in rows:
            writer.writerow([f'{row[key]}%' if key=='longitudinal_pct' else row.get(key) for key in keys])
        for encoding in ('utf-8-sig','utf-8','gb18030','utf-16'):
            with self.subTest(encoding=encoding):
                imported = parse_route_table(source.getvalue().encode(encoding))['rows']
                self.assertEqual([entry['line'] for entry in imported],list(range(2,len(rows)+2)))
                model['route_sections'] = [entry['values'] for entry in imported]
                self.assertEqual(calculate(model)['results']['hydraulic']['route_sections'],before)

        minimal = '横坡 / %,路段名称,纵坡 / %\n\n-2％,"桥头,东侧",4\n'
        first = parse_route_table(minimal.encode())['rows'][0]
        self.assertEqual(first['line'],3)
        self.assertEqual(first['values']['name'],'桥头,东侧')
        self.assertEqual(first['values']['cross_pct'],-2)
        self.assertIsNone(first['values']['adhesion'])
        for source, message in (
            (header+'东坡,4,2,,0,,-\n\n东坡,2,1,,,,\n','第 4 行.*第 2 行重复'),
            (header+'东坡,4,2,,,,0\n','第 2 行.*附着系数须大于零'),
            (header+'东坡,4,8度,,,,\n','第 2 行.*横坡'),
            (header+'东坡,4,2,0,-2,,,\n','第 2 行.*单元格数量'),
            (header+'东坡,4,2,0,-2,,\n','第 2 行.*非负数'),
            (minimal+'"未闭合,2,1\n','第 4 行.*引号'),
            (header.replace(' / kN',' / N')+'东坡,4,2,0,900,,\n','第 1 行.*侧风合力 / N'),
            ('路段名称,纵坡 / %\n桥头,3\n','第 1 行.*缺少.*横坡'),
            (header,'表内没有路段'),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError,message):
                parse_route_table(source.encode())
        with self.assertRaisesRegex(ValueError,'计算结果明细'):
            parse_route_table(render(section_model(),'route_csv'))

    def test_route_sections_identify_three_independent_controlling_conditions(self):
        out = calculate(section_model())['results']['hydraulic']
        route = out['route_sections']
        summary = route['summary']
        self.assertEqual(summary['alert_count'],3)
        self.assertEqual(summary['unchecked_count'],0)
        self.assertEqual(summary['geometry']['section'],'桥头坡段')
        self.assertEqual(summary['geometry']['case'],'制动与向右侧风')
        self.assertAlmostEqual(summary['geometry']['margin_m'],
                               (1.5-(.10+80*2.5/(980/math.hypot(1.,.04,.05)))
                                -(5/3)*(.125+45*3.4/(980/math.hypot(1.,.04,.05))))/math.hypot(1.,5/3))
        self.assertEqual(summary['load']['section'],'临河横坡')
        self.assertEqual(summary['load']['group'],'B')
        normal = 980/math.hypot(1.,.03,.085)
        a = normal*(1.5-2.5*.03)/3
        b = (normal-a+normal*2.5*.085/1.8)/2
        self.assertAlmostEqual(summary['load']['load_kN'],b/2)
        self.assertEqual(summary['adhesion']['section'],'湿滑下坡')
        normal = 980/math.hypot(1.,.08,.02)
        self.assertAlmostEqual(summary['adhesion']['ratio'],math.hypot(.08+60/normal,-.02)/.1)
        self.assertEqual(route['sections'][-1]['adhesion'],0.24)
        self.assertEqual(out['road_loads']['cases'][0]['projection_m'],[0.,0.])

    def test_unmeasured_section_does_not_inherit_default_adhesion(self):
        model = section_model()
        model['route_sections'][-1]['adhesion'] = '-'
        route = calculate(model)['results']['hydraulic']['route_sections']
        self.assertEqual(route['summary']['unchecked_count'],1)
        self.assertIsNone(route['sections'][-1]['adhesion'])

    def test_route_validation_and_csv_keeps_the_case_scope(self):
        model = section_model()
        model['route_sections'] = [{'name':'=勘测记录','longitudinal_pct':0,'cross_pct':0,'wind_kN':0,'adhesion':'-'}]
        content = render(model,'route_csv')
        self.assertTrue(content.startswith(b'\xef\xbb\xbf'))
        rows = list(csv.DictReader(io.StringIO(content.decode('utf-8-sig'))))
        self.assertEqual(len(rows),2)
        self.assertEqual(rows[0]['路段'],"'=勘测记录")
        self.assertEqual(rows[0]['给定附着系数'],'')
        self.assertEqual(rows[1]['工况'],'仅制动')
        model['route_sections'][0].update(cross_pct=150,brake_mps2=0)
        unsafe = list(csv.DictReader(io.StringIO(render(model,'route_csv').decode('utf-8-sig'))))[0]
        self.assertEqual(unsafe['支承判定'],'支承范围外')
        self.assertEqual(unsafe['B 回路单悬架 / kN'],'')
        self.assertLess(float(unsafe['最小边线余量 / mm']),0.)
        model['route_sections'].append(dict(model['route_sections'][0]))
        with self.assertRaisesRegex(ValueError,'第 2 路段.*名称重复'):
            calculate(model)

        model = section_model()
        model['route_wind_mode'] = '无侧风'
        model['route_sections'][0]['wind_kN'] = 10
        with self.assertRaisesRegex(ValueError,'第 1 路段.*作用高'):
            calculate(model)
        model['route_sections'][0]['wind_height_m'] = 2
        route = calculate(model)['results']['hydraulic']['route_sections']
        self.assertEqual(route['sections'][0]['wind_height_m'],2.)
        self.assertEqual(route['sections'][0]['wind_kN'],10.)
        model['route_loads_enabled'] = False
        self.assertIsNone(calculate(model)['results']['hydraulic']['route_sections'])

    def test_combined_wind_brake_and_grade_from_independent_moment_balance(self):
        road = route_result(windy_model())
        self.assertEqual(len(road['cases']),6)
        case = next(c for c in road['cases'] if c['name']=='制动与向右侧风')
        normal = 980/math.sqrt(1+.04**2+.05**2)
        # Moments about the rear B-C edge, then transverse moment balance.
        a = (normal*1.6 + 80*2.5)/3
        c = (normal-a + (normal*.125 + 45*3.4)/1.8)/2
        b = normal-a-c
        for group,value in zip('ABC',(a,b,c)):
            self.assertAlmostEqual(case['circuits_kN'][group],value)
        self.assertAlmostEqual(case['adhesion_required'],math.hypot(.04*normal+80,.05*normal+45)/normal)
        self.assertEqual(case['support_state'],'超过额定载荷')
        self.assertEqual(case['adhesion_state'],'整体附着满足')
        # C carries two suspensions each rated 130 kN.
        edge = next(c for c in road['wind_thresholds'] if c['direction']=='向右')
        threshold = (1.8*(2*260-normal+a)-normal*.125)/3.4
        self.assertAlmostEqual(edge['wind_kN'],threshold)
        self.assertEqual(edge['reason'],'C 回路达额定载荷')

    def test_zero_wind_arm_keeps_reactions_but_can_fail_adhesion(self):
        model = windy_model()
        model.update(route_wind_height_m=0,route_brake_mps2=0,route_adhesion=.03,tan_gamma_pct=0,tan_alpha_pct=0)
        road = route_result(model)
        base,right = road['cases'][0],road['cases'][-1]
        self.assertEqual(base['circuits_kN'],right['circuits_kN'])
        self.assertEqual(right['adhesion_state'],'整体附着不足')
        for edge in road['wind_thresholds']:
            self.assertAlmostEqual(edge['wind_kN'],.03*980)
            self.assertEqual(edge['reason'],'达到整体附着极限')
        model['route_adhesion'] = ''
        road = route_result(model)
        self.assertEqual(road['cases'][-1]['adhesion_state'],'未填写附着系数')
        self.assertIsNone(road['wind_thresholds'][0]['wind_kN'])

    def test_negative_braking_direction_and_no_wind(self):
        model = windy_model()
        model.update(route_wind_mode='无侧风',route_brake_mps2=-.6)
        road = route_result(model)
        self.assertEqual(len(road['cases']),2)
        self.assertEqual(road['brake_kN'],-60.)
        self.assertLess(road['cases'][1]['circuits_kN']['A'],road['cases'][0]['circuits_kN']['A'])
        self.assertEqual(road['wind_thresholds'],[])

    def test_book_wind_and_input_errors(self):
        model = windy_model()
        model.update(route_wind_mode='按教材风级估算',route_wind_area_m2=60,route_wind_level='6级',
                     route_wind_terrain='A',route_wind_shape='圆形截面（化工反应器、油罐等）')
        road = route_result(model)
        self.assertAlmostEqual(road['wind_kN'],1.17*13.8**2/1600*60)
        model['route_wind_height_m'] = -1
        with self.assertRaisesRegex(ValueError,'风力作用点'):
            route_result(model)
        model = windy_model()
        model['route_brake_mps2'] = ''
        with self.assertRaisesRegex(ValueError,'制动减速度'):
            route_result(model)

    @unittest.skipUnless(all(importlib.util.find_spec(n) for n in ('ezdxf','docx','matplotlib')), 'export dependencies not installed')
    def test_report_and_standalone_use_the_same_load_case_plot(self):
        model = windy_model()
        model['beam_enabled'] = False
        png = render(model,'forces')
        self.assertTrue(png.startswith(b'\x89PNG\r\n\x1a\n'))
        with ZipFile(io.BytesIO(render(model,'report'))) as report:
            body = report.read('word/document.xml').decode()
            self.assertIn('制动与向右侧风',body)
            self.assertIn('指定制动下侧风首次边界',body)
            self.assertTrue(any(report.read(name)==png for name in report.namelist() if name.startswith('word/media/')))

    @unittest.skipUnless(all(importlib.util.find_spec(n) for n in ('ezdxf','docx','matplotlib')), 'export dependencies not installed')
    def test_route_section_control_points_are_exported_to_the_report(self):
        model = section_model()
        model['route_sections'][-1]['adhesion'] = '-'
        names = ('桥头坡段', '湿滑下坡', '临河横坡')
        with ZipFile(io.BytesIO(render(model,'review_zip'))) as archive:
            images = [archive.read(f'图纸/路段{number:02d}-力学工况图.png') for number in range(2,5)]
            payload = archive.read('计算报告.docx')
        with ZipFile(io.BytesIO(payload)) as report:
            media = [report.read(path) for path in report.namelist() if path.startswith('word/media/')]
            body = report.read('word/document.xml').decode()
            for text in ('多路段工况对比','桥头坡段','临河横坡','156.91','湿滑下坡','142.8%','附着待核'):
                self.assertIn(text,body)
            for index, png in enumerate(images, 2):
                self.assertIn(f'第 {index} 路段 · {names[index-2]} · 力学工况图', body)
                self.assertIn(png, media)
                self.assertEqual(png, render(model,'forces',section=index))

    @unittest.skipUnless(importlib.util.find_spec('matplotlib'), 'matplotlib not installed')
    def test_nonphysical_reactions_are_omitted_from_route_bars(self):
        from matplotlib.axes import Axes

        model = section_model()
        model['route_sections'][0]['cross_pct'] = 150.
        section = calculate(model)['results']['hydraulic']['route_sections']['sections'][0]
        self.assertEqual(section['cases'][0]['support_state'], '支承范围外')
        with patch.object(Axes, 'bar', autospec=True, side_effect=Axes.bar) as plot:
            render(model, 'forces', section=1)
        self.assertEqual(plot.call_count, 3)
        self.assertTrue(all(call.args[2] == [] for call in plot.call_args_list))
