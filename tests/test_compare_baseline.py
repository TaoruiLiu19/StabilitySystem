"""Negative controls only operate on a copy of an actual solver response."""
from copy import deepcopy
import json
import unittest

from tools.compare_baseline import ROOT, differences, run


class BaselineTests(unittest.TestCase):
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
