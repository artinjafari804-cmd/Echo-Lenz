import sys,threading,json,time
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'};threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  context=browser.new_context(viewport={'width':1440,'height':1000},permissions=['geolocation'],geolocation={'latitude':52.52,'longitude':13.405})
  page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  counts=dict.fromkeys(['nature','fashion','industry','living','food','other'],0)
  def stats(route):
   if route.request.method=='POST':counts[route.request.post_data_json['category']]+=1
   route.fulfill(status=200,content_type='application/json',body=json.dumps({'counts':counts,'total':sum(counts.values())}))
  page.route('**/site-stats',stats)
  places=json.loads((root/'docs/places-live-v43.json').read_text(encoding='utf8'));seen=[]
  def nearby(route):
   seen.append(route.request.post_data_json);route.fulfill(status=200,content_type='application/json',body=json.dumps(places))
  page.route('**/nearby-places',nearby)
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v43#studio',wait_until='domcontentloaded')
  page.locator('#introSkip').evaluate('(b)=>b.click()')
  assert not page.locator('#searchModel option[value=simple]').count()
  assert page.locator('.idea-stat-row').count()==6
  assert page.evaluate("window.echoSearchCategory('fried fish with rice')")=='food'
  assert page.evaluate("window.echoSearchCategory('a fish in a tank')")=='living'
  assert not seen,'Location requested without a click'
  print('NEARBY',flush=True)
  page.locator('.nearby-places summary').click();page.locator('.nearby-form button').click()
  page.locator('.nearby-place').first.wait_for()
  assert len(seen)==1 and seen[0]['latitude']==52.52
  assert page.locator('.nearby-place').count()==6
  assert page.locator('.nearby-place b').first.inner_text().startswith('0.4')
  # Delayed recorded image search exercises the actual loading state.
  photo=root/'data/open_images/images/validation/284279846a791a0d.jpg'
  import base64
  image='data:image/jpeg;base64,'+base64.b64encode(photo.read_bytes()).decode()
  page.route('**/experimental/local-search',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[]})))
  pending=[]
  def complete(route):
   route.fulfill(status=200,content_type='application/json',body=json.dumps({'provider':'searchapi','results':[{'title':'Restaurant '+str(i),'source_name':'Cafe','thumbnail_url':image,'source_page':'https://example.com/restaurant'} for i in range(6)]}))
  page.route('**/internet-search',lambda r:pending.append(r))
  page.route('**/search',lambda r:pending.append(r))
  page.route('**/caption',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'caption':'A meal with rice','category':'food'})))
  page.route('**/experimental/visual-similarity',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[{'key':'internet:'+str(i),'overall':80-i if i<5 else None,'color':90,'shape':70,'size':80,'metric_count':3} for i in range(6)]})))
  print('UPLOAD',flush=True)
  page.locator('#fileInput').set_input_files(str(photo));print('SEARCH',flush=True);page.locator('#searchBtn').click(timeout=10000)
  page.locator('.search-radar').first.wait_for()
  print('LOADER',page.locator('.search-radar').first.evaluate("e=>getComputedStyle(e,'::after').content"),flush=True)
  assert page.locator('.search-radar').first.evaluate("e=>getComputedStyle(e,'::after').content")=='"ECHO LENZ"'
  page.locator('.search-radar').first.screenshot(path=str(root/'docs/echo-word-loader-v43.png'))
  for route in pending:complete(route)
  page.wait_for_function("document.querySelectorAll('.web-results-section .rank-card').length===6 && !document.querySelector('#resultsContent[aria-busy=true]')",timeout=20000)
  assert page.locator('.result-rotate').count()==0
  assert page.locator('#ideaChart .idea-chart-row').count()==6
  assert page.locator('#ideaChart .idea-chart-row small').last.inner_text()=='—'
  page.wait_for_function("document.querySelector('[data-cat=food] strong').textContent.startsWith('1')")
  assert counts['food']==1 and counts['industry']==0
  page.locator('.store-location-button').first.click()
  share=page.locator('.location-share-button').first
  assert share.is_visible() and share.bounding_box()['width']<=36
  assert page.locator('.location-copy-button').first.bounding_box()['width']<=36
  page.set_viewport_size({'width':390,'height':844})
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  assert not errors,errors
  print('PASS: loader word fill, removed manual/rotation, six charts, food classification/pie, permission-gated nearby sorting, compact share controls, mobile width.')
  browser.close()
finally:httpd.shutdown();httpd.server_close()
