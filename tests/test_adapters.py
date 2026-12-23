"""Exercise public adapters with a single unchanged historical input."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from app.service import calculate
from backend.server import Handler
from tests.test_stability_extensions import load


class AdapterTests(unittest.TestCase):
    def test_same_snapshot(self):
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, TemporaryDirectory() as folder:
            Thread(target=server.serve_forever, daemon=True).start()
            try:
                for name in ('例3-1', '三纵列_三回路'):
                    model = dict(load(name), k1=2)
                    data = json.dumps(model).encode()
                    path = Path(folder)/'old.json'
                    path.write_bytes(data)
                    out = path.with_name('calculated.json')
                    subprocess.run([sys.executable, '-B', '-X', 'utf8', 'cli.py', 'calculate', path, '-o', out],
                                   cwd=Path(__file__).resolve().parents[1], check=True)
                    expected = json.loads(json.dumps(calculate(model)))
                    self.assertEqual(json.loads(out.read_bytes()), expected)
                    self.assertEqual(data, path.read_bytes())
                    conn = HTTPConnection('127.0.0.1', server.server_port, timeout=15)
                    try:
                        conn.request('POST', '/api/calculate', data)
                        response = conn.getresponse()
                        self.assertEqual(response.status, 200)
                        self.assertEqual(json.loads(response.read()), expected)
                    finally:
                        conn.close()
            finally:
                server.shutdown()

    def test_engine_covers_flat_solver_files(self):
        from backend.review_archive import ROOT, _engine_digest, _json_bytes
        from hashlib import sha256
        paths = [ROOT/'config.py', ROOT/'app/service.py', *sorted((ROOT/'app/core').rglob('*.py'))]
        files = {path.relative_to(ROOT).as_posix(): sha256(path.read_text(encoding='utf-8-sig').encode()).hexdigest()
                 for path in paths}
        self.assertEqual(_engine_digest(), sha256(_json_bytes(files)).hexdigest())
