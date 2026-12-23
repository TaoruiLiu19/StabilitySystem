"""Exercise annotated solver boundaries using actual parsed values."""
import inspect
import json
from pathlib import Path
from typing import get_args, get_origin, get_type_hints
import unittest

from app.core.model_input import ModelInput, SolverParameters, GradingParameters, GRADING_DEFAULTS, ACCUMULATOR_FIELDS
from app.core.hydraulic_layout import HydraulicLayout, ThreeCircuitEquilibrium, FourCircuitEquilibrium, MultiCircuitEquilibrium
from app.service import parse_model


class SolverTypes(unittest.TestCase):
    def test_raw_and_parsed_fields(self):
        models = [json.loads(path.read_text(encoding='utf-8-sig')) for path in
                  (Path(__file__).resolve().parents[1]/'examples').glob('*.stab_model')]
        keys = set().union(*(m.keys() for m in models))
        self.assertFalse(keys - get_type_hints(ModelInput).keys())
        inputs = get_type_hints(ModelInput)
        hints = get_type_hints(SolverParameters)
        for m in models:
            for key, value in m.items():
                hint = inputs[key]
                self.assertIsInstance(value, hint if get_origin(hint) not in (list, tuple, dict) else get_origin(hint), key)
            p = parse_model(dict(m, k1=2))
            self.assertFalse(p.keys() - hints.keys())
            self.assertFalse(SolverParameters.__required_keys__ - p.keys())
            for key, value in p.items():
                hint = hints[key]
                if type(None) in get_args(hint):
                    if value is None:
                        continue
                    hint = get_args(hint)[0]
                self.assertIsInstance(value, get_origin(hint) or hint, key)

    def test_grading_contract(self):
        keys = {*GRADING_DEFAULTS, *ACCUMULATOR_FIELDS, 'original_k1'}
        self.assertFalse(keys - get_type_hints(GradingParameters).keys())
        self.assertFalse(set(ACCUMULATOR_FIELDS) & GradingParameters.__required_keys__)

    def test_equilibrium_variants(self):
        variants = set(get_args(get_type_hints(HydraulicLayout.equilibrium)['return']))
        self.assertEqual(variants, {ThreeCircuitEquilibrium, FourCircuitEquilibrium, MultiCircuitEquilibrium})
        for eq in variants:
            normal = inspect.signature(eq.shares).parameters['normal']
            self.assertIs(normal.default, None if eq is ThreeCircuitEquilibrium else inspect.Parameter.empty)
        self.assertTrue(hasattr(ThreeCircuitEquilibrium, 'loss_distances'))
        self.assertIn('last_state', get_type_hints(MultiCircuitEquilibrium))
