"""Exercise chart errors and retry against the real page with fixture data."""
import sys
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright

root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'scripts'))
import server

httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
server.PORT=httpd.server_port
server.ORIGINS={f'http://127.0.0.1:{server.PORT}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
        page=browser.new_page()
        errors=[]
        page.on('pageerror',lambda error:errors.append(str(error)))
        calls=[]
        def stats(route):
            calls.append(1)
            if len(calls)==1:
                route.fulfill(status=503,json={})
            else:
                route.fulfill(json={'counts':{'nature':1,'food':2,'other':-4},'total':900})
        page.route('**/site-stats',stats)
        page.goto(f'http://127.0.0.1:{server.PORT}/#studio',wait_until='domcontentloaded')
        page.locator('#introSkip').evaluate('(e)=>e.click()')
        page.wait_for_function("document.querySelector('.idea-stat-section').dataset.state==='error'")
        assert 'unavailable' in page.locator('.idea-stat-section p').inner_text().lower()
        page.locator('#checkConnection').click(force=True)
        page.wait_for_function("document.querySelector('.idea-stat-section').dataset.state==='ready'")
        assert page.locator('#ideaPieTotal').inner_text()=='3'
        assert page.locator('[data-cat="nature"] strong').inner_text()=='1 · 33%'
        assert page.locator('[data-cat="food"] strong').inner_text()=='2 · 67%'
        assert page.locator('[data-cat="other"] strong').inner_text()=='0 · 0%'
        assert page.locator('.idea-stat-section').get_attribute('aria-busy')=='false'
        assert not errors,errors
        browser.close()
        print('PASS chart error, retry, valid-count totals and percentages, no JS errors')
finally:
    httpd.shutdown()
    httpd.server_close()
