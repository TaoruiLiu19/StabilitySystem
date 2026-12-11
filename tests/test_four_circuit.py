import importlib.util
import io
import json
import math
import unittest
from zipfile import ZipFile

from app.core.four_circuit import CircuitSpring, FourCircuitEquilibrium
from app.service import calculate
from backend.export import render
from tests.test_hydraulic_layout import EXAMPLES


def four_example():
    return json.loads((EXAMPLES/'练习_四纵列_四回路与支承高差.stab_model').read_text(encoding='utf-8-sig'))


class FourCircuitTests(unittest.TestCase):
    def test_rectangular_force_balance_and_height_compatibility(self):
        result = calculate(four_example())['results']['hydraulic']
        self.assertEqual(len(result['footprint_m']),4)
        for case,expected in zip(result['circuits'],(340.,150.,150.,340.)):
            self.assertAlmostEqual(case['level_kN'],expected)
        # Use separate front/rear and left/right equilibrium rather than the solver's basis.
        n = 980/math.sqrt(1+.03**2+.05**2)
        front = n*(1.5+.075)/3.
        left = n*(1.8+.125)/3.6
        a = (4-(n-front-left)/20+(front+left)/10)/.30
        for row,expected in zip(result['circuits'],(a,front-a,left-a,n-front-left+a)):
            self.assertAlmostEqual(row['route_kN'],expected)
        self.assertAlmostEqual(result['geometry'][0]['angle_deg'],math.degrees(math.atan(1.5/2.5)))
        scenarios = {case['group']:case for case in result['failure_cases']}
        self.assertEqual(scenarios['A']['state'],'超出剩余支承范围')
        self.assertEqual(scenarios['D']['state'],'剩余三点静载满足')
        self.assertEqual(result['collapse'],[])

    def test_unilateral_contact_inside_footprint(self):
        points = {'A':(1.,-1.),'B':(1.,1.),'C':(-1.,-1.),'D':(-1.,1.)}
        eq = FourCircuitEquilibrium.from_supports(points,dict.fromkeys(points,1),dict.fromkeys(points,CircuitSpring(1.,0.)))
        signed = eq.shares(.6,.6,100.,compression_only=False)
        self.assertAlmostEqual(signed['C'],-.05)
        restricted = eq.shares(.6,.6,100.)
        for group,expected in zip('ABCD',(.2,.6,0.,.2)):
            self.assertAlmostEqual(restricted[group],expected)
        self.assertLess(min(eq.shares(1.2,0.,100.).values()),0.)

    def test_four_circuit_wind_limit_and_signed_baseline(self):
        model = four_example()
        model['suspension_limit_kN'] = 90
        result = calculate(model)['results']['hydraulic']
        cases = result['road_loads']['cases']
        case = next(c for c in cases if c['name']=='制动与向右侧风')
        normal = result['normal_kN']
        front = (normal*1.575 + 60*2.5)/3
        left = (normal*1.925 - 35*3.1)/3.6
        a = (4-(normal-front-left)/20+(front+left)/10)/.30
        self.assertAlmostEqual(case['circuits_kN']['A'],a)
        self.assertAlmostEqual(case['circuits_kN']['D'],normal-front-left+a)
        for entry in result['road_loads']['wind_thresholds']:
            self.assertIsNotNone(entry['wind_kN'])
            if entry['wind_kN']>0:
                trial = dict(model,route_wind_kN=entry['wind_kN']+.001)
                tested = calculate(trial)['results']['hydraulic']['road_loads']['cases']
                name = '制动与'+entry['direction']+'侧风'
                self.assertNotEqual(next(c for c in tested if c['name']==name)['support_state'],'悬架反力满足')

    def test_legacy_and_missing_four_circuit_inputs(self):
        model = four_example()
        del model['circuit_springs']['D']
        with self.assertRaisesRegex(ValueError,'D 回路'):
            calculate(model)
        model = four_example()
        model['suspension_grid'] = ['AABB','AABB','CCCC','CCCC']
        with self.assertRaisesRegex(ValueError,'至少启用'):
            calculate(model)

    def test_four_circuit_longitudinal_cargo_increment(self):
        model = four_example()
        model.update(beam_enabled=True,beam_front_m=2,beam_rear_m=4,beam_cargo_xg_mm=0,
                     beam_e_mpa=205000,beam_i_mm4=1500000000)
        model['circuit_springs'] = {key:{'stiffness_kN_mm':10,'rest_offset_mm':2} for key in 'ABCD'}
        result = calculate(model)['results']['structural']
        for force in result['axle_loads_kN']:
            self.assertAlmostEqual(force,196.)
        self.assertAlmostEqual(result['front_force_kN'],392.)

    @unittest.skipUnless(all(importlib.util.find_spec(n) for n in ('ezdxf','docx','matplotlib')), 'export dependencies not installed')
    def test_cad_and_report_include_the_fourth_circuit(self):
        import ezdxf
        model = four_example()
        drawing = ezdxf.read(io.TextIOWrapper(io.BytesIO(render(model,'support_dxf')),encoding='utf-8'))
        self.assertFalse(drawing.audit().has_errors)
        self.assertEqual(len(drawing.modelspace().query('CIRCLE[layer=="GROUP_D"]')),4)
        boundary = drawing.modelspace().query('LWPOLYLINE[layer=="SUPPORT"]')[0]
        self.assertEqual(len(boundary),4)
        failure_png = render(model,'collapse')
        with ZipFile(io.BytesIO(render(model,'report'))) as doc:
            document = doc.read('word/document.xml').decode()
            self.assertIn('剩余三点筛查',document)
            self.assertIn('整组刚度',document)
            self.assertTrue(any(doc.read(item)==failure_png for item in doc.namelist() if item.startswith('word/media/')))
