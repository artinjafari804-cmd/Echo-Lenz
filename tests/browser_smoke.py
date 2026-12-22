import sys,json,threading,base64,os
os.environ["PW_TEST_SCREENSHOT_NO_FONTS_READY"]="1"
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'};threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream'])
  context=browser.new_context(viewport={'width':1440,'height':1000},permissions=['geolocation'],geolocation={'latitude':52.52,'longitude':13.405,'accuracy':25})
  page=context.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  image='data:image/jpeg;base64,'+base64.b64encode((root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()).decode()
  def route(pattern,data):page.route(pattern,lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps(data)))
  route('**/site-stats',{'counts':dict.fromkeys(['nature','fashion','industry','living','food','other'],0),'total':0})
  route('**/experimental/local-search',{'results':[]})
  route('**/semantic-similarity',{'results':[{'key':'internet:'+str(i),'overall':75-i if i<5 else None} for i in range(6)]})
  route('**/experimental/visual-similarity',{'results':[{'key':'internet:'+str(i),'color':90-i,'shape':70-i,'size':80-i,'overall':80-i,'metric_count':3,'color_scope':'subject'} for i in range(6)]})
  route('**/caption',{'caption':'A restaurant with tables and chairs','category':'food','service_query':'restaurants'})
  places=json.loads((root/'docs/validation/fixtures/places.json').read_text(encoding='utf8'));seen=[]
  def maps(r):seen.append(r.request.post_data_json);r.fulfill(status=200,content_type='application/json',body=json.dumps(places))
  page.route('**/nearby-places',maps)
  route('**/place-route',json.loads((root/'docs/validation/fixtures/route.json').read_text(encoding='utf8'))['route'])
  pending=[]
  page.route('**/internet-search',lambda r:pending.append(r));page.route('**/search',lambda r:pending.append(r))
  page.route('https://fixtures.example/fish.jpg',lambda r:r.fulfill(status=200,content_type='image/jpeg',body=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()))
  payload={'provider':'searchapi','results':[{'title':'Restaurant '+str(i),'source_name':'Cafe','thumbnail_url':f'http://127.0.0.1:{port}/dataset-image/284279846a791a0d','source_page':'https://example.com/restaurant'} for i in range(6)]}
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v53#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  assert page.locator('.nearby-places').count()==0
  assert page.locator('#ideaChart').count()==0
  assert page.locator('.face-extra-nav').count()==0
  food=page.locator('[data-cat=food] span').evaluate("n=>getComputedStyle(n,'::before').backgroundColor")
  assert food=='rgb(255, 161, 127)',food
  assert page.locator('.connection-strip #regionLocation').count()==1 and not seen
  assert page.locator('#regionRadius,.region-radius').count()==0
  page.locator('#regionLocation').click();page.wait_for_function("document.querySelector('#regionLocation').getAttribute('aria-pressed')==='true'")
  page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'",timeout=60000)
  page.locator('#modeText').click();page.locator('#textQuery').fill('restaurants');page.locator('#searchBtn').click()
  print('LOADER TEST',flush=True)
  page.wait_for_timeout(600)
  print('ERRORS',errors,'STATUS',page.locator('#serverState').inner_text(),'SVG',page.locator('.echo-liquid').count(),flush=True)
  liquid=page.locator('.echo-liquid').first;liquid.wait_for()
  assert liquid.get_attribute('aria-label')=='Echo Lenz'
  assert liquid.locator('clipPath path').count()==8
  assert liquid.locator('animateTransform').count()>=3

  page.wait_for_timeout(2800);page.screenshot(path=str(root/'docs/liquid-loader-v53.png'),timeout=5000)
  for r in list(pending):r.fulfill(status=200,content_type='application/json',body=json.dumps(payload))
  pending.clear();print('FULFILLED',flush=True)
  page.wait_for_function("document.querySelectorAll('.regional-place').length===6 && document.querySelectorAll('.web-results-section .rank-card').length===6")
  assert len(seen)==1 and seen[0]['query']=='restaurants'
  assert 'radius_m' not in seen[0]
  assert '5 km' not in page.locator('.regional-results').inner_text()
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
  page.wait_for_function("!document.querySelector('.visual-metric[data-pending=true]')")
  assert page.locator('[data-metric=color] [role=meter]').count()==6
  assert page.locator('[data-metric=shape] [role=meter]').count()==6
  assert page.locator('[data-metric=size] [role=meter]').count()==6
  boxes=page.locator('.web-results-section .rank-card').evaluate_all('(cards)=>cards.map(c=>{const b=c.getBoundingClientRect();return {x:b.x,y:b.y}})')
  assert max(b['y'] for b in boxes[:3])-min(b['y'] for b in boxes[:3])<2
  assert boxes[0]['x']<boxes[1]['x']<boxes[2]['x']
  for card in page.locator('.web-results-section .rank-card').all():
   assert card.locator('.visual-similarity').bounding_box()['y']>=card.locator('.rank-photo').bounding_box()['y']+card.locator('.rank-photo').bounding_box()['height']
   assert card.locator('.visual-metric').count()==3
  page.screenshot(path=str(root/'docs/compact-results-v53.png'),full_page=True)
  assert '6/6' in page.locator('#ideaSearchPercent').inner_text()
  page.locator('.place-route').first.click()
  page.wait_for_function("document.querySelector('.route-status').textContent.includes('min')")
  # All report formats include the same real numeric UI values.
  for fmt in ['json','txt','html','jpeg']:
   with page.expect_download() as download:page.locator('[data-export='+fmt+']').click()
   target=root/'docs'/('export-v53.'+fmt);download.value.save_as(str(target))
   if fmt=='json':
    data=json.loads(target.read_text());assert len(data['results'])==6 and data['results'][0]['measurements'][0]['value']==90
   if fmt in ['txt','html']:assert '90%' in target.read_text(encoding='utf8')
   if fmt=='jpeg':
    from PIL import Image
    with Image.open(target) as jpg:assert jpg.width==1200 and jpg.height>1000
  page.evaluate('window.print=()=>window.__printed=true')
  page.locator('[data-export=pdf]').click();page.wait_for_function('window.__printed===true')
  assert page.locator('#echoPrintReport img').count()==6
  assert '90%' in page.locator('#echoPrintReport').inner_text()
  pdfdir=root/'tmp/pdfs';pdfdir.mkdir(parents=True,exist_ok=True)
  page.pdf(path=str(pdfdir/'echo-report-v53.pdf'),format='A4',print_background=True)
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
  page.screenshot(path=str(root/'docs/charts-desktop-v53.png'),timeout=5000)
  page.set_viewport_size({'width':390,'height':844});assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  before=page.locator('#ideaVisitTime').inner_text();page.wait_for_timeout(1300);assert page.locator('#ideaVisitTime').inner_text()!=before
  page.locator('#languageSelect').select_option('en')
  page.locator('#clearPhoto').click()
  assert page.locator('#ideaProgressBar').evaluate('(n)=>parseFloat(n.style.width)')==0
  page.locator('#chooseVisual').click();page.locator('#ideaPhotoMenu [data-act=camera]').click()
  page.wait_for_function("document.querySelector('#ideaCamera video').videoWidth>0")
  page.locator('#ideaCamera [data-act=rotate]').click();page.locator('#ideaCamera [data-act=capture]').click()
  page.wait_for_function("document.querySelector('#ideaCamera').hidden && !document.querySelector('#uploadedPreview').classList.contains('hidden')")
  page.locator('#clearPhoto').click();assert page.locator('#photoDetails').is_hidden()
  (root/'docs/ui-validation-v53.json').write_text(json.dumps({'passed':True,'exports':['json','txt','html','jpeg','pdf'],'camera':'simulated Chrome video stream; physical camera not exercised','mobile_width':390,'errors':errors}),encoding='utf8')
  assert not errors,errors
  print('PASS: all five exports, actual measurement counts, simulated camera capture/Clear, route details, three results per desktop row, custom letter outlines and smoother liquid surface, no overview chart, six compact per-photo charts, Food dot, no Extra nav, location sorting, share controls, seven locales and mobile width.')
  browser.close()
finally:httpd.shutdown();httpd.server_close()
