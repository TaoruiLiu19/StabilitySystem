"""CLI adapters that consume files without crossing the browser boundary."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class CliFileContracts(unittest.TestCase):
    def test_layout_tokens_do_not_change_non_editor_commands(self):
        root = Path(__file__).resolve().parents[1]
        with TemporaryDirectory() as tmp:
            source = Path(tmp)/'old.json'
            copy = Path(tmp)/'converted.json'
            model = dict(n=12,a_m=1.5,beam_cargo_xg_mm=0,column_count=2.0)
            source.write_text(json.dumps(model),encoding='utf8')

            def cli(*args):
                return subprocess.run([sys.executable,'-B','-X','utf8','cli.py',*args],
                                      cwd=root,capture_output=True,encoding='utf8',timeout=30)

            with self.subTest(command='compare'):
                comparison = cli('compare',source,source)
                self.assertEqual(comparison.returncode,1)
                self.assertIn('基准方案无法计算，悬架纵列数须为 2、3 或 4',comparison.stderr)
            with self.subTest(command='convert-supports'):
                result = cli('convert-supports',source,'--reference','center','--position-unit','m',
                             '--positions','1,-1','-o',copy)
                self.assertEqual(result.returncode,0,result.stderr)
                updated = json.loads(copy.read_bytes())
                self.assertEqual([updated['beam_front_m'],updated['beam_rear_m']],[8,10])
                self.assertIs(type(updated['column_count']),float)
                self.assertEqual(updated['k1'],3)
            self.assertEqual(json.loads(source.read_bytes()),model)
