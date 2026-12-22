"""Saved portraits render offline; different combined traits never get a false cache hit."""
import base64,json,sys,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
features={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'curly','hairColor':'#211b29','eyeColor':'brown','hairTexture':'curly','expression':'neutral'}
raw=(ROOT/'site/assets/portrait-woman-hd.jpg').read_bytes()
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];calls=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(f'http://127.0.0.1:{port}/') else r.abort())
  page.route('**/assets/face-presets/manifest.json',lambda r:r.fulfill(json={'presets':[{'features':features,'url':'/assets/face-presets/0123456789abcdef.jpg'}]}))
  page.route('**/assets/face-presets/0123456789abcdef.jpg',lambda r:r.fulfill(content_type='image/jpeg',body=raw))
  for endpoint in ['site-stats','caption','experimental/local-search']:
   page.route('**/'+endpoint,lambda r:r.fulfill(json={'results':[],'total':0,'counts':{},'caption':'Test'}))
  page.route('**/face-portrait',lambda r:(calls.append(r.request.post_data_json),r.abort()))
  page.goto(f'http://127.0.0.1:{port}/#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.locator('#faceExtraToggle').click();page.locator('.face-section-tabs button').nth(2).click()
  page.locator('[data-face-key="hair"] button[data-value="curly"]').click()
  page.wait_for_function("document.querySelector('.face-preview img')?.alt.startsWith('Pre-generated')")
  assert not page.locator('#faceExtraConsent').is_checked()
  assert not calls
  assert not page.locator('.face-edit-tools button').nth(3).is_disabled()
  page.locator('.face-section-tabs button').nth(1).click()
  page.locator('[data-face-key="eyeColor"] button[data-value="green"]').click()
  page.wait_for_function("document.querySelector('.face-preview canvas:not(.face-pending)')!==null")
  assert page.locator('.face-edit-tools button').nth(3).is_disabled()
  assert not calls
  assert not errors,errors
  browser.close()
 print('PASS: offline option click, saved photo display without consent/API, no incorrect combined-trait match')
finally:httpd.shutdown();httpd.server_close()
