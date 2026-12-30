"""Local HTTP interface. Binds to loopback only and serves the standalone client."""
import json
import mimetypes
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from config import K1
from app.comparison import compare_models
from app.paths import resource_root
from app.route_table import parse_route_table, route_table_template
from app.assessment_presentation import calculate_with_presentation
from app.service import calculate, check_beam_input, check_manual_layout, preview_hydraulic_layout
from app.training import read_lessons

ROOT = resource_root()
PACKAGED = ROOT.name=='engine' and (ROOT/'REVISION').is_file()
FRONTEND = ROOT.parent/'ui' if PACKAGED else ROOT/'frontend'
DATA = ROOT.parent/'data' if PACKAGED else ROOT
EXAMPLE_DIR = DATA/'examples'
EXAMPLES = sorted(EXAMPLE_DIR.glob('*.stab_model'))
MAX_REQUEST_BYTES = 100000
# Unicode decimal digits are contiguous runs of 0..9. Share the runtime's
# repertoire with WebView2, whose Unicode version can differ from Python's.
DECIMAL_ZEROS = ','.join(str(i) for i in range(128, 0x110000)
                         if unicodedata.decimal(chr(i), None) == 0).encode('ascii')

class Handler(BaseHTTPRequestHandler):
    def send_data(self, code, data, content_type):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        try:
            self.end_headers()
            self.wfile.write(data)
        except ConnectionError:
            # The desktop window can close while a preview is being written.
            self.close_connection = True

    def json_response(self, code, obj):
        self.send_data(code, json.dumps(obj, ensure_ascii=False, allow_nan=False).encode(), 'application/json; charset=utf-8')

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith('/docs-images/'):
            name = path.removeprefix('/docs-images/')
            image = DATA / 'docs' / 'images' / name
            if name not in {f'fig{i:02d}_{suffix}.png' for i, suffix in enumerate(
                ('scene', 'three_points', 'stool', 'load_flow', 'tip_angle',
                 'hidden_effects', 'collapse', 'beam', 'software'), 1)} or not image.is_file():
                self.send_error(404); return
            self.send_data(200, image.read_bytes(), 'image/png')
            return
        if path == '/api/examples':
            try:
                lessons = read_lessons(EXAMPLE_DIR)
                examples = [{'name':p.stem, 'model':json.loads(p.read_text(encoding='utf-8-sig')),
                             'lesson':lessons.get(p.stem)} for p in EXAMPLES]
            except (OSError, ValueError):
                self.json_response(503, {'error':'练习案例无法读取，请检查项目文件是否齐全。'})
                return
            self.json_response(200, examples)
            return
        if path == '/api/route-table-template':
            self.send_data(200, route_table_template(), 'text/csv; charset=utf-8')
            return
        files = {'/': 'index.html', '/app.js': 'app.js', '/docs.js': 'docs.js', '/style.css': 'style.css'}
        if path in ('/stability-panel.js','/embedded.css'):
            files[path] = path[1:]
        if path not in files:
            self.send_error(404); return
        file = FRONTEND / files[path]
        data = file.read_bytes()
        if path == '/':
            if parse_qs(urlparse(self.path).query).get('embedded')==['1']:
                data = data.replace(b'</head>',b'<link rel="stylesheet" href="/embedded.css"></head>')
            data = data.replace(b'__K1__', f'{K1:g}'.encode('ascii'))
            data = data.replace(b'__DECIMAL_ZEROS__', DECIMAL_ZEROS)
        self.send_data(200, data, (mimetypes.guess_type(file.name)[0] or 'text/plain') + '; charset=utf-8')

    def do_POST(self):
        from app.core.beam import convert_support_coordinates
        from app.measurements import measure
        from backend.export import CAD_EXPORT_KINDS, EXPORT_KINDS
        target = urlparse(self.path)
        calculations = {'/api/measure':measure, '/api/calculate': calculate,
                        '/api/calculate-presentation': calculate_with_presentation, '/api/layout-preview': preview_hydraulic_layout,
                        '/api/manual-layout-check': check_manual_layout, '/api/beam-input-check': check_beam_input,
                        '/api/beam-support-conversion': convert_support_coordinates, '/api/compare': compare_models}
        api = getattr(self.server,'workbench',None)
        if api is not None:
            from app.assessment_presentation import present
            calculations['/api/calculate'] = api.calculate
            calculations['/api/calculate-presentation'] = lambda case: present(api.calculate(case))
        allowed = calculations.keys() | {'/api/route-table','/api/read-project'} | {f'/api/export/{kind}' for kind in EXPORT_KINDS}
        if target.path not in allowed:
            self.send_error(404); return
        host = self.headers.get('Host', '')
        origin = self.headers.get('Origin')
        if host not in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}') or (origin and origin not in (f'http://127.0.0.1:{self.server.server_port}', f'http://localhost:{self.server.server_port}')):
            self.send_error(403); return
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if target.path == '/api/route-table':
                if target.query:
                    raise ValueError('勘测表导入地址无效')
                if not 0 < length <= MAX_REQUEST_BYTES:
                    raise ValueError(f'请选择有内容且不超过 {MAX_REQUEST_BYTES//1000} KB 的 CSV')
                table = parse_route_table(self.rfile.read(length))
                self.json_response(200, {**table,'max_model_bytes':MAX_REQUEST_BYTES})
                return
            limit = 2*MAX_REQUEST_BYTES+80 if target.path in ('/api/compare','/api/measure') else MAX_REQUEST_BYTES
            if not 0 < length <= limit: raise ValueError('请求大小无效')
            if target.path == '/api/read-project':
                from app.project_file import editor_model, decode_project
                if target.query:
                    raise ValueError('模型导入地址无效')
                opened = decode_project(self.rfile.read(length))
                opened = editor_model(opened)
                self.json_response(200, opened)
                return
            model = json.loads(self.rfile.read(length))
            if not isinstance(model, dict): raise ValueError('模型必须是 JSON 对象')
            query = parse_qs(target.query, keep_blank_values=True, strict_parsing=True) if target.query else {}
            if set(query) - {'circuit', 'section'} or any(len(values)!=1 for values in query.values()):
                raise ValueError('图纸筛选参数无效')
            circuit = query['circuit'][0] if 'circuit' in query else None
            section_text = query.get('section', [None])[0]
            if section_text is not None and not section_text.isdecimal():
                raise ValueError('请选择从 1 开始的路段序号')
            section = int(section_text) if section_text is not None else None
            if target.path in calculations:
                if query:
                    raise ValueError('筛选参数仅用于图纸导出')
                self.json_response(200, calculations[target.path](model))
            else:
                from backend.export import render
                kind = target.path.rsplit('/', 1)[-1]
                data = (api.render if api else render)(model, kind, circuit=circuit, section=section)
                content_type = {'report':'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                                'route_csv':'text/csv; charset=utf-8','beam_csv':'text/csv; charset=utf-8',
                                'settled_csv':'text/csv; charset=utf-8','axle_csv':'text/csv; charset=utf-8',
                                'review_zip':'application/zip'}.get(kind)
                if content_type is None:
                    content_type = 'application/dxf' if kind in CAD_EXPORT_KINDS else 'image/png'
                self.send_data(200, data, content_type)
        except (ValueError, KeyError, TypeError, ArithmeticError) as e:
            self.json_response(400, {'error': str(e)})
        except Exception as e:  # 兜底：本地工具不向浏览器暴露堆栈，统一走 400 口径
            self.json_response(400, {'error': f'计算或导出失败：{type(e).__name__}: {e}'})

def serve(port=8765, open_browser=False):
    from app.module_api import StabilityAPI
    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.workbench = StabilityAPI()
    print(f'本地工作台：http://127.0.0.1:{server.server_port}', flush=True)
    if open_browser:
        import webbrowser
        webbrowser.open(f'http://127.0.0.1:{server.server_port}')
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
