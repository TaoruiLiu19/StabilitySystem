import csv
import importlib.util
import io
import json
from pathlib import Path
import unittest
from app.core.beam import calculate_beam, convert_support_coordinates
from app.core.calcstep import CalcLog
from app.core.support import MODE_3P_FRONT, MODE_3P_REAR


EXAMPLE_4_1 = Path(__file__).resolve().parents[1] / 'examples' / '例4-1_四托架与纵梁加强.stab_model'
TWO_ZONES = EXAMPLE_4_1.with_name('练习_四托架_两段纵梁加强.stab_model')
CAMBER = EXAMPLE_4_1.with_name('练习_预拱与加载后线形.stab_model')


class BeamTests(unittest.TestCase):
    def setUp(self):
        self.p = dict(n=2, a_m=1.5, n1=1, n2=1, m1_t=200,
                      mode=MODE_3P_FRONT, manual_points=None)
        self.model = dict(beam_front_m=0, beam_rear_m=3, beam_cargo_xg_mm=0,
                          beam_e_mpa=200000, beam_i_mm4=10_000_000_000)

    def test_symmetric_analytical_beam(self):
        # Endpoint cargo forces cancel half of the end reactions. Remaining
        # beam model is a centre force on a simply supported 3 m beam.
        b = calculate_beam(self.p, self.model, CalcLog())
        self.assertAlmostEqual(b['front_force_kN'], 980)
        for load in b['axle_loads_kN']:
            self.assertAlmostEqual(load, 980)
        self.assertAlmostEqual(b['negative_moment_kNm'], -735)
        self.assertAlmostEqual(b['shear_kN'], 490)
        self.assertAlmostEqual(abs(b['deflection_mm']), 0.275625)
        self.assertAlmostEqual(b['deflection_position_m'], 1.5)
        self.assertTrue(all(v is None for v in b['checks'].values()))

    def test_offsets_and_limits(self):
        self.p.update(n=10, n1=3, n2=7)
        self.model.update(beam_front_m=2, beam_rear_m=13, beam_cargo_xg_mm=-1000,
                          beam_negative_limit=1, beam_positive_limit=100000)
        b = calculate_beam(self.p, self.model, CalcLog())
        self.assertAlmostEqual(sum(b['axle_loads_kN']),1960)
        self.assertAlmostEqual(b['axle_loads_kN'][0], 326.6666666667/3)
        self.assertAlmostEqual(b['axle_loads_kN'][-1], 2*816.6666666667/7)
        self.assertTrue(b['checks']['positive'])
        self.p['mode'] = MODE_3P_REAR
        b = calculate_beam(self.p, self.model, CalcLog())
        self.assertAlmostEqual(sum(b['axle_loads_kN']),1960)

    def test_parabolic_camber_creates_two_distinct_off_station_profile_minima(self):
        from app.rendering.beam_csv import export_beam_csv
        from app.service import calculate

        # After combining the end loads, the elastic beam has a 98 kN upward
        # midpoint force. Solve the derivative of the closed-form half-beam
        # displacement plus the -3 mm parabolic initial shape.
        span, load, ei, camber = 3., 98., 20000., -3.
        midpoint = 1000 * load * span**3 / (48*ei)
        s = (-4*camber/(3*midpoint)-1)/2
        expected_position = span*s
        expected_minimum = midpoint*s*(3-4*s*s)+4*camber*s*(1-s)
        output = calculate(json.loads(CAMBER.read_text(encoding='utf-8')))['results']['structural']
        high, low = output['extremes']['loaded_profile']
        self.assertEqual(high['value'], 0.)
        self.assertEqual(high['regions_m'], [[0.,0.],[3.,3.]])
        self.assertAlmostEqual(low['value'], expected_minimum)
        self.assertEqual(len(low['regions_m']), 2)
        self.assertAlmostEqual(output['deflection_mm'], midpoint)
        self.assertAlmostEqual(output['deflection_position_m'], span/2)
        self.assertFalse(output['checks']['deflection'])
        rows = csv.reader(io.StringIO(export_beam_csv(output).decode('utf-8-sig')))
        next(rows)
        stations = {float(row[0]):list(map(float,row[1:])) for row in rows}
        for point, expected_x, shear in zip(low['regions_m'], (expected_position,span-expected_position), (-49.,49.)):
            self.assertEqual(point[0],point[1])
            self.assertAlmostEqual(point[0],expected_x)
            self.assertEqual(stations[point[0]][1:3],[shear,shear])
            self.assertAlmostEqual(stations[point[0]][4],expected_minimum)

    def test_coordinate_origins_and_force_equilibrium(self):
        self.p.update(n=10, n1=3, n2=7)
        self.model.update(beam_front_m=2, beam_rear_m=13, beam_cargo_xg_mm=-1000)
        log = CalcLog()
        b = calculate_beam(self.p, self.model, log)
        self.assertAlmostEqual(b['cargo_xg_m'], 8.5)
        self.assertAlmostEqual(b['front_force_kN'] + b['rear_force_kN'], 1960)
        self.assertAlmostEqual(b['front_force_kN'] * 2 + b['rear_force_kN'] * 13, 1960 * 8.5)
        self.assertIn('8.50 m', next(step.substituted for step in log.steps if step.title == '支点与货物重心位置'))

    def test_convert_legacy_coordinates_and_remove_the_end_support_datum(self):
        from app.service import calculate

        source = json.loads(EXAMPLE_4_1.read_text(encoding='utf-8'))
        settings = {**source, 'reference':'cargo', 'position_unit':'mm', 'positions':'−5000，2000，＋5000，-2000',
                    'height_unit':'m', 'elevations':'0.120,0.106,0.100,0.114'}
        converted = convert_support_coordinates(settings)
        supports = converted['supports']
        self.assertEqual([s['x_m'] for s in supports], [10.,13.,17.,20.])
        self.assertEqual([s['source_row'] for s in supports], [3,2,4,1])
        self.assertTrue(all(abs(s['offset_mm'])<1e-9 for s in supports))
        result = calculate({**source, **converted['fields']})['results']['structural']
        self.assertAlmostEqual(result['positive_moment_kNm'], 8375.)
        for support, expected in zip(result['supports'], (2500,0,0,2500)):
            self.assertAlmostEqual(support['force_kN'], expected)

        settings.update(elevations='120,111,100,124',height_unit='mm')
        offsets = [s['offset_mm'] for s in convert_support_coordinates(settings)['supports']]
        self.assertEqual(offsets,[0,5,10,0])

    def test_convert_support_coordinates_checks_reference_and_inputs(self):
        settings = dict(n=10,a_m=1.5,beam_cargo_xg_mm=1000, reference='center',
                        position_unit='m',height_unit='mm',positions='2,-4')
        from_center = convert_support_coordinates(settings)
        from_cargo = convert_support_coordinates({**settings,'reference':'cargo','positions':'1,-5'})
        self.assertEqual(from_center['fields'], from_cargo['fields'])
        self.assertEqual(from_center['cargo_x_m'],6.5)
        for changes, error in (
            ({'positions':'1,,2'},'分隔数值'), ({'positions':'2,-4','elevations':'1'},'一一对应'),
            ({'positions':'2,2'},'间距过小'), ({'positions':'500,-4'},'超出车架范围'),
            ({'positions':'-2,-4'},'重心须位于'), ({'position_unit':'cm'},'请选择位置'),
        ):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError,error):
                convert_support_coordinates({**settings, **changes})

    def test_reject_invalid_geometry(self):
        for changes in ({'beam_front_m': -1}, {'beam_rear_m': 4},
                        {'beam_cargo_xg_mm': 2000}, {'beam_e_mpa': 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                calculate_beam(self.p, {**self.model, **changes}, CalcLog())
        self.p['manual_points'] = {'xA': 1}
        with self.assertRaises(ValueError):
            calculate_beam(self.p, self.model, CalcLog())

    def test_book_example_4_1_against_table_and_virtual_work(self):
        from app.service import calculate

        model = json.loads(EXAMPLE_4_1.read_text(encoding='utf-8'))
        result = calculate(model)['results']['structural']
        for support, expected in zip(result['supports'], (2500, 0, 0, 2500)):
            self.assertAlmostEqual(support['force_kN'], expected, places=5)
        self.assertGreater(result['supports'][1]['gap_mm'], 0)
        self.assertGreater(result['supports'][2]['gap_mm'], 0)
        self.assertAlmostEqual(result['positive_moment_kNm'], 8375)
        self.assertEqual(result['extremes']['moment'][0]['regions_m'],[[10.,10.],[20.,20.]])
        self.assertEqual(result['extremes']['shear'][0]['regions_m'],[[9.,10.]])
        self.assertEqual(result['extremes']['shear'][1]['regions_m'],[[20.,21.]])
        moment = {p['x']: p['moment'] for p in result['curve']}
        for x, expected in ((1.5,187.5),(6,3000),(9,6750),(10,8375),(12,7000),(15,6250)):
            self.assertAlmostEqual(moment[x], expected, places=6)

        # Unit-load formula for centre displacement. Simpson integrates the
        # product of two straight lines exactly on each constant-EI interval.
        forces = [(1.5*i,125 if i in (0,20) else 250) for i in range(21)]
        forces += [(10,-2500),(20,-2500)]
        breaks = sorted({7,23,15,*(x for x,_ in forces)})

        def integrand(x):
            return sum(f*max(x-after,0) for after,f in forces)*min(x,30-x)/2

        value = 0.
        for a,b in zip(breaks,breaks[1:]):
            centre = (a+b)/2
            ei = 205000 * (11.96e9 if 7 < centre < 23 else 6.58e9) * 1e-9
            value += (b-a)*(integrand(a)+4*integrand(centre)+integrand(b))/(6*ei)
        self.assertAlmostEqual(result['deflection_position_m'], 15)
        self.assertAlmostEqual(result['deflection_mm'], -1000*value, places=6)
        self.assertAlmostEqual(result['shear_steps'][-1]['right_kN'], 0.)

    def test_book_midspan_difference_is_explained_by_the_conjugate_load_area(self):
        from app.service import calculate

        # Published right-edge position, virtual-load area and centroid
        # offset for each interval of the symmetric half-beam (Table 4-3).
        intervals = [
            (1.5,140.63,.50),(3,703.13,.60),(4.5,1828.13,.65),(6,3515.63,.68),
            (7,5625,.47),(7.5,1211.72,.24),(9,4717.97,.70),(10,4159.38,.48),
            (10.5,2242.97,.25),(12,6161.72,.77),(13.5,5542.97,.76),(15,5233.59,.75),
        ]
        def midspan_virtual_moment(areas):
            return -sum(area*(right-offset) for right,area,offset in areas)

        self.assertAlmostEqual(sum(area for _,area,_ in intervals),41082.84)
        self.assertAlmostEqual(midspan_virtual_moment(intervals),-389237.,delta=.1)
        baseline_ei = 205000 * 6.58e9 * 1e-9
        self.assertEqual(round(midspan_virtual_moment(intervals)*1000/baseline_ei),-289)

        # At x=7 the strengthening begins. The previous interval uses
        # the unreinforced moment at 7-, before the stiffness change.
        true_area = (7-6)*(3000+4125)/2
        self.assertEqual(true_area,3562.5)
        intervals[4] = (7,true_area,.47)
        corrected = midspan_virtual_moment(intervals)*1000/baseline_ei
        self.assertAlmostEqual(corrected,-278.5743,places=4)
        result = calculate(json.loads(EXAMPLE_4_1.read_text(encoding='utf-8')))['results']['structural']
        self.assertAlmostEqual(result['deflection_mm'],corrected,delta=.1)

    def test_multiple_reinforcement_zones_against_virtual_work(self):
        from app.service import calculate

        model = json.loads(TWO_ZONES.read_text(encoding='utf-8'))
        model['beam_reinforcements'].reverse()
        result = calculate(model)['results']['structural']
        intervals = [(0,7,1348900),(7,14,2451800),(14,16,1348900),(16,23,2451800),(23,30,1348900)]
        self.assertEqual([(s['start_m'],s['end_m'],s['ei_kNm2']) for s in result['rigidity_sections']],intervals)
        for support, expected in zip(result['supports'], (2500,0,0,2500)):
            self.assertAlmostEqual(support['force_kN'],expected)
        self.assertAlmostEqual(result['positive_moment_kNm'],8375)

        # Independently sum real-load moments and multiply by the moment
        # diagram of a unit force at x=15. Simpson is exact per interval.
        loads = [(1.5*i,125 if i in (0,20) else 250) for i in range(21)]+[(10,-2500),(20,-2500)]
        def moment_product(x):
            return sum(load*(x-position) for position,load in loads if position<x)*min(x,30-x)/2

        integral = 0.
        for start,end,ei in intervals:
            bounds = sorted({start,end,*(x for x,_ in loads if start<x<end)})
            for a,b in zip(bounds,bounds[1:]):
                integral += (b-a)*(moment_product(a)+4*moment_product((a+b)/2)+moment_product(b))/(6*ei)
        self.assertAlmostEqual(result['deflection_position_m'],15)
        self.assertAlmostEqual(result['deflection_mm'],-1000*integral,places=6)

    def test_reinforcement_controls_contact_and_checks_interval_geometry(self):
        # Uniformity is broken twice in each half. For a unit upward load
        # at midspan, the flexibility is 2 * integral (x/2)**2 / EI.
        zones = [{'start_m':a,'end_m':b,'added_ei_kNm2':2000000} for a,b in ((.5,1.25),(1.75,2.5))]
        flexibility = sum((b**3-a**3)/(6*ei) for a,b,ei in
                          ((0,.5,2000000),(.5,1.25,4000000),(1.25,1.5,2000000)))
        for gap in (.08,.4):
            with self.subTest(gap=gap):
                model = {**self.model,'beam_extra_supports':f'1.5:{gap}','beam_reinforcements':zones}
                result = calculate_beam(self.p,model,CalcLog())
                centre = max(0,980-gap/1000/flexibility)
                end = (1960-centre)/2
                for support,expected in zip(result['supports'],(end,centre,end)):
                    self.assertAlmostEqual(support['force_kN'],expected,places=5)
                self.assertAlmostEqual(result['supports'][1]['gap_mm'],max(0,gap-980*flexibility*1000))
        adjacent = [dict(zones[0],end_m=1),dict(zones[1],start_m=1)]
        model = {**self.model,'beam_reinforcements':adjacent}
        self.assertEqual(len(calculate_beam(self.p,model,CalcLog())['reinforcement_zones']),2)
        for other, message in ((dict(zones[1],start_m=1),'加强区重叠'),
                               (dict(zones[1],end_m=3.1),'车架范围内'),
                               (dict(zones[1],added_ei_kNm2=0),'刚度须为有限正数')):
            model['beam_reinforcements'] = [zones[0],other]
            with self.subTest(message=message), self.assertRaisesRegex(ValueError,message):
                calculate_beam(self.p,model,CalcLog())

    @unittest.skipUnless(importlib.util.find_spec('ezdxf') and importlib.util.find_spec('matplotlib'), 'export dependencies not installed')
    def test_engineering_dxf_uses_true_stations_and_native_curves(self):
        import ezdxf
        from backend.export import render

        model = json.loads(EXAMPLE_4_1.read_text(encoding='utf-8'))
        for kind in ('loading','beam_forces','moment','shear','deflection'):
            with self.subTest(kind=kind):
                raw = render(model,kind+'_dxf')
                doc = ezdxf.read(io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8'))
                space = doc.modelspace()
                self.assertEqual(doc.units,4)
                self.assertFalse(doc.audit().errors)
                texts = [e.dxf.text for e in space.query('TEXT')]
                if kind=='loading':
                    dims = [d.get_measurement() for d in space.query('DIMENSION')]
                    self.assertEqual([round(d) for d in dims],[10000,10000,10000,30000])
                    self.assertEqual(len(space.query('LINE[layer=="OPEN_SUPPORT"]')),2)
                    self.assertTrue(any('加强段 7.000–23.000 m' in label for label in texts))
                elif kind=='beam_forces':
                    self.assertEqual(len(space.query('LINE[layer=="CROSSBEAM_FORCE"]')),21)
                    self.assertIn('+125.00',texts)
                    self.assertIn('+250.00',texts)
                else:
                    curve = space.query('LWPOLYLINE[layer=="RESPONSE"]').first
                    vertices = list(curve.get_points('xy'))
                    left = vertices[0][0]
                    self.assertAlmostEqual(left,0.)
                    self.assertAlmostEqual(vertices[-1][0]-left,30000.)
                    if kind=='moment':
                        peaks = space.query('CIRCLE[layer=="EXTREME"]')
                        self.assertEqual([round(p.dxf.center.x-left) for p in peaks],[10000,20000])
                    if kind=='shear':
                        self.assertTrue(any(x==a and y!=b and abs(x-left-10000.)<1e-8
                                            for (x,y),(a,b) in zip(vertices,vertices[1:])))
                    if kind=='deflection':
                        p = space.query('CIRCLE[layer=="EXTREME"]').first
                        self.assertAlmostEqual(p.dxf.center.x-left,15000.)

        modified = {**model,'beam_camber_mm':20,'beam_deflection_limit':150}
        raw = render(modified,'deflection_dxf')
        doc = ezdxf.read(io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8'))
        self.assertEqual(len(doc.modelspace().query('LWPOLYLINE[layer=="LOADED_PROFILE"]')),1)
        self.assertEqual(len(doc.modelspace().query('LINE[layer=="LIMIT"]')),2)
        self.assertIn('超出允许值',[e.dxf.text for e in doc.modelspace().query('TEXT[layer=="LIMIT"]')])

        model = json.loads(CAMBER.read_text(encoding='utf-8'))
        drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(render(model,'deflection_dxf')),encoding='utf-8'))
        space = drawing.modelspace()
        profile = space.query('LWPOLYLINE[layer=="LOADED_PROFILE"]').first
        positions = [x for x,_ in profile.get_points('xy')]
        for expected in (676.870748,2323.129252):
            self.assertTrue(any(abs(x-expected)<1e-6 for x in positions))
            self.assertTrue(any(abs(circle.dxf.center.x-expected)<1e-6 for circle in space.query('CIRCLE[layer=="EXTREME"]')))
        self.assertIn('距前端 0.677、2.323 m', [e.dxf.text for e in space.query('TEXT')])

        two_zones = json.loads(TWO_ZONES.read_text(encoding='utf-8'))
        raw = render(two_zones,'loading_dxf')
        drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(raw),encoding='utf-8'))
        lines = drawing.modelspace().query('LINE[layer=="REINFORCEMENT"]')
        self.assertEqual([(line.dxf.start.x,line.dxf.end.x) for line in lines if line.dxf.start.y==line.dxf.end.y],
                         [(7000,14000),(16000,23000)])
