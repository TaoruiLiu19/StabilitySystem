"""Capture a fixed, isolated browser session with the project's loopback handler."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
from threading import Thread
from playwright.sync_api import sync_playwright


def capture(page, folder):
    # Use a read-only probe so both revisions execute exactly the same assertions.
    page.evaluate("""() => {
        window.probe = typeof editor === 'undefined' ? {
            get model(){return model}, get result(){return result}, get resultModel(){return resultModel},
            get changed(){return changed}, get projectBusy(){return projectBusy},
            get projectLocation(){return projectLocation}, get pending(){return displayedDrawings.size}
        } : {
            get model(){return editor.model}, get result(){return editor.result}, get resultModel(){return editor.resultModel},
            get changed(){return editor.changed}, get projectBusy(){return editor.projectBusy},
            get projectLocation(){return editor.projectLocation}, get pending(){return drawingCache.pendingCount}
        };
    }""")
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
    page.wait_for_function("!probe.projectBusy && probe.model.training_case?.includes('例3-1')")
    page.click('#calculate')
    page.locator('[data-result-key="ak_deg"]').first.wait_for()
    snap('result')
    page.click('#result-tab-process')
    page.locator('[data-calculation-basis]').wait_for()
    snap('process')
    page.click('#result-tab-drawings')
    page.wait_for_function("document.querySelector('#drawing-image').naturalWidth>0")
    page.evaluate("""async () => {
        await document.querySelector('#drawing-image').decode();
        await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    }""")
    blob = page.evaluate("""async () => Array.from(new Uint8Array(await
        (await fetch(document.querySelector('#drawing-image').src)).arrayBuffer()))""")
    (folder/'support.png').write_bytes(bytes(blob))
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
    page.wait_for_function('probe.pending===0')
    assert current and current == page.locator('#drawing-image').get_attribute('src')
    page.click('#back-input')
    page.click('[data-page="0"]')
    page.evaluate("deferResponse('/api/calculate-presentation')")
    page.click('#calculate')
    page.wait_for_function('window.waitingForResponse')
    page.fill('#field-case_name', '等待计算时编辑')
    page.evaluate('releaseResponse()')
    page.wait_for_function("!document.querySelector('#calculate').disabled")
    assert page.evaluate('probe.result===null && probe.resultModel===null && probe.changed')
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
    page.wait_for_function('!probe.projectBusy')
    assert page.evaluate("probe.changed && probe.model.case_name==='等待保存时编辑'")
    page.evaluate("() => {window.closeResult=null; requestProjectClose().then(v=>window.closeResult=v)}")
    page.locator('#project-unsaved').wait_for()
    page.keyboard.press('Escape')
    page.wait_for_function('window.closeResult===false')
    assert page.evaluate('probe.changed && !probe.projectBusy')
    from app.project_recovery import ProjectRecovery
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as tmp:
        previous = ProjectRecovery(tmp)
        previous.checkpoint(page.evaluate('probe.model'), 1, 'draft')
        previous.close()
        recovery = ProjectRecovery(tmp)
        try:
            page.expose_function('readDraftList', recovery.list)
            page.expose_function('claimDraft', recovery.restore)
            if hasattr(recovery, 'preview'):
                page.expose_function('previewDraft', recovery.preview)
            page.evaluate("""() => {
                Object.assign(window.pywebview.api, {
                    list_recovery: readDraftList, preview_recovery: window.previewDraft,
                    restore_recovery: claimDraft
                });
                openProjectRecovery();
            }""")
            page.click('#recovery-restore')
            page.click('#project-unsaved button[value=discard]')
            page.wait_for_function("!probe.projectBusy && page===1 && !probe.projectLocation")
            assert recovery.list() == []
        finally:
            recovery.close()
    page.locator('#field-m1_t').wait_for()
    assert page.evaluate("probe.changed && page===1 && !probe.projectLocation && probe.model.case_name==='等待保存时编辑'")
    # A full repaint avoids cached fractional antialiasing on the sidebar after the modal closes.
    page.mouse.move(0, 0)
    page.set_viewport_size({'width':1440,'height':902})
    page.set_viewport_size({'width':1440,'height':900})
    page.wait_for_function("document.querySelector('#live-check').textContent.length>0")
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done)))")
    page.screenshot(path=str(folder/'recovered.png'), animations='disabled', caret='hide')


def check_legacy(page, folder, archive):
    """Drive the same bridge callbacks as the desktop with an isolated saved copy."""
    from app.project_file import ProjectFile
    from backend.review_archive import verify_review_archive
    review = verify_review_archive(archive)
    assert review['replay'] == 'match'
    page.evaluate("""review => {
        Object.assign(window.pywebview.api, {
            verify_review: async () => review,
            clear_project: async () => {},
            clear_recovery: async () => null,
            save_project: async data => {
                window.savedCopy = data;
                return {name:'copy.stab_model',path:'copy.stab_model'};
            }
        });
        openReviewVerify();
    }""", review)
    page.click('#review-verify-choose')
    page.locator('#review-verify-details').wait_for()
    engine = '与导出时一致' if review['same_engine'] else '与导出时不同'
    assert page.inner_text('#review-verify-engine') == engine
    assert page.inner_text('#review-verify-replay') == '结果、步骤和提示均一致'
    page.click('#review-verify-open')
    page.click('#project-unsaved button[value=discard]')
    page.wait_for_function("!probe.projectBusy && !probe.changed && !probe.projectLocation")
    assert page.evaluate("probe.model.case_name") == review['model']['case_name']
    # A historical value must survive opening, then be normalized only on explicit save.
    page.evaluate("""() => displayProject({...probe.model,k1:2,external_note:'保留'},null)""")
    assert page.evaluate('probe.model.k1') == 2
    page.click('[data-page="7"]')
    assert page.locator('#field-k1').input_value() == '3'
    assert page.locator('#field-k1').evaluate('(e)=>e.readOnly')
    page.keyboard.press('Control+s')
    page.wait_for_function('!probe.projectBusy && !!window.savedCopy')
    saved = page.evaluate('window.savedCopy')
    assert saved['k1'] == 3 and saved['external_note'] == '保留'
    assert saved['training_case'] == review['model']['training_case']
    path = folder/'copy.stab_model'
    ProjectFile().save(saved, path)
    assert ProjectFile().open(path) == saved
    page.evaluate("() => {window.pywebview=undefined}")
    page.click('#calculate')
    page.locator('[data-result-key="ak_deg"]').first.wait_for()
    with page.expect_download(timeout=60000) as event:
        page.locator('#result [data-export="report"]').first.click()
    event.value.save_as(folder/'report.docx')
    from zipfile import ZipFile
    with ZipFile(folder/'report.docx') as doc:
        assert doc.testzip() is None and 'word/document.xml' in doc.namelist()


def compare_capture(old, new):
    from PIL import Image
    for name in ('input', 'support', 'error', 'practice', 'result', 'process', 'drawing', 'recovered'):
        with Image.open(old/(name+'.png')) as a, Image.open(new/(name+'.png')) as b:
            if a.size != b.size or a.convert('RGBA').tobytes() != b.convert('RGBA').tobytes():
                raise ValueError(f'{name} 截图不同')
    assert (old/'environment.json').read_bytes() == (new/'environment.json').read_bytes()
    a, b = (json.loads((p/'copy.stab_model').read_bytes()) for p in (old, new))
    from datetime import datetime
    for model in (a, b):
        assert datetime.fromisoformat(model.pop('saved_at').replace('Z', '+00:00')).tzinfo
    assert a == b
    print('7 张截图与另存模型一致')


def main():
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from backend.server import Handler
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        browser = pw.chromium.launch(channel='msedge', headless=True, args=['--disable-gpu', '--disable-partial-raster', '--disable-lcd-text', '--disable-skia-runtime-opts'])
        page = browser.new_page(viewport={'width': 1440, 'height': 900}, device_scale_factor=1)
        page.goto(f'http://127.0.0.1:{server.server_port}')
        environment = page.evaluate('({dpi:96*devicePixelRatio, width:innerWidth, height:innerHeight, font:getComputedStyle(document.body).fontFamily})')
        environment['browser'] = browser.version
        (folder/'environment.json').write_text(json.dumps(environment), encoding='utf-8')
        try:
            capture(page, folder)
            delayed_actions(page, folder)
            if len(sys.argv) > 3:
                check_legacy(page, folder, Path(sys.argv[3]))
            if len(sys.argv) > 4:
                compare_capture(Path(sys.argv[4]), folder)
        finally:
            browser.close()
            server.shutdown()


if __name__ == '__main__':
    main()
