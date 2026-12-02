"""Optional browser smoke test. Requires Playwright and Chromium (not runtime dependencies)."""
import sys, tempfile, threading, time, math, os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; sys.path[:0]=[str(ROOT/'backend'),str(ROOT/'pico')]
from server import Store,make_server
from control import DEFAULTS,output
from playwright.sync_api import sync_playwright
with tempfile.TemporaryDirectory() as d:
    store=Store(Path(d)/'browser.db'); active=False
    # Synthetic historical data, clearly labeled in screenshot/README.
    for i in range(72):
        lux=round(4+120*(1+math.cos(i/15))/2,1); duty,active=output(lux,DEFAULTS,active)
        store.record({'lux':lux,'output':duty,'applied':DEFAULTS})
        with store.db() as db: db.execute('UPDATE samples SET ts=? WHERE id=(SELECT MAX(id) FROM samples)',(int(time.time())-(71-i)*50,))
    server=make_server('127.0.0.1',0,store,'test-token'); thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            opts={'headless':True,'args':['--no-sandbox']}
            if os.environ.get('CHROMIUM_PATH'):opts['executable_path']=os.environ['CHROMIUM_PATH']
            browser=p.chromium.launch(**opts); page=browser.new_page(viewport={'width':1200,'height':1000},accept_downloads=True); errors=[];page.on('pageerror',lambda e: errors.append(str(e)))
            page.goto('http://127.0.0.1:'+str(server.server_port));page.wait_for_function("document.getElementById('connection').textContent==='Pico online' && document.querySelectorAll('#chart circle').length>0")
            page.select_option('#hours','1'); page.wait_for_function("document.getElementById('csv').href.endsWith('hours=1')");page.wait_for_timeout(300)
            if '--screenshot' in sys.argv: page.screenshot(path=str(ROOT/'documentation'/'kayttoliittyma_simulaatio.png'),full_page=True)
            page.select_option('#mode','manual'); page.check('#enabled');page.locator('#brightness').fill('42');page.click('#save');page.wait_for_function("document.getElementById('feedback').textContent.includes('Tallennettu')")
            s=store.settings();assert s['mode']=='manual' and s['enabled'] and s['brightness']==42
            duty,_=output(20,s);store.record({'lux':20,'output':duty,'applied':s});page.wait_for_function("document.getElementById('pwm').textContent==='42 %' && document.getElementById('applied').textContent.includes('vahvistanut')",timeout=12000)
            with page.expect_download() as download:page.click('#csv')
            assert 'output_percent' in Path(download.value.path()).read_text(encoding='utf-8-sig');assert not errors,errors
            page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
            browser.close();print('PASS: Chromium UI, settings submit, simulated device confirmation, chart, CSV download, mobile width; no JS exceptions.')
    finally:server.shutdown();server.server_close();thread.join()
