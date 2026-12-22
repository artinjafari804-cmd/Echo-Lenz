"""Random selection must not wait for search; prefetch only starts after a click."""
import base64,json,sys,threading,time
from pathlib import Path
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT/'scripts'));import server
class Reply:
 def raise_for_status(self):pass
 def json(self):return {'images':[{'thumbnail':'https://encrypted-tbn0.gstatic.com/test'}]}
with patch.object(server.model,'api1','test'),patch.object(server,'_serpapi_key',return_value='test'),patch.object(server.requests,'get',return_value=Reply()) as get:
 server._random_image_rows('test')
 assert get.call_count==1 and get.call_args.args[0]=='https://www.searchapi.io/api/v1/search'
 assert get.call_args.kwargs['timeout']==(3,10)
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
image='data:image/jpeg;base64,'+base64.b64encode((ROOT/'site/assets/portrait-woman-hd.jpg').read_bytes()).decode()
try:
 with sync_playwright() as pw:
  browser=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];samples=[];held=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(f'http://127.0.0.1:{port}/') else r.abort())
  for endpoint in ['caption','site-stats']:
   page.route('**/'+endpoint,lambda r:r.fulfill(json={'caption':'Test','category':'other','results':[],'total':0,'counts':{}}))
  def random(r):
   samples.append(len(samples)+1);r.fulfill(json={'id':'sample-'+str(len(samples)),'title':'Sample '+str(len(samples)),'image':image})
  page.route('**/random-image',random)
  page.route('**/search',lambda r:held.append(r))
  page.route('**/experimental/local-search',lambda r:held.append(r))
  page.goto(f'http://127.0.0.1:{port}/#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'")
  assert not samples,'No random provider requests before using the feature'
  page.locator('#randomDiscover').click()
  page.wait_for_function("document.querySelector('#fileName').textContent==='Sample 1' && !document.querySelector('#randomDiscover').disabled")
  page.wait_for_timeout(300)
  assert len(samples)==2,'One current sample and exactly one lookahead'
  for _ in range(30):
   if held:break
   page.wait_for_timeout(100)
  assert held,'Auto-search is still pending while the button is available'
  started=time.monotonic();page.locator('#randomDiscover').click()
  page.wait_for_function("document.querySelector('#fileName').textContent==='Sample 2' && !document.querySelector('#randomDiscover').disabled")
  assert time.monotonic()-started<2
  assert not errors,errors
  for route in held:
   try:route.fulfill(json={'results':[]})
   except Exception:pass
  page.wait_for_timeout(300)
  browser.close()
 print('PASS: SearchAPI preferred; bounded random timeout; no initial prefetch; one lookahead; next click works while search pending.')
finally:httpd.shutdown();httpd.server_close()
