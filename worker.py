"""Run with python -I -B -X utf8 worker.py, one request per line."""
import json
from pathlib import Path
import sys


def main():
    root = Path(__file__).resolve().parent
    sys.path.insert(0,str(root/'engine' if (root/'engine').is_dir() else root))
    from app.module_api import StabilityAPI
    if sys.argv[1:] == ['--serve']:
        from http.server import ThreadingHTTPServer
        from backend.server import Handler
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            server.workbench = StabilityAPI()
            print(json.dumps({'url':f'http://127.0.0.1:{server.server_port}/'}),flush=True)
            server.serve_forever()
        return
    api = StabilityAPI()
    for line in sys.stdin.buffer:
        try:
            result = api.request(json.loads(line.decode('utf-8')))
            response = json.dumps(dict(ok=True,result=result),ensure_ascii=False,allow_nan=False)
        except Exception as exc:
            response = json.dumps(dict(ok=False,error=str(exc)),ensure_ascii=False)
        sys.stdout.buffer.write(response.encode('utf8')+b'\n')
        sys.stdout.buffer.flush()


if __name__ == '__main__':
    main()
