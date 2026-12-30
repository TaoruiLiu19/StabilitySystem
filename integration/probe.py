"""Exercise the real component and engine across an iframe boundary."""
from pathlib import Path
import json
import os
import subprocess
import sys
from playwright.sync_api import sync_playwright


def check(value, message):
    if not value:
        raise RuntimeError(message)


def verify(root, python):
    server = subprocess.Popen([python,'-I','-B','-X','utf8',str(root/'worker.py'),'--serve'],
                              cwd=root,stdout=subprocess.PIPE,stdin=subprocess.DEVNULL)
    try:
        url = json.loads(server.stdout.readline())['url']
        row = json.loads((root/'regression.json').read_bytes())[0]
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel=os.getenv('STABILITY_BROWSER','msedge'),headless=True)
            page = browser.new_page()
            page.set_content('<style>input{display:none!important}</style><main style="height:90vh"></main>')
            page.add_script_tag(url=url+'stability-panel.js')
            page.evaluate("""async model=>{
              window.edits=[];
              window.c=mountStability(document.querySelector('main'),{
                initial:model,changed:s=>edits.push(s)
              });
              await c.ready;
            }""",row['case'])
            frame = page.frame_locator('iframe')
            check(not frame.locator('.top').is_visible(),'host header')
            check(not frame.locator('#nav').is_visible(),'host navigation')
            frame.locator('#field-case_name').fill('嵌入验收')
            page.wait_for_function("edits.at(-1)?.model.case_name==='嵌入验收'")
            check(page.evaluate('(async()=> (await c.state()).changed)()'),'dirty state')
            page.evaluate('c.page(2)')
            page.evaluate('m=>c.load(m)',row['case'])
            result = page.evaluate('c.calculate()')
            check(result['results']['ak_deg']==row['expected']['ak_deg'],'embedded result')
            check(frame.locator('#results-page').is_visible(),'results page')
            for kind,signature in [('geometry',[137,80,78,71]),('report',[80,75,3,4])]:
                first = page.evaluate("""async k=>Array.from(new Uint8Array(
                  await (await c.export(k)).slice(0,4).arrayBuffer()))""",kind)
                check(first==signature,kind)
            page.evaluate("""async()=>{
              c.destroy();
              const next=mountStability(document.querySelector('main'),{navigation:true});
              const s=await next.ready;
              if(s.model.case_name==='嵌入验收')throw Error('stale editor');
              next.destroy();
            }""")
            check(page.locator('iframe').count()==0,'unmount')
            browser.close()
        print('embedded OK')
    finally:
        server.terminate()
        server.wait(timeout=15)


if __name__=='__main__':
    verify(Path(sys.argv[1]).resolve(),sys.argv[2] if len(sys.argv)>2 else sys.executable)
