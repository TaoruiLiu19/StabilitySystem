"""Local HTTP interface. Binds to loopback only and serves the standalone client."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
from app.service import calculate

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / 'frontend'
EXAMPLES = sorted((ROOT / 'examples').glob('*.stab_model'))

class Handler(BaseHTTPRequestHandler):
    def send_data(self, code, data, content_type):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(data)

    def json_response(self, code, obj):
        self.send_data(code, json.dumps(obj, ensure_ascii=False, allow_nan=False).encode(), 'application/json; charset=utf-8')

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith('/docs-images/'):
            name = path.removeprefix('/docs-images/')
            image = ROOT / 'docs' / 'images' / name
            if name not in {f'fig{i:02d}_{suffix}.png' for i, suffix in enumerate(
                ('scene', 'three_points', 'stool', 'load_flow', 'tip_angle',
                 'hidden_effects', 'collapse', 'beam', 'software'), 1)} or not image.is_file():
                self.send_error(404); return
            self.send_data(200, image.read_bytes(), 'image/png')
            return
        if path == '/api/examples':
            self.json_response(200, [{'name': p.stem, 'model': json.loads(p.read_text(encoding='utf-8-sig'))} for p in EXAMPLES])
            return
        files = {'/': 'index.html', '/app.js': 'app.js', '/docs.js': 'docs.js', '/style.css': 'style.css'}
        if path not in files:
            self.send_error(404); return
        file = FRONTEND / files[path]
        self.send_data(200, file.read_bytes(), (mimetypes.guess_type(file.name)[0] or 'text/plain') + '; charset=utf-8')

    def do_POST(self):
        from backend.export import EXPORT_KINDS
        allowed = {'/api/calculate'} | {f'/api/export/{kind}' for kind in EXPORT_KINDS}
        if self.path not in allowed:
            self.send_error(404); return
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        if host not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}') or (origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}')):
            self.send_error(403); return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 100000: raise ValueError('请求大小无效')
            model = json.loads(self.rfile.read(length))
            if not isinstance(model, dict): raise ValueError('模型必须是 JSON 对象')
            if self.path == '/api/calculate':
                self.json_response(200, calculate(model))
            else:
                from backend.export import render
                kind = self.path.rsplit('/', 1)[-1]
                data = render(model, kind)
                content_type = ('application/vnd.openxmlformats-officedocument.wordprocessingml.document' if kind == 'report' else 'application/dxf' if kind == 'support_dxf' else 'image/png')
                self.send_data(200, data, content_type)
        except (ValueError, KeyError, TypeError, ArithmeticError) as e:
            self.json_response(400, {'error': str(e)})
        except Exception as e:  # 兜底：本地工具不向浏览器暴露堆栈，统一走 400 口径
            self.json_response(400, {'error': f'计算或导出失败：{type(e).__name__}: {e}'})

def serve(port=8765, open_browser=False):
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'本地工作台：http://127.0.0.1:{server.server_port}', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(f'http://127.0.0.1:{server.server_port}')
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
