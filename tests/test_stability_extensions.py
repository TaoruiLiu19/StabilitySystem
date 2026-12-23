"""Tests for calibrated curves, strict lateral grading, staggered columns and twin trailers."""
import json
import math
from pathlib import Path
import unittest

from app.service import calculate

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / 'examples'


def load(name):
    path = next(EXAMPLES.glob('*' + name + '*.stab_model'))
    return json.loads(path.read_text(encoding='utf-8-sig'))


def state_base():
    return {
        'format': 'wenxing-stability-model', 'schema_version': 6,
        'm1_t': 80, 'm2_t': 20, 'd_m': 1.5, 'hg_m': 2, 'H2_m': 1, 'H0_m': 0.5,
        'n': 4, 'a_m': 1.5, 'xg_mm': 0, 'yg_mm': 0,
        'q_tyre': 4, 'Kp_mm_per_kN': 1.25, 'tyre_rated_kN': 45, 'acc_on': False,
        'suspension_limit_kN': 130, 'eps_pct': 10, 'k1': 3, 'k2': 1, 'kc': 1.15,
        'beta1_mode': '严格口径', 'eval_boundary': '原书口径',
        'tan_gamma_pct': 3, 'tan_alpha_pct': 3,
        'cargo_L': 12, 'cargo_W': 6, 'cargo_H': 4, 'shape': '矩形（箱体、变压器等）',
        'wind_level': 6, 'terrain': 'B',
    }


class GradingRegressionTests(unittest.TestCase):
    def test_strict_steps_follow_both_branches(self):
        for name, expected in [('例3-1', 3.29), ('措施后', 2.24), ('例4-1', 4.27)]:
            with self.subTest(name=name):
                output = calculate(dict(load(name), beta1_mode='严格口径'))
                r = output['results']
                self.assertAlmostEqual(r['ak_deg'], expected, delta=.005)
                for index in (1, 2):
                    step, = [s for s in output['steps'] if s['title'].endswith(f'横坡角 αk{index}')]
                    self.assertEqual(step['value'], round(r[f'ak{index}_deg'], 2))
                    self.assertIn('严格口径', step['note'])
                combined, = [s for s in output['steps'] if s['title'] == '挂车允许横坡角 αk']
                self.assertEqual(combined['value'], expected)
                if r['lateral_overload_valid']:
                    self.assertEqual(combined['substituted'], f"min({r['ak1_deg']:.2f}, {r['ak2_deg']:.2f})")
                self.assertIn(f"{r['beta1_deg']:.6f}", next(s['substituted'] for s in output['steps']
                              if s['title'].endswith('横坡角 αk1')))

    def test_accumulator_two_equilibria_cannot_pass(self):
        initial = dict(load('例3-3初算'), beta1_mode='严格口径')
        old = calculate(dict(initial, k1=2))['results']
        output = calculate(dict(initial, k1=3))
        r = output['results']
        self.assertEqual(old['ak1_deg'], r['ak1_deg'])
        check = r['strict_state']['checks']['overturn']
        self.assertAlmostEqual(check['target_deg'], (r['psi1_deg'] - r['beta0_deg'])/3 + r['beta0_deg'])
        self.assertAlmostEqual(r['ak1_deg']+r['beta1_deg']+r['beta2_deg']+r['beta0_deg'], check['target_deg'])
        self.assertGreater(check['difference_deg'], .2)
        self.assertIn('多个平衡解', ' '.join(output['warnings']))
        self.assertLess(r['ak_deg'], 0)
        self.assertFalse(r['lateral_ok'])
        self.assertEqual(r['assessment']['state'], '不满足')
        self.assertIsNone(r['actual_psi_deg'])
        self.assertIn('负支反力', r['actual_lateral']['state'])

    def test_ambiguous_positive_limit_is_rejected(self):
        from app.core.lateral import strict_allowable
        # At alpha=.1 both .1 and .2 solve psi = alpha + beta(psi).
        def beta(angle):
            return (0.0 if angle < .15 else .1, 0.0)
        with self.assertRaisesRegex(ValueError, '多个平衡解'):
            strict_allowable(.2, 1, math.atan, beta, 0)

    def test_limits_and_flags_are_checked_for_both_layouts(self):
        from app.service import parse_model
        initial = load('例3-3初算')
        explicit = load('练习_三纵列_三回路')
        for key in ('p0_MPa', 'V0_L', 'D_mm', 'hyd_c', 'hyd_lambda', 'i_acc'):
            explicit[key] = initial[key]
        for model in (initial, explicit):
            for key, values in {'q_tyre': [3.8, .5, 0, True], 'i_acc': ['1.1', .5, 0],
                                'acc_on': ['false', 0, None], 'wind_level': ['6.2级', 200],
                                'k1': [.999], 'k2': [0], 'kc': [0], 'eps_pct': [-1]}.items():
                for bad in values:
                    with self.subTest(key=key, bad=bad, layout=model.get('column_count')):
                        with self.assertRaises(ValueError):
                            parse_model({**model, 'acc_on': True, key: bad})
            p = parse_model(dict(model, q_tyre='4.0', i_acc='2', acc_on=True, eps_pct=0))
            self.assertEqual((p['q_tyre'], p['i_acc']), (4, 2))

    def test_legacy_defaults_and_measured_curves_are_traceable(self):
        from config import SOLVER_VERSION
        model = load('练习_三纵列_三回路')
        for key in ('k1', 'acc_on', 'beta1_mode', 'Kp_mm_per_kN'):
            model.pop(key, None)
        basis = calculate(dict(model, tyre_curve='0:0,50:80'))['results']['calculation_basis']
        self.assertEqual(basis['solver_version'], SOLVER_VERSION)
        self.assertEqual(basis['parameters']['k1'], 3)
        self.assertTrue({'k1', 'acc_on', 'beta1_mode'} <= set(basis['defaults']))
        self.assertEqual(basis['curves']['Kp_mm_per_kN'], 'tyre_curve')
        self.assertNotIn('Kp_mm_per_kN', basis['parameters'])
        old = calculate(dict(model, k1=2))['results']['calculation_basis']
        self.assertEqual(old['parameters']['k1'], 3)
        self.assertEqual(old['original_k1'], 2)
        self.assertNotIn('k1', old['defaults'])


    def test_fixed_coefficient_and_comparison(self):
        from app.comparison import compare_models
        from app.service import parse_model
        from app.core.stability import StabilitySolver
        for name in ('例3-1', '练习_三纵列_三回路'):
            model = load(name)
            model.pop('k1', None)
            self.assertEqual(parse_model(model)['k1'], 3)
            legacy = dict(model, k1=2)
            out = calculate(legacy)
            self.assertEqual(legacy['k1'], 2)
            self.assertIn('原模型 k1=2', ' '.join(out['warnings']))
            current = calculate(dict(model, k1=3))['results']
            for key in ('ak_deg', 'assessment'):
                self.assertEqual(out['results'][key], current[key])
            diff = compare_models({'baseline':legacy, 'current':model})
            keys = {row['key'] for group in diff['groups'] for row in group['rows']}
            self.assertTrue({'k1', 'allowable_cross'} <= keys)
            self.assertIn('k1', ' '.join(diff['notices']))
        self.assertEqual(StabilitySolver(dict(parse_model(load('例3-1')), k1=2)).p['k1'], 3)

    def test_exact_limit_roundtrip(self):
        model = dict(load('例3-1'), beta1_mode='严格口径')
        limit = 100*math.tan(math.radians(calculate(model)['results']['ak_deg']))
        self.assertEqual([calculate(dict(model, tan_alpha_pct=limit+d))['results']['lateral_ok']
                          for d in (-1e-5, 0, 1e-5)], [True, True, False])

    def test_mirrored_circuits(self):
        model = load('练习_三纵列_三回路')
        for mode in ('严格口径', '原书口径'):
            for eps in (0, 20):
                def mirror(sign):
                    return calculate(dict(model, yg_mm=250*sign, tan_alpha_pct=10*sign, eps_pct=eps,
                                          beta1_mode=mode, suspension_limit_kN=250))['results']['stability']
                right, left = mirror(1), mirror(-1)
                self.assertAlmostEqual(right['ak_deg'], left['ak_deg'])
                self.assertEqual(right['lateral_ok'], left['lateral_ok'])
                self.assertEqual([g['branches']['overturn']['critical_circuit'] for g in (right, left)], ['B','C'])
                for g, sign in ((right, 1), (left, -1)):
                    a = g['actual']
                    self.assertEqual(a['beta0_deg'], sign*g['beta0_deg'])
                    self.assertAlmostEqual(a['psi_deg'], a['deck_tilt_deg'] + a['beta0_deg'])
                for x, y in zip('ABC', 'ACB'):
                    self.assertAlmostEqual(right['actual']['reactions_kN'][x], left['actual']['reactions_kN'][y])
                if not eps and mode == '严格口径':
                    self.assertAlmostEqual(right['ak_deg'], 4.231894, places=5)

    def test_directional_ratings_and_zero_slope(self):
        model = dict(load('练习_三纵列_三回路'), beta1_mode='严格口径', eps_pct=0)
        def solve(slope, b, c):
            return calculate(dict(model, tan_alpha_pct=slope,
                                  circuit_suspension_limits_kN={'B':b,'C':c}))['results']['stability']
        pos, neg, zero = solve(2,125,180), solve(-2,125,180), solve(0,125,180)
        self.assertNotAlmostEqual(pos['ak_deg'], neg['ak_deg'])
        self.assertAlmostEqual(pos['ak_deg'], solve(-2,180,125)['ak_deg'])
        self.assertEqual(zero['ak_deg'], min(pos['ak_deg'], neg['ak_deg']))
        for name in ('四回路与支承高差', '横向拼车'):
            for slope, key in [(-2, '左'), (2, '右')]:
                g = calculate(dict(load(name), tan_alpha_pct=slope))['results']['stability']
                self.assertEqual(g['direction'], key)
                self.assertEqual(g['ak_deg'], g['directional_limits'][key]['ak_deg'])

    def test_negative_reaction_never_uses_limit_loads(self):
        model = dict(load('练习_三纵列_三回路'), beta1_mode='严格口径', eps_pct=0,
                     yg_mm=-750, tan_alpha_pct=-5, suspension_limit_kN=300)
        r = calculate(model)['results']
        self.assertIn('负支反力', r['actual_lateral']['state'])
        self.assertFalse(r['lateral_ok'])
        self.assertIsNone(r['actual_psi_deg'])
        self.assertEqual(r['low_side']['loaded_circuits'], [])
        self.assertIsNone(r['low_side']['heaviest_circuit'])
        for step in calculate(model)['steps']:
            if step['title']=='低侧与承载较大回路判定':
                self.assertNotIn('None', step['substituted'])
        lateral = next(row for row in r['assessment']['rows'] if row['key']=='lateral')
        self.assertEqual((lateral['state'], r['assessment']['state']), ('不满足', '不满足'))

    def test_actual_solve_failure_blocks_pass_inside_limit(self):
        from unittest.mock import patch
        for name in ('例3-1','练习_三纵列_三回路'):
            model = dict(load(name), tan_alpha_pct=0, beta1_mode='原书口径')
            self.assertTrue(calculate(model)['results']['lateral_ok'])
            with patch('app.core.lateral.solve_actual_state', side_effect=ValueError('未收敛')):
                r = calculate(model)['results']
            self.assertFalse(r['lateral_ok'])
            self.assertEqual(r['assessment']['state'], '不满足')


class CalibrationTests(unittest.TestCase):
    def test_tyre_curve_changes_beta1_and_allowable_slope(self):
        model = load('例3-3措施后')
        base = calculate(model)['results']
        measured = calculate({**model, 'beta1_mode': '原书口径',
                              'tyre_curve': '0:0,50:90'})['results']
        self.assertGreater(measured['beta1_deg'], base['beta1_deg'] + 0.5)
        self.assertLess(measured['ak_deg'], base['ak_deg'] - 0.5)
        self.assertTrue(measured['calibration']['tyre_curve'])
        self.assertIn('实测', measured['beta_calibration_note'])

    def test_accumulator_and_pressure_curves_change_beta2(self):
        model = load('例3-3初算')
        base = calculate(model)['results']
        measured = calculate({**model, 'beta1_mode': '原书口径',
                              'hydraulic_pressure_curve': '0:0,100:10,220:30',
                              'accumulator_pv_curve': '0:1.2,3:1.0,10:0.4,30:0.15',
                              'tyre_curve': '0:0,20:26,50:70'})['results']
        self.assertTrue(measured['calibration']['hydraulic_pressure_curve'])
        self.assertTrue(measured['calibration']['accumulator_pv_curve'])
        self.assertNotAlmostEqual(measured['beta2_deg'], base['beta2_deg'], places=2)
        self.assertNotAlmostEqual(measured['beta1_deg'], base['beta1_deg'], places=2)
        self.assertNotAlmostEqual(measured['ak_deg'], base['ak_deg'], places=2)

    def test_curve_can_replace_scalar_slope(self):
        model = load('例3-3措施后')
        model.pop('Kp_mm_per_kN')
        result = calculate({**model, 'tyre_curve': '0:0,50:80', 'beta1_mode': '原书口径'})['results']
        self.assertTrue(result['calibration']['tyre_curve'])
        self.assertGreater(result['beta1_deg'], 2.0)
        without = dict(model, beta1_mode='原书口径')
        with self.assertRaisesRegex(ValueError, 'Kp_mm_per_kN'):
            calculate(without)

    def test_invalid_curve_is_rejected_with_actionable_label(self):
        model = load('例3-3措施后')
        for key, text, pattern in (
            ('tyre_curve', '0:0,abc:10', '轮胎负荷—下沉曲线'),
            ('hydraulic_pressure_curve', '0:0', '悬架荷载—油压曲线'),
            ('accumulator_pv_curve', '3:1.0,3:0.4', '储能器 p-V 曲线'),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, pattern):
                calculate({**model, key: text})

    def test_actual_psi_matches_given_slope_plus_beta_terms(self):
        model = load('例3-3措施后')
        for mode in ('原书口径', '严格口径'):
            r = calculate({**model, 'beta1_mode': mode})['results']
            actual = r['actual_lateral']
            self.assertTrue(actual['state'].startswith('已'))
            self.assertAlmostEqual(
                actual['psi_deg'],
                actual['alpha_deg'] + actual['beta1_deg'] + actual['beta2_deg'] + r['beta0_deg'],
                places=7)
            self.assertAlmostEqual(actual['deck_tilt_deg'],
                                   actual['alpha_deg'] + actual['beta1_deg'] + actual['beta2_deg'],
                                   places=7)
            self.assertAlmostEqual(r['actual_psi_deg'], actual['psi_deg'], places=9)


class StaggeredColumnTests(unittest.TestCase):
    def staggered_model(self):
        return {
            **state_base(),
            'column_count': '3纵列', 'explicit_layout': True, 'circuit_count': '3回路',
            'column_gaps_m': '1.8,1.8',
            'suspension_grid': ['AAA', 'AAA', 'BBC', 'BCC'],
        }

    def test_staggered_middle_column_enters_lateral_grading(self):
        model = self.staggered_model()
        out = calculate(model)
        r = out['results']
        h = r['hydraulic']
        g = h['stability']
        self.assertIsNotNone(g)
        points = {c['group']: (c['x_m'], c['y_m'], c['count']) for c in h['circuits']}
        self.assertEqual(points['A'][2], 6)
        self.assertEqual(points['B'][2], 3)
        self.assertEqual(points['C'][2], 3)
        self.assertAlmostEqual(points['B'][1], -1.2, places=6)
        self.assertAlmostEqual(points['C'][1], 1.2, places=6)
        # Effective left/right resultant points and equivalent track.
        self.assertEqual(g['side']['method'], '两侧回路合力点')
        self.assertAlmostEqual(g['side']['b_eff_mm'], 2400.0, places=6)
        self.assertEqual(g['side']['left_label'], 'B 回路（左侧）')
        self.assertEqual(g['side']['right_label'], 'C 回路（右侧）')
        for key in ('ak_deg', 'ak1_deg', 'ak2_deg', 'psik_deg', 'beta1_deg', 'beta2_deg', 'beta0_deg'):
            self.assertTrue(math.isfinite(g[key]), key)
        self.assertEqual(g['mode'], '严格口径')
        self.assertEqual(g['level'], r['level'])
        self.assertEqual(r['lateral_ok'], g['lateral_ok'])
        actual = g['actual']
        self.assertAlmostEqual(actual['psi_deg'],
                               actual['alpha_deg'] + actual['beta1_deg'] + actual['beta2_deg'] + g['beta0_deg'],
                               places=7)
        # Low side and heavier circuit are explicit.
        low = g['low_side']
        self.assertIn('右侧', low['slope_low_side'])
        self.assertEqual(low['heaviest_circuit'], 'A')
        self.assertIn('承载最大回路', '承载最大回路 '+low['heaviest_circuit'])
        self.assertTrue(any('三纵列交叉编点' in w for w in out['warnings']))
        # Explicit layouts default to the strict mode when the field is omitted.
        omitted = {k: v for k, v in model.items() if k != 'beta1_mode'}
        default_mode = calculate(omitted)['results']['hydraulic']['stability']
        self.assertEqual(default_mode['mode'], '严格口径')
        # Switching back to the book mode changes alpha_k but keeps the factored psi_k identity.
        orig = calculate({**model, 'beta1_mode': '原书口径'})['results']['hydraulic']['stability']
        self.assertAlmostEqual(orig['psik_deg'], g['psik_deg'], places=7)
        self.assertNotAlmostEqual(orig['ak_deg'], g['ak_deg'], places=2)

    def test_collinear_resultants_give_actionable_middle_column_hint(self):
        model = {**self.staggered_model(), 'n': 2,
                 'suspension_grid': ['ABC', 'ABC']}
        with self.assertRaisesRegex(ValueError, '共线或重合') as ctx:
            calculate(model)
        message = str(ctx.exception)
        self.assertIn('中间列', message)
        self.assertIn('A(', message)
        self.assertIn('B(', message)


class TwinTrailerTests(unittest.TestCase):
    def setUp(self):
        self.twin = load('练习_横向拼车_两台两纵列六回路')

    def test_six_circuits_and_lateral_grading_output(self):
        out = calculate(self.twin)
        r = out['results']
        h = r['hydraulic']
        self.assertTrue(h['twinned'])
        self.assertEqual([c['group'] for c in h['circuits']], list('ABCDEF'))
        self.assertEqual(h['columns'], 4)
        self.assertAlmostEqual(h['circuits'][0]['y_m'], -1.2, places=6)
        self.assertAlmostEqual(h['circuits'][5]['y_m'], 2.1, places=6)
        g = h['stability']
        self.assertTrue(g['twin']['enabled'])
        self.assertEqual(g['twin']['traction_kN'], 12.0)
        self.assertAlmostEqual(g['side']['b_eff_mm'], 2400.0, places=6)
        for key in ('ak_deg', 'ak1_deg', 'ak2_deg', 'psik_deg', 'beta1_deg', 'beta2_deg', 'actual_psi_deg'):
            self.assertTrue(math.isfinite(g[key]), key)
        self.assertTrue(any('六回路' in w for w in out['warnings']))
        self.assertTrue(any('未计入轮胎变形' in w for w in out['warnings']))
        self.assertTrue(any('牵引连接力' in w for w in out['warnings']))
        self.assertTrue(any('阀组互联' in w or '机械限位' in w for w in out['warnings']))
        states = {c['group']: c['state'] for c in h['failure_cases']}
        self.assertEqual(set(states), set('ABCDEF'))
        self.assertEqual(states['A'], '剩余回路超载')
        self.assertIsNotNone(h['twin_response'])
        self.assertTrue(math.isfinite(h['twin_response']['route']['relative_roll_deg']))
        self.assertEqual(h['twin_response']['route']['deck_height_mm'], 0.0)

    def test_coupling_stiffness_and_deck_height_change_load_share(self):
        base = calculate(self.twin)['results']['hydraulic']['circuits']
        softer = calculate({**self.twin, 'twin_coupling_roll_kNm_per_deg': 1000})['results']['hydraulic']['circuits']
        self.assertNotAlmostEqual(softer[1]['level_kN'], base[1]['level_kN'], places=2)
        tilted = calculate({**self.twin, 'twin_deck_height_mm': 5})['results']['hydraulic']
        self.assertEqual(tilted['twin_coupling']['height_offset_mm'], 5.0)
        self.assertNotAlmostEqual(tilted['circuits'][0]['level_kN'], base[0]['level_kN'], places=2)

    def test_valve_interconnect_equal_pressure(self):
        model = {**self.twin, 'hydraulic_interconnects': 'A-D;B-E'}
        out = calculate(model)
        r = out['results']
        h = r['hydraulic']
        self.assertEqual(h['pressure_groups'], ['A-D', 'B-E', 'C', 'F'])
        self.assertFalse(h['twinned'])  # cross-trailer interconnect reduces to merged pressure groups
        per = {c['group']: c['level_kN'] / c['count'] for c in h['circuits']}
        self.assertAlmostEqual(per['A'], per['D'], places=8)
        self.assertAlmostEqual(per['B'], per['E'], places=8)
        self.assertTrue(any('跨车互联' in w for w in out['warnings']))
        # Same-trailer interconnect keeps the twin (two-body) model active.
        same = calculate({**self.twin, 'hydraulic_interconnects': 'B-C'})['results']['hydraulic']
        self.assertTrue(same['twinned'])
        self.assertEqual(same['pressure_groups'], ['A', 'B-C', 'D', 'E', 'F'])
        per_same = {c['group']: c['level_kN'] / c['count'] for c in same['circuits']}
        self.assertAlmostEqual(per_same['B'], per_same['C'], places=8)

    def test_measurement_sequence_snapshot_paths(self):
        # Pressure-loss sequence remains a deterministic list of single-circuit cases.
        h = calculate(self.twin)['results']['hydraulic']
        self.assertEqual(len(h['failure_cases']), 6)
        self.assertTrue(all(set(case['per_suspension_kN']) <= set('ABCDEF') for case in h['failure_cases']))
        from app.measurements import measure
        template = measure({'model': self.twin})['template']
        self.assertIn('实际车体横倾角ψ实际', template)
        self.assertIn('失压序列 A回路失压后', template)

    def test_collapse_rejected_or_skipped_gracefully_for_six_circuits(self):
        model = {**self.twin,
                 'collapse_enabled': True, 'collapse_gap_mm': 100,
                 'collapse_stop_limit_kN': 500, 'collapse_stop_stiffness_kN_mm': 10}
        out = calculate(model)
        h = out['results']['hydraulic']
        self.assertEqual(h['collapse'], [])
        self.assertTrue(any('六回路拼车暂不支持机械限位' in w for w in out['warnings']))
        self.assertEqual(out['results']['assessment']['state'], '不满足')


if __name__ == '__main__':
    unittest.main()
