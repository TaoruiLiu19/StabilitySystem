"""Input and boundary contracts shared by preflight, calculation and file adapters."""
from copy import deepcopy
import unittest

from app.service import (calculate, calculate_raw, parse_hydraulic_model, parse_model,
                         preview_hydraulic_layout, serialize_result)
from tests.test_stability_extensions import load


class InputContracts(unittest.TestCase):
    def test_numbers_and_precedence(self):
        for name, message in [('例3-1', 'm1_t: 请填写有效数字'), ('三纵列_三回路', '货物质量：请填写有效数字')]:
            model = load(name)
            for raw in ('', None, False, 'bad'):
                with self.subTest(layout=name, raw=raw), self.assertRaises(ValueError) as error:
                    parse_model(dict(model, m1_t=raw, n=0))
                self.assertEqual(str(error.exception), message)
            for bad in ('nan', 0, -1, 'inf'):
                with self.assertRaises(ValueError):
                    parse_model(dict(model, m1_t=bad))
            self.assertEqual(parse_model(dict(model, m1_t='80', eps_pct='0'))['m1_t'], 80)
            with self.assertRaisesRegex(ValueError, '储能器开关'):
                parse_model(dict(model, acc_on=1))
            self.assertNotIn('i_acc', parse_model(dict(model, acc_on=False, i_acc='bad')))

    def test_hydraulic_preview_matches_parse(self):
        model = load('三纵列_三回路')
        parsed = parse_hydraulic_model(model, 3)
        preview = preview_hydraulic_layout(model)
        eq = parsed['hydraulic_layout'].equilibrium()
        self.assertEqual([(c['group'], c['count']) for c in preview['circuits']], list(eq.counts.items()))
        for entry in (parse_model, preview_hydraulic_layout):
            with self.assertRaisesRegex(ValueError, '挂车轴数须为整数'):
                entry(dict(model, n='2.5'))

    def test_raw_and_serialized(self):
        for name in ('例3-1', '三纵列_三回路'):
            model = dict(load(name), k1=2, future_note='保留', training_case=name)
            original = deepcopy(model)
            raw = calculate_raw(model)
            self.assertIsInstance(raw, tuple)
            p, out = raw
            self.assertEqual(p['k1'], 3)
            self.assertEqual(type(out['steps']).__name__, 'CalcLog')
            self.assertIn('warns', out)
            self.assertEqual(serialize_result(out), calculate(model))
            self.assertEqual(original, model)
