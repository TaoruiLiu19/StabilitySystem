import csv
import io
import json
from pathlib import Path
import unittest

from app.core.contact_equilibrium import settled_contacts
from app.core.four_circuit import CircuitSpring, FourCircuitEquilibrium
from app.rendering.settled_trace import export_settled_csv
from app.service import calculate


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def example(name):
    return json.loads((EXAMPLES / f'{name}.stab_model').read_text(encoding='utf-8-sig'))


def fixture():
    return example('练习_四纵列_分位置机械限位')


class StopPropertyTests(unittest.TestCase):
    def test_recovers_independently_balanced_loads_on_stops_of_different_stiffness(self):
        points = {'A':(-1.,-1.),'B':(1.,-1.),'C':(-1.,1.),'D':(1.,1.)}
        eq = FourCircuitEquilibrium.from_supports(points,dict.fromkeys(points,1),
                                                   dict.fromkeys(points,CircuitSpring(2.,0.)))
        stops = [{'axle':4,'column':1,'x_m':1.,'y_m':1.,'gap_mm':1.,'stiffness_kN_mm':4.,'limit_kN':20.},
                 {'axle':3,'column':1,'x_m':1.,'y_m':.5,'gap_mm':.5,'stiffness_kN_mm':8.,'limit_kN':30.}]
        config = {'stops':stops,'stiffness_kN_mm':None,'limit_kN':None,'property_overrides':stops}
        # The trial plane d=4+x+0.5y mm gives 5,9,7 kN on the
        # surviving circuits and 18,38 kN at the two stops.
        result = settled_contacts(config,eq,'D',dict.fromkeys(points,0.),(53/77,30/77),77.,100.)
        for group, load in {'A':5.,'B':9.,'C':7.}.items():
            self.assertAlmostEqual(result['per_suspension_kN'][group],load)
        for point, force in zip(result['contacts'],(18.,38.)):
            self.assertAlmostEqual(point['force_kN'],force)
            self.assertAlmostEqual(point['force_kN'],point['compression_mm']*point['stiffness_kN_mm'])
        self.assertEqual([stop['axle'] for stop in result['overloaded_stops']],[3])
        self.assertLess(result['moment_residual_kNm'],1e-7)

    def test_position_overrides_change_settled_forces_and_export_actual_parameters(self):
        baseline = example('练习_四纵列_四回路失压接触')
        before = calculate(baseline)['results']['hydraulic']
        hydraulic = calculate(fixture())['results']['hydraulic']
        self.assertEqual(before['collapse'][0]['angle_deg'],hydraulic['collapse'][0]['angle_deg'])
        settled = hydraulic['collapse'][3]['settled']
        point = settled['contacts'][0]
        self.assertEqual((point['axle'],point['column'],point['stiffness_kN_mm'],point['limit_kN']),(4,4,16.,140.))
        self.assertAlmostEqual(point['force_kN'],156.4155,places=3)
        self.assertEqual(settled['overloaded_stops'],[point])
        rows = list(csv.DictReader(io.StringIO(export_settled_csv(hydraulic,'D').decode('utf-8-sig'))))
        row = next(row for row in rows if row['支承位置']=='限位 4 轴 / 4 列')
        self.assertEqual(row['支承状态'],'超载')
        self.assertEqual(float(row['采用限位刚度 / kN/mm']),16.)
        self.assertEqual(float(row['采用限位允许载荷 / kN']),140.)

    def test_missing_stiffness_keeps_first_contact_and_invalid_positions_are_rejected(self):
        model = fixture()
        model.pop('collapse_stop_stiffness_kN_mm')
        hydraulic = calculate(model)['results']['hydraulic']
        case = hydraulic['collapse'][3]
        self.assertEqual(case['state'],'载荷转移阶段首触')
        self.assertTrue(case['contacts'])
        self.assertEqual(case['settled'],{'state':'限位刚度不完整，无法计算完全失压后的承载'})

        model['collapse_stop_grid'][3][3] = '-'
        with self.assertRaisesRegex(ValueError,'已知下沉量的位置'):
            calculate(model)
        model = fixture()
        model['collapse_stop_properties'].append(model['collapse_stop_properties'][0])
        with self.assertRaisesRegex(ValueError,'重复填写'):
            calculate(model)

    def test_missing_capacity_is_reported_at_the_unrated_bearing_stop(self):
        model = fixture()
        model.pop('collapse_stop_limit_kN')
        model['collapse_stop_properties'][0]['limit_kN'] = 100
        hydraulic = calculate(model)['results']['hydraulic']
        settled = hydraulic['collapse'][0]['settled']
        self.assertEqual(settled['state'],'已求静载，限位承载力待核')
        self.assertIsNone(settled['contacts'][0]['limit_kN'])
        self.assertEqual(settled['contacts'][1]['limit_kN'],100.)
        rows = list(csv.DictReader(io.StringIO(export_settled_csv(hydraulic,'A').decode('utf-8-sig'))))
        row = next(row for row in rows if row['支承位置']=='限位 1 轴 / 1 列')
        self.assertEqual(row['支承状态'],'载荷待核')
