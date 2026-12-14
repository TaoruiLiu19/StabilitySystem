"""Desktop shell for the local calculation service and TypeScript interface."""
import sys
import threading
from http.server import ThreadingHTTPServer
from backend.server import Handler
from app.desktop_projects import DesktopProjects

def main():
    try:
        import webview
    except ImportError:
        print('缺少桌面窗口依赖，请先运行：python -m pip install -r requirements-desktop.txt', file=sys.stderr)
        return 1
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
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
