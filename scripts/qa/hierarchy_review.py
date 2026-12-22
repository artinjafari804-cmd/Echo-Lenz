"""Check the visible web-first result hierarchy and source mapping."""
import base64,json,sys,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'scripts'))
import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler)
port=httpd.server_port
server.PORT=port
server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True,args=['--disable-gpu'])
  page=browser.new_page(viewport={'width':1440,'height':1000})
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  photo=root/'data/open_images/images/validation/4fddfe2560cf0975.jpg'
  image='data:image/jpeg;base64,'+base64.b64encode(photo.read_bytes()).decode()
  seen=[]
  page.on('request',lambda request:seen.append(request.url))
  counters={'nature':0,'fashion':0,'industry':0,'living':0,'other':0}
  def stats(route):
   if route.request.method=='POST':
    counters[route.request.post_data_json['category']]+=1
   route.fulfill(status=200,content_type='application/json',body=json.dumps({'counts':counters,'total':sum(counters.values())}))
  page.route('**/site-stats',stats)
  page.route('https://fixtures.example/car.jpg',lambda route:route.fulfill(status=200,content_type='image/jpeg',body=photo.read_bytes()))
  def json_route(pattern,data):
   page.route(pattern,lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps(data)))
  json_route('**/experimental/local-search',{'results':[{'image_id':'4fddfe2560cf0975','title':'Local car','score':.32,'thumbnail_url':image}]})
  json_route('**/internet-search',{'provider':'searchapi','results':[{'title':'Web car','thumbnail_url':'https://fixtures.example/car.jpg','source_page':'https://example.com/car'}]})
  json_route('**/semantic-similarity',{'results':[{'key':'internet:0','overall':35},{'key':'internal:4fddfe2560cf0975','overall':32}]})
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v42#studio',wait_until='domcontentloaded')
  if page.locator('#introSkip').is_visible():page.locator('#introSkip').click()
  page.locator('#modeText').click()
  page.locator('#textQuery').fill('car')
  page.locator('#searchBtn').click()
  page.locator('.best-crown').wait_for(state='visible',timeout=20000)
  assert page.locator('#resultsContent > section').first.get_attribute('aria-labelledby')=='internetResultsHeading'
  assert page.locator('.web-results-section .result-source').inner_text()=='SearchAPI'
  assert page.locator('.web-results-section h3').evaluate('(h)=>Number(getComputedStyle(h).fontWeight)')==800
  assert page.locator('.web-results-section .rank-card').count()==1
  assert page.locator('.local-results-section .rank-card').count()==1
  page.locator('.web-results-section [data-result-like]').click()
  assert page.locator('.web-results-section [data-result-like]').get_attribute('aria-pressed')=='true'
  with page.expect_download() as export:
   page.locator('[data-export="json"]').click()
  report=json.loads(Path(export.value.path()).read_text('utf-8-sig'))
  assert report['results'][0]['title']=='Web car'
  assert report['results'][0]['liked'] is True
  assert report['results'][1]['title']=='Local car'
  colors=[page.locator('#studio .'+side).evaluate("(p)=>getComputedStyle(p,'::before').color") for side in ['search-left','search-right']]
  assert colors[0]!=colors[1]
  page.locator('#resultsContent img').evaluate_all("(images)=>images.forEach(img=>img.loading='eager')")
  page.wait_for_function("[...document.querySelectorAll('#resultsContent img')].every(img=>img.complete&&img.naturalWidth>0)")
  page.evaluate('window.scrollTo(0,0)')
  page.screenshot(path=str(root/'docs/results-hierarchy-desktop-v41.png'),full_page=True)
  local_before=sum(url.endswith('/experimental/local-search') for url in seen)
  page.evaluate("(image)=>window.echoLenzFaceReference={query:'a woman portrait -cartoon',image}",image)
  page.locator('#textQuery').fill('a woman portrait -cartoon')
  page.locator('#searchBtn').click()
  page.wait_for_function("document.querySelectorAll('#resultsContent .rank-card').length===1 && !document.querySelector('#resultsContent[aria-busy=true]')")
  page.wait_for_function("document.querySelector('.web-results-section .match-percent-badge')?.textContent.includes('35')")
  assert page.locator('#internalResultsHeading').count()==0
  assert sum(url.endswith('/experimental/local-search') for url in seen)==local_before
  page.wait_for_function("document.querySelector('[data-cat=living] strong').textContent.startsWith('1')")
  assert counters['living']==1
  assert counters['industry']==1
  print('Face search made no local retrieval request. Text charts and category pie updated correctly.')
  page.set_viewport_size({'width':390,'height':844})
  assert page.evaluate('document.documentElement.scrollWidth<=window.innerWidth+1')
  page.evaluate('window.scrollTo(0,0)')
  page.screenshot(path=str(root/'docs/results-hierarchy-mobile-v41.png'),full_page=True)
  assert not errors,errors
  print('Web-first order, SearchAPI emphasis, Input/Output colors, mobile overflow, likes and exported row order passed.')
  browser.close()
finally:
 httpd.shutdown();httpd.server_close()
