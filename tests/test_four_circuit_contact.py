import csv
import importlib.util
import io
import json
import math
import unittest
from zipfile import ZipFile

from app.core.four_circuit import CircuitSpring, FourCircuitEquilibrium, failure_static_checks
from app.core.four_circuit_contact import analyse_four_circuit_contact
from app.core.contact_equilibrium import solve_contact_equilibrium
from app.service import calculate, preview_hydraulic_layout
from backend.export import render
from tests.test_hydraulic_layout import EXAMPLES


class FourCircuitContactTests(unittest.TestCase):
    def setUp(self):
        self.points = {'A':(1.,-1.),'B':(1.,1.),'C':(-1.,-1.),'D':(-1.,1.)}
        self.eq = FourCircuitEquilibrium.from_supports(self.points,dict.fromkeys(self.points,1),
                                                       dict.fromkeys(self.points,CircuitSpring(1.,0.)))
        self.cg = (.2,-.2)
        self.scenarios = failure_static_checks(self.eq,self.cg,100.,100.)

    def solve(self,gaps,unknown=(),stiffness=None,limit=100.):
        def stop(key, gap):
            x,y = self.points[key]
            return {'group':key,'axle':1,'column':1,'x_m':x,'y_m':y,'gap_mm':gap}
        config = {'stops':[stop(k,v) for k,v in gaps.items()],
                  'limit_kN':limit,'unknown':[stop(k,None) for k in unknown],
                  'stiffness_kN_mm':stiffness}
        checks = analyse_four_circuit_contact(config,self.eq,self.scenarios,self.cg,.8,(0.,0.),100.,100.)
        return {case['group']:case for case in checks}

    def test_first_contact_during_elastic_redistribution(self):
        case = self.solve({'A':20.,'D':200.})
        a = case['A']
        # Initial reactions 35, 25, 25, 15 kN. At full A loss the signed
        # changes at B,C,D are +35,+35,-35 kN, hence +105 mm at A.
        self.assertEqual(a['state'],'载荷转移阶段首触')
        self.assertAlmostEqual(a['release_fraction'],20./105.)
        self.assertAlmostEqual(a['failed_remaining_kN'],35*(1-20/105))
        self.assertAlmostEqual(a['transfer_per_suspension_kN']['B'],25+35*20/105)
        self.assertEqual(case['D']['state'],'载荷转移完成，未触限位')
        self.assertNotIn('stop_kN',a)

    def test_rotating_about_tilt_corrected_edge(self):
        a = self.solve({'A':220.})['A']
        self.assertEqual(a['pivot'],['B','C'])
        self.assertAlmostEqual(a['release_fraction'],15/35)
        # B and C descend 15 mm before D unloads, while A descends 45 mm.
        # Across the edge, the vertical throw to the 220 mm stop gives
        # sqrt(2)*sin(theta) + 0.030*cos(theta) = 0.205.
        arm = math.sqrt(2)
        angle = math.asin(.205/math.hypot(arm,.03))-math.atan2(.03,arm)
        self.assertAlmostEqual(a['angle_deg'],math.degrees(angle))
        self.assertEqual(a['state'],'静力条件满足')
        shifted_stop = arm*math.cos(angle)-.030*math.sin(angle)
        shifted_weight = arm*(.2+.8*.015)*math.cos(angle)+.794*math.sin(angle)
        self.assertAlmostEqual(a['stop_kN'],100*shifted_weight/shifted_stop)
        self.assertAlmostEqual(2*a['per_suspension_kN']['B']+a['stop_kN'],100.)

    def test_rotated_equilibrium_can_restore_an_unloaded_circuit(self):
        # An outboard stop approaches twice as fast as A. A gap of 76 mm
        # closes just beyond the 75 mm descent at the start of rotation.
        stop = {'group':'A','axle':1,'column':1,'x_m':2.,'y_m':-2.,'gap_mm':76.}
        config = {'stops':[stop],'limit_kN':100.,'stiffness_kN_mm':1.}
        a = analyse_four_circuit_contact(config,self.eq,self.scenarios,self.cg,.8,(0.,0.),100.,100.)[0]
        arm = math.sqrt(2)
        angle = math.asin(.061/math.hypot(2*arm,.06))-math.atan2(.06,2*arm)
        c,s = math.cos(angle),math.sin(angle)
        w_d,w_stop = -arm*c+.03*s,2*arm*c-.06*s
        w_cg = arm*(.2+.8*.015)*c+.794*s
        d_gap = 1000*(arm*s+.030*c-.030)

        def compatibility(d_load):
            stop_load = (100*w_cg-d_load*w_d)/w_stop
            pivot_travel = (100-d_load-stop_load)/2-40
            stop_travel = pivot_travel+(d_load+d_gap-pivot_travel)*w_stop/w_d
            return stop_travel-stop_load

        d_load = -compatibility(0)/(compatibility(1)-compatibility(0))
        result = a['settled']
        self.assertAlmostEqual(a['angle_deg'],math.degrees(angle))
        self.assertEqual(result['reference'],'first_contact')
        self.assertGreater(d_load,0.)
        self.assertAlmostEqual(result['per_suspension_kN']['D'],d_load)
        self.assertEqual(result['reengaged_circuits'],['D'])
        self.assertAlmostEqual(result['contacts'][0]['force_kN'],(100*w_cg-d_load*w_d)/w_stop)
        self.assertAlmostEqual(result['contacts'][0]['compression_mm'],result['contacts'][0]['force_kN'])

    def test_other_circuit_stop_can_make_first_contact(self):
        stop = {'group':'B','axle':1,'column':1,'x_m':1.,'y_m':-1.,'gap_mm':20.}
        config = {'stops':[stop],'limit_kN':100.}
        first = analyse_four_circuit_contact(config,self.eq,self.scenarios,self.cg,.8,(0.,0.),100.,100.)[0]
        self.assertEqual(first['group'],'A')
        self.assertEqual(first['contacts'],[stop])
        self.assertAlmostEqual(first['release_fraction'],20./105.)

    def test_complete_loss_after_transfer_contact(self):
        final = self.solve({'A':20.},stiffness=2.)['A']['settled']
        # Let L be the stop force at A. Moment balance gives B=C=60-L
        # and D=L-20. The planar motion at A is 105-3L mm, hence
        # L=2*(105-3L-20)=170/7 kN.
        expected = 170/7
        self.assertEqual(final['state'],'完全失压后静载满足')
        self.assertAlmostEqual(final['contacts'][0]['force_kN'],expected)
        self.assertAlmostEqual(final['contacts'][0]['compression_mm'],expected/2)
        self.assertAlmostEqual(final['per_suspension_kN']['B'],60-expected)
        self.assertAlmostEqual(final['per_suspension_kN']['C'],60-expected)
        self.assertAlmostEqual(final['per_suspension_kN']['D'],expected-20)
        self.assertLess(final['moment_residual_kNm'],1e-6)
        overload = self.solve({'A':20.},stiffness=2.,limit=20.)['A']['settled']
        self.assertEqual(overload['state'],'完全失压后有支承超载')
        self.assertEqual(len(overload['overloaded_stops']),1)

    def test_multiple_stops_and_an_unloaded_support(self):
        # A prescribed plane d=10+2x+3y gives 8 kN at (-1,0), 12 kN
        # at (1,0), 16 kN at (0,-1) and zero at (0,1) with the gaps below.
        solution = solve_contact_equilibrium([(-1,0),(1,0),(0,-1),(0,1)],
                                             [2,2,4,1],[4,6,3,15],(1/9,-4/9),36,(0,0,0))
        self.assertTrue(all(abs(a-b)<1e-7 for a,b in zip(solution['loads_kN'],[8,12,16,0])))
        self.assertLess(solution['closures_mm'][-1],0)
        unknown = self.solve({'A':20.},unknown=['D'],stiffness=2.)['A']['settled']
        self.assertIn('资料不完整',unknown['state'])

    def test_unknown_stop_and_invalid_initial_state(self):
        a = self.solve({},unknown=['A'])['A']
        self.assertEqual(a['state'],'限位数据不完整')
        self.assertEqual(len(a['unknown_stops']),1)
        low = analyse_four_circuit_contact({'stops':[]},self.eq,self.scenarios,(1.2,0),.8,(0.,0.),100.,100.)
        self.assertTrue(all('失压前' in case['state'] for case in low))


class FourCircuitContactIntegrationTests(unittest.TestCase):
    @staticmethod
    def model():
        return json.loads((EXAMPLES/'练习_四纵列_四回路失压接触.stab_model').read_text(encoding='utf-8'))

    def test_both_event_paths_and_static_screen_are_kept(self):
        h=calculate(self.model())['results']['hydraulic']
        self.assertEqual(len(h['failure_cases']),4)
        cases={s['group']:s for s in h['collapse']}
        self.assertGreater(cases['A']['angle_deg'],0.)
        self.assertEqual(len(cases['A']['contacts']),1)
        self.assertEqual([(p['axle'],p['column']) for p in cases['A']['settled']['contacts']],[(1,1),(1,2)])
        self.assertGreater(cases['A']['settled']['contacts'][1]['force_kN'],20.)
        self.assertEqual(cases['C']['settled']['overloaded_circuits'],['A'])
        self.assertEqual(cases['D']['state'],'载荷转移阶段首触')
        self.assertGreater(cases['D']['release_fraction'],0.)
        self.assertLess(cases['D']['release_fraction'],1.)
        self.assertEqual(len(cases['D']['load_paths_m']),4)
        self.assertAlmostEqual(cases['D']['settled']['total_stops_kN'],149.863295981,places=7)
        model = self.model()
        del model['collapse_stop_stiffness_kN_mm']
        self.assertNotIn('settled',calculate(model)['results']['hydraulic']['collapse'][-1])

    def test_settled_csv_closes_forces_and_moments_in_both_reference_poses(self):
        model = self.model()
        records = list(csv.DictReader(io.StringIO(render(model,'settled_csv').decode('utf-8-sig'))))
        self.assertEqual({row['失压回路'] for row in records},set('ABCD'))
        for group in 'ABCD':
            with self.subTest(group=group):
                summary, *supports = [row for row in records if row['失压回路']==group]
                self.assertEqual(summary['支承位置'],'合计')
                self.assertEqual(summary['基准姿态'],'首触姿态' if group in 'AC' else '运输姿态')
                self.assertNotIn(f'{group} 回路',{row['支承位置'] for row in supports})
                px,py = float(summary['投影纵向坐标 / m']),float(summary['投影横向坐标 / m'])
                force, mx, my = 0.,0.,0.
                for row in supports:
                    load = float(row['支承法向合力 / kN'])
                    force += load
                    mx += load*(float(row['支承纵向坐标 / m'])-px)
                    my += load*(float(row['支承横向坐标 / m'])-py)
                    if row['启用悬架数']:
                        self.assertAlmostEqual(load,int(row['启用悬架数'])*float(row['单悬架法向力 / kN']))
                    else:
                        self.assertAlmostEqual(load,12*float(row['限位压缩 / mm']))
                self.assertAlmostEqual(force,float(summary['目标法向力 / kN']))
                self.assertAlmostEqual(mx,0.)
                self.assertAlmostEqual(my,0.)
        selected = list(csv.DictReader(io.StringIO(render(model,'settled_csv',circuit='B').decode('utf-8-sig'))))
        self.assertEqual(selected,[row for row in records if row['失压回路']=='B'])
        self.assertIn('未触限位',selected[0]['工况判定'])
        self.assertTrue(all(row['启用悬架数'] for row in selected[1:]))

    @unittest.skipUnless(importlib.util.find_spec('ezdxf'), 'ezdxf not installed')
    def test_measured_outline_preserves_axle_geometry_and_calculations(self):
        import ezdxf

        model = self.model()
        reference = calculate(model)
        model.update(trailer_outline_enabled=True, trailer_front_overhang_m=0.75,
                     trailer_rear_overhang_m=1.25, trailer_outline_width_m=6.4)
        self.assertEqual(calculate(model), reference)
        # Axle centres span 4500 mm. The two overhangs add 2000 mm.
        self.assertEqual(preview_hydraulic_layout(model)['trailer_outline_mm'],
                         (-3000., -3200., 3500., 3200.))
        for kind in ('support','failure','collapse','settled'):
            with self.subTest(kind=kind):
                drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(render(model, kind+'_dxf')),encoding='utf-8'))
                self.assertFalse(drawing.audit().errors)
                space = drawing.modelspace()
                outlines = list(space.query('LWPOLYLINE[layer=="TRAILER_OUTLINE"]'))
                self.assertEqual(len(outlines),1 if kind=='support' else 4)
                for outline in outlines:
                    xs, ys = zip(*outline.get_points('xy'))
                    self.assertTrue(outline.closed)
                    self.assertAlmostEqual(max(xs)-min(xs),6500.)
                    self.assertAlmostEqual(max(ys)-min(ys),6400.)
                measurements = [round(dimension.get_measurement()) for dimension in space.query('DIMENSION')]
                for size in (4500,5200,6500,6400):
                    self.assertEqual(measurements.count(size),len(outlines))

        for changes, message in [({'trailer_outline_width_m': 4.9}, '挂车外廓宽度'),
                                 ({'trailer_front_overhang_m': -0.2}, '首轴至车头外缘'),
                                 ({'trailer_rear_overhang_m': ''}, '末轴至车尾外缘')]:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError,message):
                calculate({**model, **changes})
        self.assertEqual(calculate({**model, 'trailer_outline_enabled': False, 'trailer_outline_width_m': ''}), reference)

    @unittest.skipUnless(importlib.util.find_spec('ezdxf'), 'ezdxf not installed')
    def test_fault_dxf_sheets_are_editable_in_real_millimetres(self):
        import ezdxf

        model = self.model()
        expected = [4500.,1500.,5200.,1600.,2000.,1600.]
        for kind, number in [('failure','ST-02'),('collapse','ST-03'),('settled','ST-04')]:
            with self.subTest(kind=kind):
                raw = render(model,kind+'_dxf')
                drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8'))
                self.assertEqual(drawing.header['$INSUNITS'],4)
                self.assertEqual(drawing.dxfversion,'AC1024')
                self.assertEqual(drawing.audit().errors,[])
                space = drawing.modelspace()
                self.assertEqual(len(space.query('LWPOLYLINE[layer=="TRAILER_OUTLINE"]')),4)
                dims = list(space.query('DIMENSION'))
                self.assertEqual(len(dims),len(expected)*4)
                for actual,want in zip(dims,expected*4):
                    self.assertAlmostEqual(actual.get_measurement(),want)
                    self.assertEqual(actual.override().get('dimlfac'),1.)
                labels = [e.dxf.text for e in space.query('TEXT')]
                self.assertTrue(any(number in label for label in labels))
                self.assertIn('C 回路失压',labels)
                self.assertGreater(len(space.query('LINE[layer=="PROJECTION"]')),0)
                if kind=='settled':
                    self.assertTrue({'55.22','22.41','123.10','149.86','限位 1/1','限位 1/2'}.issubset(labels))
                    self.assertTrue(space.query('TEXT[layer=="CAUTION"]'))
                if kind=='collapse':
                    self.assertTrue(space.query('LWPOLYLINE[layer=="PIVOT"]'))
                selected = ezdxf.read(io.TextIOWrapper(
                    io.BytesIO(render(model, kind+'_dxf', circuit='C')), encoding='utf-8'))
                self.assertFalse(selected.audit().errors)
                detail = selected.modelspace()
                self.assertEqual(len(detail.query('LWPOLYLINE[layer=="TRAILER_OUTLINE"]')),1)
                measurements = [d.get_measurement() for d in detail.query('DIMENSION')]
                self.assertEqual(len(measurements),len(expected))
                for actual,want in zip(measurements,expected):
                    self.assertAlmostEqual(actual,want)
                titles = {e.dxf.text for e in detail.query('TEXT')}
                self.assertIn('C 回路失压',titles)
                self.assertTrue(any(f'{number}-C' in title for title in titles))
                self.assertFalse({'A 回路失压','B 回路失压','D 回路失压'} & titles)

        with self.assertRaisesRegex(ValueError,'可指定回路'):
            render(model,'support_dxf',circuit='C')
        with self.assertRaisesRegex(ValueError,'请选择'):
            render(model,'failure_dxf',circuit='E')

        del model['collapse_stop_stiffness_kN_mm']
        with self.assertRaisesRegex(ValueError,'没有可绘制'):
            render(model,'settled_dxf')

    @unittest.skipUnless(all(importlib.util.find_spec(name) for name in ('ezdxf','docx','matplotlib')), 'export dependencies not installed')
    def test_reports_contain_both_distinct_images(self):
        model = self.model()
        contact = render(model,'collapse')
        failure = render(model,'failure')
        settled = render(model,'settled')
        self.assertTrue(all(img.startswith(b'\x89PNG') for img in (contact,failure,settled)))
        self.assertEqual(len({contact,failure,settled}),3)
        with ZipFile(io.BytesIO(render(model,'review_zip'))) as review:
            self.assertEqual(review.read('失压静载明细.csv'),render(model,'settled_csv'))
            report = review.read('计算报告.docx')
        with ZipFile(io.BytesIO(report)) as doc:
            body = doc.read('word/document.xml').decode()
            self.assertIn('载荷转移阶段首触',body)
            self.assertIn('149.86',body)
            self.assertIn('492.39',body)
            self.assertIn('法向力合计 978.34 kN',body)
            media = [doc.read(n) for n in doc.namelist() if n.startswith('word/media/')]
            self.assertTrue(all(img in media for img in (contact,failure,settled)),'三类图纸均需保留')
