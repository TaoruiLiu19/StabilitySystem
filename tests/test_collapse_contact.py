import math
import unittest

from app.core.collapse_contact import analyse_circuit_loss, parse_mechanical_stops
from app.core.hydraulic_layout import HydraulicLayout, ThreeCircuitEquilibrium


class MechanicalContactTests(unittest.TestCase):
    def setUp(self):
        self.eq = ThreeCircuitEquilibrium({'A':(0.,2.),'B':(-2.,0.),'C':(2.,0.)},
                                          {'A':2,'B':2,'C':2})

    @staticmethod
    def stop(x, y, gap, column=1):
        return {'x_m':x,'y_m':y,'gap_mm':gap,'group':'A','axle':1,'column':column}

    def solve(self, stops, cg=(0.,.5), height=2., grade=(0.,0.), stop_limit=50., tyre_limit=80.):
        config = {'limit_kN':stop_limit,'stops':stops}
        return analyse_circuit_loss(config,self.eq,cg,height,grade,100.,tyre_limit)[0]

    def test_level_vertical_cross_section_and_static_reactions(self):
        case = self.solve([self.stop(0.,2.,200)])
        cosine = math.sqrt(.99)
        projection = .5*cosine + .2
        limiting_height = (2-.5)*cosine/.1
        self.assertAlmostEqual(case['angle_deg'],math.degrees(math.asin(.1)))
        self.assertAlmostEqual(case['projection_m'][1],projection)
        self.assertAlmostEqual(case['height_range_m']['max_m'],limiting_height)
        stop_load = 100.*projection/(2*cosine)
        self.assertAlmostEqual(case['stop_kN'],stop_load)
        self.assertAlmostEqual(case['per_suspension_kN']['C'],(100-stop_load)/4)
        self.assertEqual(case['state'],'静力条件满足')
        beyond = self.solve([self.stop(0.,2.,200)],height=limiting_height+1)
        self.assertEqual(beyond['state'],'失稳倾向')
        self.assertLess(beyond['margin_m'],0.)

    def test_two_axis_slope_and_first_contact_order(self):
        stops = [self.stop(0.,2.,100), self.stop(.5,1.,60,2), self.stop(0.,-1.,0,3)]
        case = self.solve(stops,cg=(.25,.5),grade=(.05,.10))
        sine,cosine=.05,math.sqrt(1-.05**2)
        rotated_z = 2*cosine-.5*sine
        expected_x = .25+.05*rotated_z
        expected_y = .5*cosine+2*sine+.10*rotated_z
        self.assertEqual([p['column'] for p in case['contacts']],[1])
        self.assertAlmostEqual(case['angle_deg'],math.degrees(math.asin(.05)))
        self.assertAlmostEqual(case['projection_m'][0],expected_x)
        self.assertAlmostEqual(case['projection_m'][1],expected_y)

    def test_mirror_preserves_angles_and_reactions(self):
        config = {'limit_kN':50.,'stops':[self.stop(.5,2.,100)]}
        original = analyse_circuit_loss(config,self.eq,(.25,.5),2.,(.05,.1),100.,80.)[0]
        reflected_eq = ThreeCircuitEquilibrium(
            {group:(x,-y) for group,(x,y) in self.eq.points.items()}, self.eq.counts)
        config['stops'] = [self.stop(.5,-2.,100)]
        mirrored = analyse_circuit_loss(config,reflected_eq,(.25,-.5),2.,(.05,-.1),100.,80.)[0]
        self.assertAlmostEqual(original['angle_deg'],mirrored['angle_deg'])
        self.assertAlmostEqual(original['projection_m'][1],-mirrored['projection_m'][1])
        self.assertAlmostEqual(original['stop_kN'],mirrored['stop_kN'])
        self.assertAlmostEqual(original['margin_m'],mirrored['margin_m'])

    def test_unknown_downstream_stop_leaves_contact_tentative(self):
        config = {'limit_kN':50., 'stops':[self.stop(0.,2.,100)], 'unknown':[self.stop(1.,2.,0,2)]}
        case = analyse_circuit_loss(config,self.eq,(0.,.5),2.,(0.,0.),100.,80.)[0]
        self.assertEqual(case['state'],'限位数据不完整')
        self.assertEqual(case['unknown_stops'][0]['column'],2)
        self.assertIn('angle_deg',case)
        self.assertNotIn('stop_kN',case)

    def test_simultaneous_contact_and_stop_capacity(self):
        both = self.solve([self.stop(-1.,2.,200),self.stop(1.,2.,200,2)])
        self.assertEqual(len(both['support_m']),4)
        self.assertEqual(len(both['contacts']),2)
        self.assertIn('反力待核',both['state'])
        self.assertNotIn('stop_kN',both)
        case = self.solve([self.stop(0.,2.,200)],stop_limit=10.)
        self.assertEqual(case['state'],'机械限位超载')
        case = self.solve([self.stop(0.,2.,200)],tyre_limit=10.)
        self.assertEqual(case['state'],'剩余回路超载')
        case = self.solve([self.stop(0.,2.,200)],stop_limit=None)
        self.assertEqual(case['state'],'限位承载待核')

    def test_input_and_unsupported_preconditions(self):
        absent = self.solve([self.stop(0.,2.,3000)])
        self.assertEqual(absent['state'],'未找到可达限位')
        outside = self.solve([self.stop(0.,2.,200)],cg=(0.,-1.))
        self.assertIn('原工况',outside['state'])
        layout = HydraulicLayout((1.,-1.),(-1.,1.),('A-','BC'))
        with self.assertRaisesRegex(ValueError,'至少填写'):
            parse_mechanical_stops({'collapse_enabled':True},layout)
        result = parse_mechanical_stops(
            {'collapse_enabled':True,'collapse_gap_mm':120,
             'collapse_stop_grid': [[0,15],['-',None]]},layout,
        )
        self.assertEqual([(s['group'],s['gap_mm']) for s in result['stops']],[('A',0),('C',120)])
