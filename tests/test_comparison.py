import json
from pathlib import Path
import unittest

from app.comparison import compare_models


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def example(name):
    return json.loads((EXAMPLES / f'{name}.stab_model').read_text(encoding='utf-8-sig'))


def rows(result):
    return {row['key']:row for group in result['groups'] for row in group['rows']}


class ComparisonTests(unittest.TestCase):
    def test_textbook_plan_change_uses_unrounded_angles_and_retains_road_check(self):
        baseline = example('例3-3初算_一点在前_储能器开启')
        current = example('例3-3措施后_两点在前_关闭储能器')
        result = compare_models({'baseline':baseline,'current':current})
        data = rows(result)
        self.assertEqual(result['notices'],[])
        self.assertEqual((data['arrangement']['baseline'],data['arrangement']['current']),
                         ('一点在前两点在后','两点在前一点在后'))
        self.assertEqual((data['accumulator']['baseline'],data['accumulator']['current']),('开启','关闭'))
        # k1=3 (old-system [n]); textbook prints -0.7 and 2.56 for k1=2.
        angle = data['allowable_cross']
        self.assertAlmostEqual(angle['baseline'],-1.4408,delta=.02)
        self.assertAlmostEqual(angle['current'],1.039,delta=.02)
        self.assertAlmostEqual(angle['delta'],2.48,delta=.02)
        self.assertEqual((data['cross_check']['baseline'],data['cross_check']['current']),('不满足','不满足'))
        self.assertIsNone(data['cross_check']['delta'])

    def test_different_road_inputs_and_solver_settings_do_not_show_misleading_deltas(self):
        model = example('练习_三纵列_多路段工况对比')
        baseline = compare_models({'baseline':model,'current':model})
        self.assertEqual(rows(baseline)['route_margin']['delta'],0.)
        smaller_scope = {**model,'route_sections':model['route_sections'][:1]}
        result = compare_models({'baseline':model,'current':smaller_scope})
        data = rows(result)
        self.assertTrue(any('路段输入不同' in message for message in result['notices']))
        self.assertIsNotNone(data['route_margin']['current'])
        self.assertIn(model['route_sections'][0]['name'], data['route_margin']['current_note'])
        self.assertIsNone(data['route_margin']['delta'])

        model = example('例3-3措施后_两点在前_关闭储能器')
        result = compare_models({'baseline':model,'current':{**model,'beta1_mode':'严格口径'}})
        data = rows(result)
        self.assertTrue(any('计算口径不同' in notice for notice in result['notices']))
        self.assertIsNotNone(data['allowable_cross']['current'])
        self.assertIsNone(data['allowable_cross']['delta'])

    def test_no_suspension_load_is_reported_outside_the_support_footprint(self):
        baseline = example('练习_四纵列_停用第二轴线')
        current = {**baseline,'tan_alpha_pct':300}
        data = rows(compare_models({'baseline':baseline,'current':current}))
        self.assertGreater(data['peak_suspension']['baseline'],0)
        self.assertEqual(data['slope_state']['current'],'支承范围外')
        self.assertIsNone(data['peak_suspension']['current'])
        self.assertIsNone(data['peak_suspension']['delta'])
        self.assertAlmostEqual(data['positive']['baseline'],392.)
        with self.assertRaisesRegex(ValueError,'基准方案无法计算'):
            compare_models({'baseline':{'schema_version':100},'current':current})
