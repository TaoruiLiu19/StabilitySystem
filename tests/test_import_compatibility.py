"""Keep historical import locations bound to the actual implementation."""
import unittest


class HistoricalImports(unittest.TestCase):
    def test_service_imports(self):
        from app import service
        from app.core import calibration, collapse_contact, plane, route_loads, route_sections, suspension_rating
        import config
        self.assertIs(service.CAL, calibration)
        for module, name in [(collapse_contact, 'parse_mechanical_stops'), (plane, 'convex_hull'),
                             (route_loads, 'parse_route_loads'), (route_sections, 'parse_route_sections'),
                             (suspension_rating, 'parse_suspension_ratings')]:
            self.assertIs(getattr(service, name), getattr(module, name))
        for name in ('APP_VERSION', 'SOLVER_VERSION', 'TABLE_3_2_MU_S', 'TABLE_3_4_WIND', 'TERRAIN_DESC'):
            self.assertIs(getattr(service, name), getattr(config, name))

    def test_report_imports(self):
        from app.rendering import report, report_style, report_process, settled_trace
        from app import drawing_catalog
        for name in ('BODY_FONT','CHINESE_FONT','CONTENT_WIDTH'):
            self.assertIs(getattr(report, name), getattr(report_style, name))
        self.assertIs(report.MATH_MARKS, report_process.MATH_MARKS)
        for name in ('BEAM_DRAWINGS','DRAWINGS_BY_KIND','ROAD_DRAWING','route_section_caption'):
            self.assertIs(getattr(report, name), getattr(drawing_catalog, name))
        for name in ('settled_cases','settled_supports'):
            self.assertIs(getattr(report, name), getattr(settled_trace, name))
