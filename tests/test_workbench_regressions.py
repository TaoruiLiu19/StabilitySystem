"""Cross-module regression tests for the December audit."""
import csv
import io
import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from app.comparison import compare_models
from app.core.stability import StabilitySolver
from app.library import Library
from app.measurements import measure
from app.service import calculate, check_manual_layout, parse_model
from tools.verify_observations import beam_records, trailer_records


def example(name):
    path = next((Path(__file__).resolve().parents[1]/'examples').glob('*'+name+'*.stab_model'))
    return json.loads(path.read_text(encoding='utf-8-sig'))


def result(model):
    return calculate(model)['results']


class StandardChecks(unittest.TestCase):
    def setUp(self):
        self.a = example('例3-1')
        self.b = example('初算')
        self.c = example('措施后')

    def test_signed_support_distances_and_reactions(self):
        for x,reason in [(3500,'范围外'),(3001,'范围外'),(3000,'边界'),(-6000,'边界'),(-6001,'范围外')]:
            with self.subTest(x=x),self.assertRaisesRegex(ValueError,reason):
                result(dict(self.a,m1_t=95,xg_mm=x))
        r = result(dict(self.a,m1_t=95,xg_mm=2999))
        self.assertAlmostEqual(r['initial_reactions_kN']['A'],135*9.8/9000)
        self.assertEqual(r['critical_edge'],'BC')
        self.assertAlmostEqual(r['minimum_angle_deg'],math.degrees(math.atan(1/r['H_mm'])),places=9)
        self.assertAlmostEqual(sum(r['initial_reactions_kN'].values()),1323.)
        self.assertFalse(r['longitudinal_ok'])

    def test_both_sides_of_cross_slope_boundary(self):
        for m in self.b,self.c:
            for slope in (-5,5):
                self.assertFalse(result(dict(m,tan_alpha_pct=slope))['lateral_ok'])
            self.assertEqual(result(dict(m,tan_alpha_pct=-5))['Fw_allow_kN'],result(m)['Fw_allow_kN'])
        limit = 100*math.tan(math.radians(result(self.c)['ak_deg']))
        for direction in (-1,1):
            for delta in (-1e-6,1e-6):
                self.assertEqual(result(dict(self.c,tan_alpha_pct=direction*(limit+delta)))['lateral_ok'],delta<0)

    def test_strict_matches_independent_fixed_point(self):
        # Overload branch with k2 = 1: total equivalent tilt equals critical psi.
        m = dict(self.c,Nmax_kN=300,beta1_mode='严格口径')
        out = calculate(m)
        r = out['results']
        self.assertEqual(r['main_mode'],'悬架超载')
        self.assertAlmostEqual(r['ak_deg']+r['beta1_deg']+r['beta2_deg']+r['beta0_deg'],
                               r['psi2_deg'],places=8)
        # With k2 > 1 the allowable tilt is factored but beta1/beta2 are evaluated
        # at the allowable state, not at the overturning/critical reaction.
        k2 = 1.5
        r2 = result(dict(m,k2=k2))
        total2 = r2['ak_deg']+r2['beta1_deg']+r2['beta2_deg']+r2['beta0_deg']
        self.assertAlmostEqual(total2,(r2['psi2_deg']-r2['beta0_deg'])/k2+r2['beta0_deg'],places=8)
        self.assertNotAlmostEqual(r2['ak_deg'],r2['ak1_deg'],places=4)
        self.assertAlmostEqual(r2['psik_deg'],r2['ak_deg']+r2['beta1_deg']+r2['beta2_deg'],places=8)
        state = r2['strict_state']
        self.assertLess(state['residual_deg'],1e-9)
        self.assertEqual(state['branch'],'悬架超载')
        # Independent check of the allowable-state transverse moment balance.
        reactions = state['reactions_kN']
        self.assertAlmostEqual(sum(reactions.values()),2352.0,places=6)
        self.assertAlmostEqual((reactions['C']-reactions['B'])*.89,
            2352*3.33*math.tan(math.radians(r2['psik_deg']+r2['beta0_deg']))+r2['Fw_kN']*3.89,places=6)
        step = next(s for s in out['steps'] if s['sid']=='3-31')
        self.assertAlmostEqual(sum(map(float,step['substituted'].split(' + '))),step['value'],delta=2e-6)

    def test_strict_rejects_nonconvergence(self):
        from app.core import lateral as LAT
        seq=[({}, 0.01, 0.0, 0.0, 1, 0.0), ({}, -0.01, 0.0, 0.0, 1, 0.0)]*250
        with patch.object(LAT,'solve_actual_state',side_effect=seq):
            with self.assertRaisesRegex(ValueError,'未收敛'):
                result(dict(self.a,beta1_mode='严格口径'))

    def test_mirrored_c_loss_and_first_contact(self):
        for mode,axle in [(self.a['mode'],1),(self.b['mode'],12)]:
            m = dict(self.a,mode=mode,hg_m=3.2)
            r = result(m)
            grid = ['BC']*8+['AA']*4
            if axle==12:
                grid.reverse()
            h = result(dict(m,explicit_layout=True,suspension_grid=grid,column_gaps_m='1.78',
                         suspension_limit_kN=180,collapse_enabled=True,collapse_gap_mm=220))['hydraulic']
            c = next(row for row in h['collapse'] if row['group']=='C')
            self.assertEqual(r['collapse_axle'],axle)
            self.assertAlmostEqual(r['theta_deg'],c['angle_deg'])
            self.assertAlmostEqual(r['Hp_mm'],1000*c['height_range_m']['max_m'])
            self.assertEqual(c['state'],'限位承载待核')

    def test_manual_preflight_equals_calculation(self):
        m = dict(self.a,manual=True,mp_xA=6000,mp_yA=0,mp_xB=-3000,mp_xC=-3000,mp_yB=-890,mp_yC=890)
        for fn in check_manual_layout,result:
            with self.assertRaisesRegex(ValueError,'前后方向'):
                fn(m)
        self.assertEqual(result(dict(m,mode=self.b['mode']))['level'],'Ⅰ1')

    def test_wind_failure_reaches_report_and_comparison(self):
        from backend.export import render
        from docx import Document
        m = dict(self.a,m1_t=100,xg_mm=1000,tan_alpha_pct=7,wind_level='12级')
        r = result(m)
        self.assertFalse(r['wind_ok'])
        self.assertEqual(r['level'],'Ⅰ2')
        self.assertEqual(r['assessment']['state'],'不满足')
        self.assertIn('侧风校核',r['assessment']['failed'])
        doc = Document(io.BytesIO(render(m,'report')))
        self.assertNotIn('按常规运输组织即可',''.join(p.text for p in doc.paragraphs))
        self.assertIn('综合校核 · 不合格',[p.text for p in doc.paragraphs])
        from app.assessment_presentation import assessment_for_display
        display = assessment_for_display(r)
        self.assertEqual(display['rating'], '不合格')
        self.assertTrue(display['pending'])
        word = '\n'.join(p.text for p in doc.paragraphs)
        self.assertIn('整改 · 侧风校核', word)
        self.assertIn('核定 · 偏心侧风口径', word)
        self.assertIn('复核侧风合力、作用高度', word)
        self.assertNotRegex(word, '教材|原程序')
        table = {row.cells[0].text:row.cells[2].text for row in doc.tables[0].rows}
        for row in display['rows']:
            self.assertEqual(table[row['label']],row['rating'])
        fields = {row['key']:row for group in compare_models(dict(baseline=self.a,current=m))['groups'] for row in group['rows']}
        self.assertEqual(fields['wind_check']['current'],'不满足')
        self.assertEqual(fields['verdict']['current'],'不满足')

    def test_longitudinal_braking_and_eccentricity(self):
        r = result(self.a)
        expected = math.degrees(math.atan(3/(r['H_mm']/1000)-r['Fj_kN']/2156))/3
        self.assertAlmostEqual(r['downhill_deg'],expected)
        self.assertTrue(r['longitudinal_ok'])
        self.assertFalse(result(dict(self.a,tan_gamma_pct=-25))['longitudinal_ok'])
        for x in (-300,300):
            m = dict(self.a,xg_mm=x)
            r = result(m)
            self.assertAlmostEqual(r['Rc1_kN'],2156*(6+x/1000)/9)
            self.assertEqual(r['Fw_allow_kN'],min(r['wind_textbook_kN'],r['wind_balance_kN']))

    def test_disabled_accumulator_and_numeric_types(self):
        m = dict(self.a)
        for k in 'p0_MPa V0_L D_mm hyd_c hyd_lambda i_acc'.split():
            m.pop(k)
        self.assertEqual(result(m),result(self.a))
        with self.assertRaises(ValueError):
            result(dict(m,acc_on=True))
        for m in [dict(self.a,m1_t=True),dict(self.a,a_m=True),dict(self.a,k1=.2),
                  dict(example('三纵列_三回路'),m2_t=True),dict(example('例4-1'),beam_e_mpa=True)]:
            with self.assertRaises(ValueError):
                result(m)


class WorkflowChecks(unittest.TestCase):
    def test_peak_transition_and_scope(self):
        m = dict(example('坡面侧风'),suspension_limit_kN=160)
        n = dict(m,route_wind_kN=65)
        comparison = compare_models(dict(baseline=m,current=n))
        rows = {r['key']:r for group in comparison['groups'] for r in group['rows']}
        self.assertEqual(rows['verdict']['baseline'],'满足')
        self.assertEqual(rows['road_check']['current'],'不满足')
        self.assertAlmostEqual(rows['road_force']['current'],161.77323,places=4)
        self.assertIn('C 回路',rows['road_force']['current_note'])
        self.assertLess(rows['road_reserve']['current'],0)
        self.assertTrue(comparison['notices'])
        self.assertEqual(result(dict(m,route_adhesion=''))['assessment']['state'],'待核')
        self.assertEqual(result(example('分位置机械限位'))['assessment']['state'],'不满足')
        self.assertIn('车架 · 弹性变形',result(example('预拱与加载'))['assessment']['failed'])

    def test_professional_ratings_and_targeted_actions(self):
        from app.assessment_presentation import calculate_with_presentation
        good = dict(example('坡面侧风'),suspension_limit_kN=160)
        for model, rating, key, phrase in (
            (good, '合格', None, None),
            (dict(good,route_adhesion=''), '待核定', 'adhesion', '补录'),
            (dict(good,route_wind_kN=65), '不合格', 'road', '悬架数及额定载荷'),
            (example('预拱与加载'), '不合格', 'beam_deflection', '纵梁刚度'),
        ):
            with self.subTest(key=key):
                raw = result(model)
                shown = calculate_with_presentation(model)['results']
                a = shown['assessment']
                self.assertEqual(a['state'], raw['assessment']['state'])
                self.assertEqual(a['rating'], rating)
                self.assertEqual([(r['key'],r['state']) for r in a['rows']],
                                 [(r['key'],r['state']) for r in raw['assessment']['rows']])
                self.assertTrue(all(bool(r['action']) == (r['state'] in ('不满足','待核')) for r in a['rows']))
                if key:
                    self.assertIn(phrase, next(r['action'] for r in a['rows'] if r['key']==key))
                self.assertNotIn('rating', raw['assessment'])

    def test_version_isolation_and_vehicle_whitelist(self):
        with tempfile.TemporaryDirectory() as folder:
            lib = Library(folder)
            model = example('多路段')
            project = lib.add('project','原版',model)
            vehicle = lib.add('vehicle','三纵列',model)
            model['m1_t'] = 333
            other = Library(folder)
            self.assertEqual(other.read(project)['model']['m1_t'],80)
            preset = other.read(vehicle)
            self.assertTrue(preset['training'])
            for key in ['m1_t','case_name','xg_mm','route_sections','route_adhesion','case_author']:
                self.assertNotIn(key,preset['model'])
            self.assertEqual(preset['model']['suspension_grid'],model['suspension_grid'])
            other.remove(vehicle)
            records = lib.list()['records']
            self.assertEqual([r['id'] for r in records if r.get('vehicle_source') != 'legacy_reference'], [project])
            self.assertEqual(sum(r.get('vehicle_source') == 'legacy_reference' for r in records), 7)
            with self.assertRaises(ValueError):
                lib.add('vehicle','未填',{})

    def test_measured_data_requires_matching_source_units_and_model(self):
        m = example('三纵列_三回路')
        rows = list(csv.reader(io.StringIO(measure(dict(model=m))['template'])))
        self.assertTrue(any('仅货物' in row[1] for row in rows))
        self.assertTrue(any('水平车货合计' in row[1] for row in rows))
        def check(model):
            data = io.StringIO()
            csv.writer(data).writerows(rows)
            return measure(dict(model=model,table=data.getvalue()))
        rows[1][3] = '0'
        with self.assertRaises(ValueError):
            check(m)
        rows[1][4] = '模拟值'
        self.assertIsNone(check(m)['checks'][0]['relative_pct'])
        with self.assertRaises(ValueError):
            check(dict(m,xg_mm=100))
        rows[1][2]='kg'
        with self.assertRaises(ValueError):
            check(m)

    def test_public_data_and_independent_beam_solution(self):
        for _,ref,predicted in trailer_records():
            self.assertAlmostEqual(ref,predicted)
        observations = list(beam_records())
        self.assertEqual(len(observations),12)
        for count,force,measured,predicted in observations:
            reference = force*1000**3/(48*201000*312.5)
            self.assertAlmostEqual(predicted,reference*(1.375 if count==2 else 1.))
        # Regression on observed error, not a design tolerance.
        self.assertAlmostEqual(max(abs(p-m) for _,_,m,p in observations),.07567164,delta=1e-6)
