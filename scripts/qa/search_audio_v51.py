"""Decode the actual MP3 in Chrome and check random/search/Clear sound ownership."""
import sys, os, json, threading, base64
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
os.environ['PW_TEST_SCREENSHOT_NO_FONTS_READY']='1'
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port
server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000})
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  image='data:image/jpeg;base64,'+base64.b64encode((root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()).decode()
  pending=[]
  for endpoint in ['experimental/local-search','search','internet-search']:
   page.route('**/'+endpoint,lambda r:pending.append(r))
  page.route('**/random-image',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'id':'audio-test-fish','title':'A fish','image':image})))
  page.route('**/caption',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'caption':'A fish in water','category':'living','service_query':''})))
  page.route('**/site-stats',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'total':0,'counts':{}})))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v51#studio',wait_until='domcontentloaded')
  page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'",timeout=60000)
  page.locator('#randomDiscover').click()
  page.wait_for_function("!document.querySelector('#randomDiscover').disabled && document.querySelectorAll('.search-radar').length>0")
  page.wait_for_function("!document.querySelector('#searchPrinterAudio').paused && document.querySelector('#searchPrinterAudio').currentTime>.4")
  audio=page.locator('#searchPrinterAudio')
  assert audio.evaluate('a=>a.volume')==.07
  assert audio.evaluate('a=>a.currentSrc').endswith('/assets/search-soft-calm-v7.mp3')
  assert audio.evaluate('a=>a.loop && a.readyState>=2 && Number.isFinite(a.duration)')
  first=audio.evaluate('a=>a.currentTime');page.wait_for_timeout(450)
  assert audio.evaluate('a=>a.currentTime')>first,'Random handler stopped the sound before results arrived'
  page.locator('#clearPhoto').click()
  page.wait_for_timeout(150)
  assert audio.evaluate('a=>a.paused && a.currentTime===0')
  # Text search owns the new token and releases it once both search sources finish.
  pending.clear();page.locator('#modeText').click();page.locator('#textQuery').fill('blue fish');page.locator('#searchBtn').click()
  page.wait_for_function("!document.querySelector('#searchPrinterAudio').paused && document.querySelector('#searchPrinterAudio').currentTime>.2")
  page.wait_for_timeout(350);assert len(pending)==2,len(pending)
  for r in list(pending):r.fulfill(status=200,content_type='application/json',body=json.dumps({'provider':'searchapi','results':[]}))
  page.wait_for_function("document.querySelector('#searchPrinterAudio').paused && document.querySelector('#searchPrinterAudio').currentTime===0")
  assert not errors,errors
  state={'passed':True,'file':'search-soft-calm-v7.mp3','volume':.07,'actual_chrome_mp3_decode':True,'random_sound_continues_while_waiting':True,'clear_stops_sound':True,'text_search_stops_on_completion':True,'speaker_hardware':'Not measured by a headless test','errors':errors}
  (root/'docs/audio-validation-v51.json').write_text(json.dumps(state,indent=2),encoding='utf8')
  print('PASS actual MP3 playback clock, 7% volume, random handoff, Clear and search completion.',flush=True)
  page.unroute_all(behavior='ignoreErrors')
  browser.close()
finally:httpd.shutdown();httpd.server_close()
