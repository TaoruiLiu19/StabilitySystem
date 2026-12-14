"""Responsive layout smoke test against the local app, using Playwright and Edge."""
from pathlib import Path
import sys
import threading
from http.server import ThreadingHTTPServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.server import Handler
from playwright.sync_api import sync_playwright


def capture(page):
    output = ROOT/'preview'/'布局验收'
    output.mkdir(exist_ok=True)
    page.set_default_timeout(8000)
    def resize(w,h):
        page.set_viewport_size({'width':w,'height':h})
    def shot(name):
        page.wait_for_timeout(180)
        page.screenshot(path=output/(name+'.png'))
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth"),name+' 横向溢出'
        assert page.evaluate("document.querySelector('#input-page').hidden || document.querySelector('#form').clientHeight>=220"),name+' 表单空间不足'
        print(name,page.evaluate("[innerWidth,innerHeight,document.documentElement.scrollWidth,document.querySelector('#form').scrollHeight,document.querySelector('#form').clientHeight]"),flush=True)
    def lesson(name):
        page.click('#open-practice')
        page.locator('#practice-list button').filter(has_text=name).first.click()
        page.click('#practice-load')
        page.wait_for_selector('#practice-notice:not([hidden])')
    resize(1440,900)
    shot('project')
    lesson('平板挂车 · 两点在前')
    page.click('[data-page="2"]')
    shot('trailer')
    resize(900,650)
    shot('small')
    assert page.locator('#form').evaluate('el=>el.scrollHeight<=el.clientHeight+1'), '挂车基本字段超过视口'
    page.click('#guide-toggle')
    page.click('[data-guide-field="n"]')
    assert page.locator('#field-n').evaluate('el=>el===document.activeElement')
    assert not page.locator('#guide-panel').is_visible()
    page.click('#toggle-view')
    shot('groups')
    page.click('[data-page="3"]')
    assert page.locator('#group-3').evaluate('el=>el.getBoundingClientRect().top<innerHeight')
    assert page.locator('#form.overview').is_visible()
    page.click('#calculate')
    page.wait_for_function("!document.querySelector('#results-page').hidden")
    shot('result-small')
    resize(1440,900)
    shot('result')
    page.click('#result-tab-drawings')
    page.wait_for_function("document.querySelector('#drawing-image').naturalWidth>0")
    shot('drawing')
    assert page.locator('#drawing-card').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight')
    resize(900,650)
    shot('drawing-small')
    assert page.locator('#drawing-card').evaluate('el=>el.getBoundingClientRect().bottom<=innerHeight')
    resize(1440,900)
    lesson('三纵列 · 分回路额定载荷')
    page.click('[data-page="3"]')
    shot('layout')
    page.click('#calculate')
    page.wait_for_function("!!document.querySelector('.route-metrics')")
    shot('hydraulic')
    resize(900,650)
    shot('hydraulic-small')
    page.check('#issues-only')
    assert page.locator('.assessment tr[data-state="不满足"]').first.is_visible()
    assert not page.locator('.assessment tr[data-state="满足"]').first.is_visible()
    page.click('#back-input')
    resize(1280,720)
    shot('laptop')
    resize(1920,1080)
    shot('wide')
    page.click('#toggle-view')
    page.click('[data-page="7"]')
    assert page.locator('#group-7').evaluate('el=>el.getBoundingClientRect().top<innerHeight')

if __name__=='__main__':
    with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server, sync_playwright() as pw:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        browser = pw.chromium.launch(channel='msedge',headless=True)
        try:
            page = browser.new_page(viewport={'width':1440,'height':900})
            page.goto(f'http://127.0.0.1:{server.server_port}/')
            capture(page)
        finally:
            browser.close()
            server.shutdown()
