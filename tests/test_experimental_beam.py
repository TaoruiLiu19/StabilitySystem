import unittest
from app.core.experimental_beam import RigiditySegment, solve_piecewise_beam

class PiecewiseBeamTests(unittest.TestCase):
    def test_point_load_closed_form(self):
        # Simply supported beam, central point load P: PL³/(48 EI).
        beam=solve_piecewise_beam(6,[(3,-120)],[RigiditySegment(0,6,9000)])
        self.assertAlmostEqual(beam['left_kN'],60)
        self.assertAlmostEqual(beam['right_kN'],60)
        self.assertAlmostEqual(beam['at'](3)['moment_kNm'],180)
        self.assertAlmostEqual(beam['at'](3)['elastic_m'],-120*6**3/(48*9000))
        self.assertAlmostEqual(beam['at'](0)['elastic_m'],0)
        self.assertAlmostEqual(beam['at'](6)['elastic_m'],0)

    def test_symmetry_piecewise_and_stress_free_camber(self):
        baseline=solve_piecewise_beam(6,[(3,-120)],[RigiditySegment(0,6,9000)])
        reinforced=solve_piecewise_beam(6,[(3,-120)],[RigiditySegment(0,2,9000),RigiditySegment(2,4,18000),RigiditySegment(4,6,9000)],lambda x: .01*4*x*(6-x)/36)
        self.assertAlmostEqual(reinforced['at'](1)['elastic_m'],reinforced['at'](5)['elastic_m'])
        self.assertLess(abs(reinforced['at'](3)['elastic_m']),abs(baseline['at'](3)['elastic_m']))
        self.assertAlmostEqual(reinforced['at'](3)['total_m'],reinforced['at'](3)['elastic_m']+.01)
        self.assertAlmostEqual(reinforced['at'](3)['moment_kNm'],180)

    def test_invalid_segments_rejected(self):
        for segments in ([RigiditySegment(0,2,1),RigiditySegment(3,6,1)],[RigiditySegment(0,6,0)]):
            with self.assertRaises(ValueError): solve_piecewise_beam(6,[],segments)

class ContactTests(unittest.TestCase):
    def test_three_supports_two_symmetric_quarter_point_loads(self):
        from app.core.experimental_beam import solve_unilateral_supports
        # Independent force-method result: middle reaction 11P/8,
        # each end reaction 5P/16 for two loads P at quarter points.
        result=solve_unilateral_supports(8,[(2,-100),(6,-100)],[(0,0),(4,0),(8,0)],[RigiditySegment(0,8,12000)])
        for actual, expected in zip(result['reactions_kN'],(31.25,137.5,31.25)):
            self.assertAlmostEqual(actual,expected,places=7)

    def test_three_supports_against_classical_center_load(self):
        from app.core.experimental_beam import solve_unilateral_supports
        # Center support directly carries a center load; outer reactions vanish.
        result=solve_unilateral_supports(6,[(3,-120)],[(0,0),(3,0),(6,0)],[RigiditySegment(0,6,9000)])
        self.assertAlmostEqual(result['reactions_kN'][1],120)
        self.assertAlmostEqual(result['reactions_kN'][0],0)
        self.assertAlmostEqual(result['reactions_kN'][2],0)

    def test_lowered_center_support_separates(self):
        from app.core.experimental_beam import solve_unilateral_supports
        result=solve_unilateral_supports(6,[(3,-120)],[(0,0),(3,-1),(6,0)],[RigiditySegment(0,6,9000)])
        self.assertAlmostEqual(result['reactions_kN'][0],60)
        self.assertAlmostEqual(result['reactions_kN'][1],0)
        self.assertAlmostEqual(result['reactions_kN'][2],60)
        self.assertGreater(result['clearances_m'][1],0)
        self.assertAlmostEqual(result['displacements_m'][1],-120*6**3/(48*9000))

class CargoContactTests(unittest.TestCase):
    def test_against_existing_two_point_model_with_offset(self):
        from app.core.experimental_beam import solve_rigid_cargo_contact
        from app.core.beam import calculate_beam
        from app.core.calcstep import CalcLog
        from app.core.support import MODE_3P_FRONT
        p=dict(n=10,a_m=1.5,n1=3,n2=7,m1_t=200,mode=MODE_3P_FRONT,manual_points=None)
        model=dict(beam_front_m=2,beam_rear_m=13,beam_cargo_xg_mm=-1000,beam_e_mpa=200000,beam_i_mm4=1e10)
        b=calculate_beam(p,model,CalcLog())
        loads=[(i*1.5,v) for i,v in enumerate(b['crossbeam_loads_kN'])]
        trial=solve_rigid_cargo_contact(15,loads,1960,8.5,[(2,0),(13,0)],[RigiditySegment(0,15,2e6)])
        for actual,expected in zip(trial['bracket_forces_kN'],(b['front_force_kN'],b['rear_force_kN'])):
            self.assertAlmostEqual(actual,expected,places=6)
        curve={round(point['x'],8):point['deflection'] for point in b['curve']}
        for x,y in zip(trial['nodes_m'],trial['beam_displacements_m']):
            self.assertAlmostEqual(y*1000,curve[round(x,8)],places=6)

    def test_two_brackets_independent_statics(self):
        from app.core.experimental_beam import solve_rigid_cargo_contact
        r=solve_rigid_cargo_contact(6,[(0,60),(6,60)],120,3,[(1,0),(5,0)],[RigiditySegment(0,6,9000)])
        self.assertAlmostEqual(r['bracket_forces_kN'][0],60)
        self.assertAlmostEqual(r['bracket_forces_kN'][1],60)
        self.assertTrue(all(abs(v)<1e-9 for v in r['clearances_m']))

    def test_three_brackets_against_independent_force_method(self):
        from app.core.experimental_beam import solve_rigid_cargo_contact
        # The beam sees two equal upward loads at quarter points; reversing the
        # standard continuous-beam solution gives 5P/16, 11P/8, 5P/16.
        r=solve_rigid_cargo_contact(8,[(2,100),(6,100)],200,4,[(0,0),(4,0),(8,0)],[RigiditySegment(0,8,12000)])
        for actual,expected in zip(r['bracket_forces_kN'],(31.25,137.5,31.25)):
            self.assertAlmostEqual(actual,expected,places=6)

    def test_lowered_middle_bracket_detaches(self):
        from app.core.experimental_beam import solve_rigid_cargo_contact
        r=solve_rigid_cargo_contact(8,[(2,100),(6,100)],200,4,[(0,0),(4,1),(8,0)],[RigiditySegment(0,8,12000)])
        self.assertAlmostEqual(r['bracket_forces_kN'][1],0)
        self.assertGreater(r['clearances_m'][1],0)
        self.assertAlmostEqual(r['bracket_forces_kN'][0],100)
        self.assertAlmostEqual(r['bracket_forces_kN'][2],100)

class CompositeTests(unittest.TestCase):
    def test_equal_modulus_moment_split(self):
        from app.core.experimental_beam import partition_composite_moment
        result=partition_composite_moment(8375,[('主梁',200000,6.58e9),('加强梁',200000,5.38e9)])
        self.assertAlmostEqual(result['moments_kNm']['主梁'],8375*6.58/(6.58+5.38))
        self.assertAlmostEqual(sum(result['moments_kNm'].values()),8375)

    def test_prestress_free_camber_changes_contact_force(self):
        from app.core.experimental_beam import solve_rigid_cargo_contact
        args=(8,[(2,100),(6,100)],200,4,[(0,0),(4,0),(8,0)],[RigiditySegment(0,8,12000)])
        flat=solve_rigid_cargo_contact(*args)
        crowned=solve_rigid_cargo_contact(*args,camber=lambda x:.04*4*x*(8-x)/64)
        self.assertGreater(crowned['bracket_forces_kN'][1],flat['bracket_forces_kN'][1])
        self.assertAlmostEqual(sum(crowned['bracket_forces_kN']),200)
