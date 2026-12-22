"""Live caption/chat and measured fish masks; deterministic result fixtures for UI rotation/category regression."""
import sys,threading,json,base64
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'scripts'))
import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
photo=root/'data/open_images/images/validation/284279846a791a0d.jpg'
image='data:image/jpeg;base64,'+base64.b64encode(photo.read_bytes()).decode()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000});errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v42#studio',wait_until='domcontentloaded')
  if page.locator('#introSkip').is_visible():page.locator('#introSkip').click()
  page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'")
  page.locator('#echoPetToggle').click();page.locator('#echoChatInput').fill('What does Echo Lenz do? Answer briefly.')
  with page.expect_response(lambda r:r.url.endswith('/chat'),timeout=60000) as reply:page.locator('#echoChatForm button[type=submit]').click()
  data=reply.value.json();assert data['provider']=='pollinations',data.get('provider')
  page.wait_for_function("!document.querySelector('.assistant-typing')")
  assert page.locator('.assistant-answer').last.inner_text().strip()
  print('LIVE_CHAT',reply.value.status,data['provider'],flush=True)
  page.locator('#echoAssistantClose').click()
  page.locator('#fileInput').set_input_files(str(photo))
  page.wait_for_function("document.querySelector('#queryCaption')?.dataset.captionFinal==='true'",timeout=90000)
  caption=page.locator('#queryCaption')
  assert caption.get_attribute('data-category')=='living',caption.inner_text()
  assert 'fish' in caption.inner_text().lower(),caption.inner_text()
  print('LIVE_CAPTION',caption.inner_text(),caption.get_attribute('data-category'),flush=True)
  key,job=server._caption_job(photo.read_bytes());result=job['future'].result(timeout=90)
  assert all(result['captions'].get(lang) for lang in ['en','ar','fr','hi','zh','es','de'])
  print('SEVEN_CAPTION_LANGUAGES',list(result['captions']),flush=True)
  counters=dict.fromkeys(['nature','fashion','industry','living','other'],0)
  def stats(route):
   if route.request.method=='POST':counters[route.request.post_data_json['category']]+=1
   route.fulfill(status=200,content_type='application/json',body=json.dumps({'counts':counters,'total':sum(counters.values())}))
  page.route('**/site-stats',stats)
  rows=[{'image_id':'284279846a791a0d','title':'Fish '+str(i),'score':.7,'thumbnail_url':image} for i in range(6)]
  page.route('**/experimental/local-search',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'results':rows})))
  page.route('**/experimental/visual-similarity',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[]})))
  page.locator('#searchBtn').click()
  page.locator('.result-rotate').first.wait_for(timeout=20000)
  assert page.locator('.result-rotate').count()==6
  first=page.locator('.rank-photo img').first
  for angle in [90,180,270,0]:
   page.locator('.result-rotate').first.click();assert first.get_attribute('data-rotation')==str(angle)
  page.wait_for_function("document.querySelector('[data-cat=living] strong').textContent.startsWith('1')")
  assert counters['living']==1 and counters['industry']==0,counters
  print('SIX_ROTATE_CONTROLS_AND_FISH_PIE',counters,flush=True)
  page.screenshot(path=str(root/'docs/fish-studio-v42.png'),full_page=True)
  assert not errors,errors
  browser.close()
 # Actual API measurements, no mocked masks.
 measured=server.experimental_visual_similarity({'mode':'image','image':image,'segmentation_provider':'local','targets':[{'key':'fish:'+i,'source':'internal','image_id':i} for i in ['284279846a791a0d','890b8d9460711d8d','bc2b707659ef1fb9','71a4dd0497fe28e6']]})
 for row in measured['results']:
  assert all(isinstance(row[k],(int,float)) for k in ['color','shape','size']),row
  print('MEASURED',row['key'],{k:row[k] for k in ['color','shape','size']},flush=True)
 (root/'docs/fish-metrics-v42.json').write_text(json.dumps(measured,indent=2),encoding='utf-8')
finally:httpd.shutdown();httpd.server_close()
