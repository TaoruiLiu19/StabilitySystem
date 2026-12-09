import unittest
from app.core.beam import calculate_beam
from app.core.calcstep import CalcLog
from app.core.support import MODE_3P_FRONT, MODE_3P_REAR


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

    def test_reject_invalid_geometry(self):
        for changes in ({'beam_front_m': -1}, {'beam_rear_m': 4},
                        {'beam_cargo_xg_mm': 2000}, {'beam_e_mpa': 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                calculate_beam(self.p, {**self.model, **changes}, CalcLog())
        self.p['manual_points'] = {'xA': 1}
        with self.assertRaises(ValueError):
            calculate_beam(self.p, self.model, CalcLog())
