"""Exercise real face buttons with isolated provider responses; never call paid APIs."""
import base64,json,sys,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
port=httpd.server_port
server.PORT=port
server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
image='data:image/jpeg;base64,'+base64.b64encode((ROOT/'site/assets/portrait-woman-hd.jpg').read_bytes()).decode()
seen=[]
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000})
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  # Block all nonlocal traffic and nonessential service calls in this regression test.
  page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(f'http://127.0.0.1:{port}/') else r.abort())
  for endpoint in ['caption','site-stats','experimental/local-search','text-search','internet-search']:
   page.route('**/'+endpoint,lambda r:r.fulfill(json={'results':[],'total':0,'counts':{},'caption':'Test photo'}))
  def portrait(r):
   seen.append(r.request.post_data_json)
   r.fulfill(json={'image':image,'provider':'test'})
  page.route('**/face-portrait',portrait)
  page.goto(f'http://127.0.0.1:{port}/?v=58#studio',wait_until='domcontentloaded')
  page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.locator('#faceExtraToggle').click()
  page.locator('.face-section-tabs button').nth(2).click()
  page.locator('[data-face-key="hair"] button[data-value="curly"]').click()
  assert not seen
  assert page.locator('#faceExtraStatus').inner_text()
  page.locator('#faceExtraConsent').check()
  page.wait_for_function("document.querySelector('.face-preview img')!==null")
  assert seen[-1]['features']['hair']=='curly'
  assert seen[-1]['features']['hairTexture']=='curly'
  assert 'image' not in seen[0]
  # Selecting eyes must edit the existing generated photograph.
  page.locator('.face-section-tabs button').nth(1).click()
  eye=page.locator('[data-face-key="eyeColor"] button[data-value="green"]')
  eye.click()
  page.wait_for_function("document.querySelector('.face-preview img')!==null")
  assert seen[-1]['features']['eyeColor']=='green'
  assert seen[-1]['image']==image
  # Search immediately after another selection must wait for that selection's portrait.
  page.locator('.face-section-tabs button').nth(2).click()
  page.locator('[data-face-key="hairTexture"] button[data-value="wavy"]').click()
  page.locator('#faceExtraSearch').click()
  page.wait_for_function("document.querySelector('#faceExtraPanel').hidden")
  assert seen[-1]['features']['hairTexture']=='wavy'
  assert page.evaluate('window.echoLenzFaceReference.features.hairTexture')=='wavy'
  assert page.evaluate('window.echoLenzFaceReference.image')==image
  # The HTTP handler must preserve actionable provider errors without exposing secrets.
  page.unroute('**/face-portrait',portrait)
  with patch.object(server,'face_portrait',side_effect=ValueError('pollinations_http_402')):
   result=page.request.post(f'http://127.0.0.1:{port}/face-portrait',data={'features':{}})
   assert result.status==502
   assert result.json()['detail']['error']=='pollinations_http_402'
  assert not errors,errors
  browser.close()
 print('PASS: icon clicks, permission notice, photo edits, fresh-photo search, HTTP error propagation')
finally:
 httpd.shutdown();httpd.server_close()
