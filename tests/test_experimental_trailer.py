import unittest
from app.core.experimental_beam import RigiditySegment
from app.core.experimental_trailer import solve_trial_trailer

class TrialTrailerTests(unittest.TestCase):
    def test_no_closed_axes_matches_existing_two_point_model(self):
        from app.core.beam import calculate_beam
        from app.core.calcstep import CalcLog
        from app.core.support import MODE_3P_FRONT
        p=dict(n=10,a_m=1.5,n1=3,n2=7,m1_t=200,mode=MODE_3P_FRONT,manual_points=None)
        model=dict(beam_front_m=2,beam_rear_m=13,beam_cargo_xg_mm=-1000,beam_e_mpa=200000,beam_i_mm4=1e10)
        b=calculate_beam(p,model,CalcLog())
        rows=[(('A',True),('A',True))]*3+[(('B',True),('C',True))]*7
        r=solve_trial_trailer(10,1.5,rows,1960,8.5,[(2,0),(13,0)],[RigiditySegment(0,15,2e6)])
        for actual,expected in zip(r['axle_cargo_kN'],b['axle_loads_kN']):
            self.assertAlmostEqual(actual,expected,places=7)
        for actual,expected in zip(r['contact']['bracket_forces_kN'],(b['front_force_kN'],b['rear_force_kN'])):
            self.assertAlmostEqual(actual,expected,places=7)

    def test_closed_axis_and_cargo_contact_balanced(self):
        rows=[(('A',True),('A',True)),(('A',False),('A',False)),(('B',True),('C',True)),(('B',True),('C',True))]
        r=solve_trial_trailer(4,1.5,rows,1000,3,[(0,0),(6,0)],[RigiditySegment(0,6,2000000)])
        self.assertEqual(r['axle_cargo_kN'][1],0)
        self.assertAlmostEqual(sum(r['crossbeam_loads_kN']),1000)
        self.assertAlmostEqual(sum(r['contact']['bracket_forces_kN']),1000)
        self.assertAlmostEqual(r['contact']['bracket_forces_kN'][0],500)
        self.assertAlmostEqual(r['contact']['bracket_forces_kN'][1],500)

    def test_asymmetric_axle_load_rejected(self):
        rows=[(('A',True),('A',True)),(('A',True),('A',True)),(('B',True),('C',True)),(('B',True),('C',False))]
        with self.assertRaises(ValueError):
            solve_trial_trailer(4,1.5,rows,1000,3,[(0,0),(6,0)],[RigiditySegment(0,6,2000000)])
