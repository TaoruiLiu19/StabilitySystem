import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import compare_baseline as cb
from tests.test_stability_extensions import load


class DifferentialContracts(unittest.TestCase):
    def test_native_types_and_real_adapters(self):
        rows = cb.run(cb.ROOT, {'valid': load('例4-1'), 'invalid':dict(load('例3-1'), k1=False)})
        valid, invalid = rows['valid'], rows['invalid']
        self.assertIn('raw', valid)
        self.assertIn('CalcLog', json.dumps(valid['raw']))
        self.assertIn('tuple', json.dumps(valid['native']))
        self.assertNotEqual(cb.native((1,)), cb.native([1]))
        self.assertNotEqual(cb.native({1:'a'}), cb.native({'1':'a'}))
        self.assertEqual(valid['cli']['exit'], 0)
        self.assertEqual(valid['http']['status'], 200)
        self.assertEqual(valid['cli']['body'], valid['output'])
        self.assertEqual(valid['http']['body'], valid['output'])
        self.assertEqual(invalid['cli']['exit'], 1)
        self.assertEqual(invalid['http']['status'], 400)
        self.assertIn('k1', invalid['cli']['stderr'])
        self.assertIn('k1', invalid['http']['body']['error'])

    def test_worker_crash_reports_case_and_real_code(self):
        with patch.object(cb.subprocess, 'run', return_value=CompletedProcess([], 7, '', 'failure')):
            rows = cb.run(cb.ROOT, {'bad':{}})
        self.assertEqual(rows['bad']['worker_error']['exit'], 7)
        self.assertIn('failure', rows['bad']['worker_error']['message'])

    def test_candidate_import_failure_produces_differences(self):
        with TemporaryDirectory() as folder:
            report = cb.compare(cb.ROOT, Path(folder), '例3-1', cb.BASE)
        self.assertTrue(any('worker_error' in diff['path'] and '例3-1' in diff['model']
                            for diff in report['differences']))
