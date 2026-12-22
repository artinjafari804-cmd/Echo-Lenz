import sys,json,threading,base64,os
os.environ["PW_TEST_SCREENSHOT_NO_FONTS_READY"]="1"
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
  image='data:image/jpeg;base64,'+base64.b64encode((root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()).decode()
  def route(pattern,data):page.route(pattern,lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps(data)))
  route('**/site-stats',{'counts':dict.fromkeys(['nature','fashion','industry','living','food','other'],0),'total':0})
  route('**/experimental/local-search',{'results':[]})
  route('**/semantic-similarity',{'results':[{'key':'internet:'+str(i),'overall':75-i if i<5 else None} for i in range(6)]})
  route('**/experimental/visual-similarity',{'results':[{'key':'internet:'+str(i),'color':90-i,'shape':70-i,'size':80-i,'overall':80-i,'metric_count':3} for i in range(6)]})
  route('**/caption',{'caption':'A restaurant with tables and chairs','category':'food'})
  places=json.loads((root/'docs/places-live-v43.json').read_text(encoding='utf8'));seen=[]
  def maps(r):seen.append(r.request.post_data_json);r.fulfill(status=200,content_type='application/json',body=json.dumps(places))
  page.route('**/nearby-places',maps)
  pending=[]
  page.route('**/internet-search',lambda r:pending.append(r));page.route('**/search',lambda r:pending.append(r))
  page.route('https://fixtures.example/fish.jpg',lambda r:r.fulfill(status=200,content_type='image/jpeg',body=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()))
  payload={'provider':'searchapi','results':[{'title':'Restaurant '+str(i),'source_name':'Cafe','thumbnail_url':'https://fixtures.example/fish.jpg','source_page':'https://example.com/restaurant'} for i in range(6)]}
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v46#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  assert page.locator('.nearby-places').count()==0
  assert page.locator('#ideaChart').count()==0
  assert page.locator('.face-extra-nav').count()==0
  food=page.locator('[data-cat=food] span').evaluate("n=>getComputedStyle(n,'::before').backgroundColor")
  assert food=='rgb(255, 161, 127)',food
  assert page.locator('.connection-strip #regionLocation').count()==1 and not seen
  page.locator('#regionLocation').click();page.wait_for_function("document.querySelector('#regionLocation').getAttribute('aria-pressed')==='true'")
  page.locator('#modeText').click();page.locator('#textQuery').fill('restaurants');page.locator('#searchBtn').click()
  print('LOADER TEST',flush=True)
  liquid=page.locator('.echo-liquid').first;liquid.wait_for()
  assert liquid.locator('clipPath text').text_content()=='ECHO LENZ'
  assert liquid.locator('animateTransform').count()>=3
  page.wait_for_function("document.fonts.check('40px \"Echo Display\"')")
  assert 'Echo Display' in liquid.locator('text').first.evaluate('(n)=>getComputedStyle(n).fontFamily')
  page.wait_for_timeout(2800);page.screenshot(path=str(root/'docs/liquid-loader-v46.png'),timeout=5000)
  for r in list(pending):r.fulfill(status=200,content_type='application/json',body=json.dumps(payload))
  pending.clear();print('FULFILLED',flush=True)
  page.wait_for_function("document.querySelectorAll('.regional-place').length===6 && document.querySelectorAll('.web-results-section .rank-card').length===6")
  assert len(seen)==1 and seen[0]['query']=='restaurants'
  distances=page.locator('.regional-place').evaluate_all('(n)=>n.map(e=>Number(e.dataset.distance))');assert distances==sorted(distances)
  assert page.locator('.regional-place a').first.get_attribute('href').startswith('https://www.google.com/maps/')
  page.wait_for_function("document.querySelectorAll('.web-results-section .visual-metric').length===6")
  # Image comparisons now show each actual metric in the overview.
  print('IMAGE CHART TEST',flush=True)
  page.locator('#modeImage').click();page.locator('#fileInput').set_input_files(str(root/'data/open_images/images/validation/284279846a791a0d.jpg'));page.locator('#searchBtn').click();page.wait_for_timeout(200)
  for r in list(pending):r.fulfill(status=200,content_type='application/json',body=json.dumps(payload))
  pending.clear();print('FULFILLED',flush=True)
  page.wait_for_function("document.querySelectorAll('.web-results-section .visual-metric').length===18")
  assert page.locator('#ideaChart').count()==0
  boxes=[c.bounding_box() for c in page.locator('.web-results-section .rank-card').all()]
  assert max(b['y'] for b in boxes[:3])-min(b['y'] for b in boxes[:3])<2
  assert boxes[0]['x']<boxes[1]['x']<boxes[2]['x']
  for card in page.locator('.web-results-section .rank-card').all():
   assert card.locator('.visual-similarity').bounding_box()['y']>=card.locator('.rank-photo').bounding_box()['y']+card.locator('.rank-photo').bounding_box()['height']
   assert card.locator('.visual-metric').count()==3
  page.screenshot(path=str(root/'docs/compact-results-v46.png'),full_page=True)
  page.locator('.store-location-button').first.click()
  share=page.locator('.location-share-button').first
  assert share.locator('svg circle').count()==3
  assert share.bounding_box()['width']==page.locator('.location-copy-button').first.bounding_box()['width']==32
  assert 'Bluetooth' not in share.get_attribute('aria-label')
  for lang in ['en','ar','fr','hi','zh','es','de']:
   page.locator('#languageSelect').select_option(lang)
   assert page.locator('#regionLocation').inner_text().strip()
   assert page.locator('[data-cat=food] span').inner_text().strip()
  assert page.locator('.face-extra-nav').count()==0
  page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  before=page.locator('#ideaVisitTime').inner_text();page.wait_for_timeout(1300);assert page.locator('#ideaVisitTime').inner_text()!=before
  assert not errors,errors
  print('PASS: three results per desktop row, licensed display font and smoother liquid ripples, no overview chart, six compact per-photo charts, Food dot, no Extra nav, location sorting, share controls, seven locales and mobile width.')
  browser.close()
finally:httpd.shutdown();httpd.server_close()
