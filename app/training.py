"""Practice descriptions and reference values for the bundled models."""
import json
import math


def read_lessons(example_dir):
    catalog = json.loads((example_dir / 'lessons.json').read_text(encoding='utf-8'))
    if not isinstance(catalog, dict):
        raise ValueError('练习案例目录格式有误')
    return catalog


def verify_lesson(lesson, results):
    """Check the pre-load verdict and the displayed reference numbers."""
    if lesson['preview']['state'] != results['assessment']['state']:
        raise ValueError('练习综合判定已变化，请复核载入前的说明')
    for check in lesson['checks']:
        actual = results
        try:
            for key in check['path']:
                actual = actual[key]
        except (KeyError, IndexError, TypeError):
            raise ValueError(f"练习结果缺少「{check['label']}」") from None
        expected = check['value']
        if type(expected) in (int, float):
            resolution = 10**-check['digits']
            matches = type(actual) in (int, float) and math.isclose(
                actual * check.get('factor', 1), expected, rel_tol=0, abs_tol=resolution/2+1e-10)
        else:
            matches = type(actual) is type(expected) and actual == expected
        if not matches:
            raise ValueError(f"练习对照值已变化，请复核「{check['label']}」")
