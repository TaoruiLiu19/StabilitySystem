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
