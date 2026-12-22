"""Exercise the actual pet chat and hairstyle entry points in Chrome."""
import sys, threading, json, base64
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'scripts'))
import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
port=httpd.server_address[1]
server.PORT=port
server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000})
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v42#studio',wait_until='domcontentloaded',timeout=30000)
  print('page',page.url,page.title(),'bytes',len(page.content()),'errors',errors,flush=True)
  page.screenshot(path=str(root/'docs/chat-entry-diagnostic.png'))
  if page.locator('#introSkip').is_visible():
   page.locator('#introSkip').click(timeout=1000)
  page.locator('#echoPetToggle').click()
  print('chat panel visible',page.locator('#echoAssistantPanel').is_visible(),flush=True)
  page.locator('#echoChatInput').fill('In one sentence, what does Echo Lenz do?')
  with page.expect_response(lambda r:r.url.endswith('/chat'),timeout=45000) as reply:
   page.locator('#echoChatForm button[type=submit]').click()
  print('live chat HTTP',reply.value.status,'provider',reply.value.json().get('provider'),flush=True)
  page.wait_for_function("!document.querySelector('.assistant-typing')")
  assert page.locator('#echoAssistantPanel').is_visible(),'Chat closed while waiting for the answer'
  assert page.locator('.assistant-answer').last.inner_text().strip()
  page.screenshot(path=str(root/'docs/chat-live-v41.png'))
  page.locator('#echoAssistantClose').click()
  page.locator('#faceExtraToggle').click()
  # Replay one previously generated image for repeated UI requests, avoiding 9 billable edits.
  data='data:image/jpeg;base64,'+base64.b64encode((root/'docs/hair-short-live-v36.jpg').read_bytes()).decode()
  calls=[]
  def hair(route):
   calls.append(route.request.post_data_json['features'])
   route.fulfill(status=200,content_type='application/json',body=json.dumps({'image':data,'provider':'pollinations'}))
  page.route('**/face-portrait',hair)
  assert not page.locator('#faceExtraConsent').is_checked()
  for value in ('short','medium','long','curly'):
   with page.expect_response(lambda r:r.url.endswith('/face-portrait'),timeout=10000):
    page.locator(f'[data-face-key="hair"] button[data-value="{value}"]').click()
   assert calls[-1]['hair']==value
   page.wait_for_function("!document.querySelector('.face-generating')")
  for value in ('#5b342b','#a66b37','#d5b470','#656671','#211b29'):
   with page.expect_response(lambda r:r.url.endswith('/face-portrait'),timeout=10000):
    page.locator(f'[data-face-key="hairColor"] button[data-value="{value}"]').click()
   assert calls[-1]['hairColor']==value
   page.wait_for_function("!document.querySelector('.face-generating')")
  print('All 4 hair and 5 hair color choices submitted and rendered, without web-search consent.',flush=True)
  assert not errors,errors
  browser.close()
finally:
 httpd.shutdown();httpd.server_close()
