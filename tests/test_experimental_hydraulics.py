import unittest
from app.core.experimental_hydraulics import solve_three_circuits

class CircuitTests(unittest.TestCase):
    def test_closed_axis_force_and_moment_balance(self):
        # Four axle locations; second axle is closed on both sides.
        suspensions=[]
        for i,x in enumerate((2.25,.75,-.75,-2.25)):
            for y in (-.9,.9):
                suspensions.append((x,y,'A' if i<2 else ('B' if y<0 else 'C'),i!=1))
        r=solve_three_circuits(suspensions,1000)
        self.assertEqual(r['active_counts'],{'A':2,'B':2,'C':2})
        self.assertAlmostEqual(r['circuit_kN']['A'],400)
        self.assertAlmostEqual(r['circuit_kN']['B'],300)
        self.assertAlmostEqual(r['circuit_kN']['C'],300)
        self.assertAlmostEqual(sum(r['circuit_kN'].values()),1000)
        self.assertAlmostEqual(sum(r['circuit_kN'][k]*r['centroids_m'][k][0] for k in 'ABC'),0)

    def test_closed_circuit_and_negative_reaction_rejected(self):
        points=[(1,-1,'A',True),(1,1,'A',True),(-1,-1,'B',True),(-1,1,'C',True)]
        with self.assertRaises(ValueError): solve_three_circuits(points,100,3)
        points[-1]=(-1,1,'C',False)
        with self.assertRaises(ValueError): solve_three_circuits(points,100)
