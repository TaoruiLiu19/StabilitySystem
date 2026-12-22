from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from app.library import Library
from app.project_file import ProjectFile
from tests.test_stability_extensions import load


class SavedCoefficient(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_file_and_project_revision(self):
        project = ProjectFile()
        library = Library(self.root/'library')
        for k in (2, '4', None, '', 'missing'):
            with self.subTest(k=k):
                model = dict(load('例3-1'), k1=k, external_note='保留')
                if k == 'missing':
                    del model['k1']
                original = deepcopy(model)
                saved = project.save(model, self.root/'model.stab_model')
                revision = library.read(library.add('project', '历史模型', model))
                self.assertEqual(model, original)
                self.assertEqual(project.open(saved), dict(original, k1=3))
                self.assertEqual(revision['model'], dict(original, k1=3))

    def test_invalid_save_preserves_existing(self):
        target = self.root/'old.json'
        target.write_bytes(b'{}')
        for invalid in (True, [], '  ', 0.999, 'inf'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ProjectFile().save(dict(case_name='B', k1=invalid), target)
        self.assertEqual(target.read_bytes(), b'{}')

    def test_cli_conversion(self):
        src = self.root/'original.json'
        for k, code in ((2,0),(False,1)):
            data = json.dumps(dict(load('例4-1'), k1=k)).encode()
            src.write_bytes(data)
            dest = self.root/f'out-{k}.stab_model'
            p = subprocess.run([sys.executable, '-B','-X','utf8','cli.py','convert-supports',
                                src,'--reference','center','--position-unit','m','--positions',
                                '2,-2','-o',dest], cwd=Path(__file__).resolve().parents[1],capture_output=True)
            self.assertEqual(p.returncode, code)
            self.assertEqual(src.read_bytes(), data)
            if code:
                self.assertFalse(dest.exists())
            else:
                self.assertEqual(json.loads(dest.read_bytes())['k1'], 3)
