"""Capture a fixed, isolated browser session with the project's loopback handler."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
from playwright.sync_api import sync_playwright


def capture(page, folder):
    def snap(name):
        page.evaluate('document.fonts.ready.then(()=>true)')
        page.screenshot(path=str(folder/(name+'.png')), animations='disabled', caret='hide')

    page.locator('#field-case_name').wait_for()
    snap('input')
    page.click('#calculate')
    page.locator('[data-issue-key="case_name"]').first.wait_for()
    snap('error')
    page.click('#open-practice')
    page.locator('[data-practice]').filter(has_text='平板挂车').first.click()
    snap('practice')
    page.click('#practice-load')
    page.wait_for_function("!projectBusy && model.training_case?.includes('例3-1')")
    page.click('#calculate')
    page.locator('[data-result-key="ak_deg"]').first.wait_for()
    snap('result')
    page.click('#result-tab-process')
    page.locator('[data-calculation-basis]').wait_for()
    snap('process')
    page.click('#result-tab-drawings')
    page.wait_for_function("document.querySelector('#drawing-image').naturalWidth>0")
    snap('drawing')
    page.click('#zoom-in')
    assert page.evaluate('drawingScale') == 1.25


def delayed_actions(page, folder):
    # Gate real responses in the browser. Preserve all HTTP calls and their payloads.
    page.evaluate("""() => {
        const send = window.fetch;
        window.deferResponse = path => {
            const gate = new Promise(resolve => window.releaseResponse = resolve);
            window.waitingForResponse = false;
            window.fetch = async (...args) => {
                const response = await send(...args);
                if(args[0] === path) {
                    window.waitingForResponse = true;
                    await gate;
                }
                return response;
            };
        };
        deferResponse('/api/export/geometry');
    }""")
    page.click('[data-drawing="geometry"]')
    page.wait_for_function('window.waitingForResponse')
    page.click('[data-drawing="support"]')
    current = page.locator('#drawing-image').get_attribute('src')
    page.evaluate('releaseResponse()')
    page.wait_for_function('displayedDrawings.size===0')
    assert current and current == page.locator('#drawing-image').get_attribute('src')
    page.click('#back-input')
    page.click('[data-page="0"]')
    page.evaluate("deferResponse('/api/calculate-presentation')")
    page.click('#calculate')
    page.wait_for_function('window.waitingForResponse')
    page.fill('#field-case_name', '等待计算时编辑')
    page.evaluate('releaseResponse()')
    page.wait_for_function("!document.querySelector('#calculate').disabled")
    assert page.evaluate('result===null && resultModel===null && changed')
    page.evaluate("""() => {
        window.pywebview = {api:{
            save_project: () => new Promise(resolve => window.finishSave = resolve),
            open_project: async () => null,
            write_recovery: async () => null
        }};
    }""")
    page.click('#save')
    page.wait_for_function('typeof window.finishSave==="function"')
    page.fill('#field-case_name', '等待保存时编辑')
    page.evaluate("finishSave({name:'test.stab_model',path:'test.stab_model'})")
    page.wait_for_function('!projectBusy')
    assert page.evaluate("changed && model.case_name==='等待保存时编辑'")
    page.evaluate("() => {window.closeResult=null; requestProjectClose().then(v=>window.closeResult=v)}")
    page.locator('#project-unsaved').wait_for()
    page.keyboard.press('Escape')
    page.wait_for_function('window.closeResult===false')
    assert page.evaluate('changed && !projectBusy')
    page.evaluate("""() => {
        const draft={model:structuredClone(model),page:1,source_name:'draft',saved_at:new Date().toISOString()};
        displayProject(draft.model, null, draft);
    }""")
    page.locator('#field-m1_t').wait_for()
    assert page.evaluate("changed && page===1 && !projectLocation && model.case_name==='等待保存时编辑'")
    page.screenshot(path=str(folder/'recovered.png'), animations='disabled', caret='hide')


def main():
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from backend.server import Handler
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel='msedge', headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
        page.goto(f'http://127.0.0.1:{server.server_port}')
        environment = page.evaluate('({dpi:96*devicePixelRatio, width:innerWidth, height:innerHeight, font:getComputedStyle(document.body).fontFamily})')
        environment['browser'] = browser.version
        (folder/'environment.json').write_text(json.dumps(environment), encoding='utf-8')
        capture(page, folder)
        delayed_actions(page, folder)
        browser.close()
        server.shutdown()


if __name__ == '__main__':
    main()
