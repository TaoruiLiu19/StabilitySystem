import json
import subprocess
import sys
import unittest
from unittest.mock import patch

from app import service
from app.module_api import StabilityAPI
from tests.test_stability_extensions import load


class PublicAPI(unittest.TestCase):
    def test_snapshot(self):
        api = StabilityAPI(1)
        model = load('例3-1')
        expected = json.loads(json.dumps(service.calculate(model)))
        with patch.object(service,'calculate_raw',wraps=service.calculate_raw) as run:
            self.assertTrue(api.validate_case(model)['valid'])
            result = api.calculate(model)
            self.assertEqual(result,expected)
            result['results'].clear()
            self.assertEqual(len(api.get_drawings(model)),3)
            self.assertTrue(api.export_drawing(model,'geometry')['content'].startswith('iVBOR'))
            self.assertTrue(api.export_report(model)['content'].startswith('UEs'))
            self.assertEqual(api.calculate(model),expected)
            self.assertEqual(run.call_count,1)
            api.calculate(dict(model,case_name='other'))
            api.calculate(model)
            self.assertEqual(run.call_count,3)

    def test_migration_and_report(self):
        from base64 import b64decode
        from io import BytesIO
        from docx import Document
        from app.module_version import provenance
        from app.project_file import decode_project
        api = StabilityAPI()
        original = dict(case_name='未完成',case_author='设计人',extra={'legacy':1})
        draft = api.migrate_case(original)
        self.assertEqual(draft['stability_kind'],'draft')
        self.assertEqual(decode_project(json.dumps(draft).encode()),draft)
        for key in original:
            self.assertEqual(original[key],draft[key])
        with self.assertRaises(ValueError):
            api.migrate_case(draft,'case')
        for bad in [dict(schema_version=999),dict(stability_kind='future')]:
            with self.assertRaises(ValueError):
                api.migrate_case(bad)
        case = api.migrate_case(load('例3-1'),'case')
        self.assertEqual(case['stability_kind'],'case')
        report = Document(BytesIO(b64decode(api.export_report(case)['content'])))
        self.assertEqual(report.core_properties.comments,provenance(case))
        self.assertNotEqual(provenance(case),provenance(dict(case,m1_t=1)))

    def test_process(self):
        model = load('三纵列_多路段')
        requests = [dict(action='get_models'),dict(action='bad'),
                    dict(action='get_drawings',case=model),dict(action='calculate',case=model)]
        proc = subprocess.run([sys.executable,'-I','-B','worker.py'],check=True,
                              input=''.join(json.dumps(x)+'\n' for x in requests).encode(),capture_output=True)
        rows = [json.loads(line) for line in proc.stdout.splitlines()]
        self.assertTrue(rows[0]['result']['vehicles'])
        self.assertFalse(rows[1]['ok'])
        self.assertTrue(any(d.get('section') for d in rows[2]['result']))
        self.assertEqual(rows[3]['result'],json.loads(json.dumps(service.calculate(model))))
