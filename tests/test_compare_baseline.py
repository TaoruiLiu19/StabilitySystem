"""Negative controls only operate on a copy of an actual solver response."""
from copy import deepcopy
import json
import unittest

from tools.compare_baseline import ROOT, differences, run


class BaselineTests(unittest.TestCase):
    def test_shutdown_error_does_not_hide_last_difference(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.compare_baseline import compare

        def process(angle, code=0):
            def execute(*args, **kwargs):
                row = {'output':{'results':{'ak_deg':angle}}, 'cli':{'exit':0}, 'http':{'status':200}}
                lines = [json.dumps([key,row]) for key in json.loads(kwargs['input'])]
                return SimpleNamespace(stdout='\n'.join(lines), stderr='shutdown', returncode=code)
            return execute
        calls = iter((process(2), process(2), process(3,1)))
        with patch('tools.compare_baseline.subprocess.run', side_effect=lambda *a,**kw:next(calls)(*a,**kw)):
            report = compare(ROOT, ROOT, '例3-1', 'simulated')
        paths = {row['path'] for row in report['differences']}
        self.assertIn('$.output.results.ak_deg', paths)
        self.assertIn('$.worker_error', paths)
        self.assertTrue(any(row['model']=='candidate' for row in report['differences']))

    def test_detect_corruption(self):
        model = json.loads(next((ROOT/'examples').glob('例3-1*')).read_text(encoding='utf-8-sig'))
        original = run(ROOT, {'test': model})['test']['output']
        modified = deepcopy(original)
        modified['results']['lateral_ok'] = not original['results']['lateral_ok']
        del modified['warnings']
        steps = modified['steps']
        steps[0], steps[1] = steps[1], steps[0]
        paths = [path for path, _, _ in differences(original, modified)]
        self.assertIn('$.results.lateral_ok', paths)
        self.assertIn('$.warnings', paths)
        for index in (0, 1):
            self.assertTrue(any(p.startswith(f'$.steps[{index}].') for p in paths))

    def test_exact_types_and_paths(self):
        self.assertEqual(list(differences({'x': 1, 'y': 2}, {'y': 2, 'x': 1})), [])
        for a, b in [(1, True), (3, 3.), (-0., 0.), (None, ''), ([], [1]), ({}, {'a': None})]:
            self.assertTrue(list(differences(a, b)))
