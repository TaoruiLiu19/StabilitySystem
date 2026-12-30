"""Desktop shell for the local calculation service and TypeScript interface."""
import sys
import threading
from http.server import ThreadingHTTPServer
from backend.server import Handler
from app.desktop_projects import DesktopProjects

def self_test():
    """Exercise exports and replay from the installed resources without opening a window."""
    import json
    from pathlib import Path
    from tempfile import TemporaryDirectory
    from backend.export import render
    from backend.review_archive import verify_review_archive
    from backend.server import EXAMPLES
    from app.service import calculate
    from config import K1

    models = [json.loads(path.read_text(encoding='utf-8-sig')) for path in EXAMPLES]
    for model in models:
        if calculate(model)['results']['calculation_basis']['parameters']['k1'] != K1:
            return 1
    with TemporaryDirectory() as tmp:
        archive = Path(tmp) / 'review.zip'
        archive.write_bytes(render(next(m for m in models if m.get('beam_enabled')), 'review_zip'))
        check = verify_review_archive(archive)
        return 0 if check['same_engine'] and check['replay'] == 'match' else 1


def main():
    if sys.argv[1:] == ['--self-test']:
        return self_test()
    try:
        import webview
    except ImportError:
        print('缺少桌面窗口依赖，请先运行：python -m pip install -r requirements-desktop.txt', file=sys.stderr)
        return 1
    from app.module_api import StabilityAPI
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.workbench = StabilityAPI()
    thread = threading.Thread(target=server.serve_forever, daemon=True, name='local-api')
    thread.start()
    try:
        webview.settings['ALLOW_DOWNLOADS'] = True
        webview.settings['ALLOW_FILE_URLS'] = False
        origin = f'http://127.0.0.1:{server.server_port}'
        dialogs = getattr(webview,'FileDialog',None)
        api = DesktopProjects(origin,dialogs.OPEN if dialogs else webview.OPEN_DIALOG,
                             dialogs.SAVE if dialogs else webview.SAVE_DIALOG)
        window = webview.create_window('稳行 · 大件运输稳定性工作台', origin+'/', js_api=api,
                                       width=1440,height=900,min_size=(900,650),maximized=True,text_select=True)
        api._attach(window)
        try:
            webview.start(gui='edgechromium')
        finally:
            api._release_recovery()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    return 0

if __name__ == '__main__':
    sys.exit(main())
