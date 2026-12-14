import csv
import io
import json
import math
from pathlib import Path
import unittest

from app.rendering.axle_csv import export_axle_csv
from app.rendering.route_csv import export_route_csv
from app.rendering.settled_trace import export_settled_csv
from app.service import calculate


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def example(name):
    return json.loads((EXAMPLES / f'{name}.stab_model').read_text(encoding='utf-8-sig'))


def records(data):
    return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))


class CircuitRatingTests(unittest.TestCase):
    def test_road_control_uses_utilization_and_the_same_rating_in_csv_and_wind_boundary(self):
        model = example('练习_三纵列_分回路额定载荷')
        hydraulic = calculate(model)['results']['hydraulic']
        self.assertEqual(hydraulic['circuit_limits_kN'],{'A':130.,'B':180.,'C':125.})
        # Bridge: balance the rear reactions using the normal force, the
        # projected cargo centre and the moment from 45 kN of positive sidewind.
        normal = 980/math.hypot(1,.04,.05)
        rear = normal*(1.5-2.5*.04)/3
        right_minus_left = (normal*2.5*.05+45*3.4)/1.8
        right_per_suspension = (rear+right_minus_left)/4
        route = hydraulic['route_sections']
        control = route['summary']['load']
        self.assertEqual((control['section'],control['case'],control['group']),('桥头坡段','向右侧风','C'))
        self.assertGreater(route['sections'][1]['summary']['load']['load_kN'],control['load_kN'])
        self.assertAlmostEqual(control['load_kN'],right_per_suspension)
        self.assertAlmostEqual(control['ratio'],right_per_suspension/125)
        self.assertEqual(control['limit_kN'],125)
        # On the level base, 80 kN of braking moves the resultant forward.
        # Positive sidewind then adds W*3.4/(3.6*2) to each right suspension.
        base_right = (980/2-80*2.5/3)/4
        threshold = (125-base_right)*7.2/3.4
        right = hydraulic['road_loads']['wind_thresholds'][1]
        self.assertEqual(right['reason'],'C 回路达额定载荷')
        self.assertAlmostEqual(right['wind_kN'],threshold)

        records_by_case = {(row['路段'],row['工况']):row for row in records(export_route_csv(hydraulic))}
        row = records_by_case['桥头坡段','向右侧风']
        self.assertEqual((float(row['B 回路额定单悬架 / kN']),float(row['C 回路额定单悬架 / kN'])),(180.,125.))
        self.assertAlmostEqual(float(row['C 回路单悬架 / kN']),right_per_suspension)
        self.assertEqual(row['支承判定'],'超过额定载荷')
        axle = next(row for row in records(export_axle_csv(hydraulic)) if row['回路']=='C')
        self.assertEqual(float(axle['采用单悬架额定载荷 / kN']),125.)

    def test_four_circuit_limits_follow_surviving_circuits_into_failure_results(self):
        model = example('练习_四纵列_四回路失压接触')
        original = calculate(model)['results']['hydraulic']
        model['circuit_suspension_limits_kN'] = {'A':140,'C':110,'D':100}
        revised = calculate(model)['results']['hydraulic']
        self.assertEqual(original['circuits'],revised['circuits'])
        checks = {case['group']:case for case in revised['failure_cases']}
        self.assertEqual(checks['D']['state'],'剩余回路超载')
        self.assertGreater(checks['D']['per_suspension_kN']['C'],110.)
        self.assertLess(checks['D']['per_suspension_kN']['B'],120.)
        settled = next(case['settled'] for case in revised['collapse'] if case['group']=='C')
        self.assertEqual(settled['overloaded_circuits'],['D'])
        record = next(row for row in records(export_settled_csv(revised,'C')) if row['支承位置']=='D 回路')
        self.assertEqual(record['支承状态'],'超载')
        self.assertEqual(float(record['采用单悬架额定载荷 / kN']),100.)

    def test_ratings_validate_values_and_keep_uniform_models_compatible(self):
        model = example('练习_三纵列_分回路额定载荷')
        model.pop('circuit_suspension_limits_kN')
        baseline = calculate(model)
        self.assertEqual(baseline,calculate({**model,'circuit_suspension_limits_kN':{'A':130,'C':' '}}))
        self.assertEqual(baseline,calculate({**model,'circuit_suspension_limits_kN':{'D':150}}))
        self.assertEqual(baseline,calculate({**model,'schema_version':4}))
        from app.project_file import MODEL_VERSION
        self.assertEqual(baseline,calculate({**model,'schema_version':MODEL_VERSION}))
        with self.assertRaisesRegex(ValueError,'更新版本'):
            calculate({**model,'schema_version':MODEL_VERSION+1})
        for ratings in ({'B':0},{'B':True},{'B':'nan'},{'B':'1e1000'},{'X':130},[130]):
            with self.subTest(ratings=ratings), self.assertRaisesRegex(ValueError,'回路.*额定载荷'):
                calculate({**model,'circuit_suspension_limits_kN':ratings})
