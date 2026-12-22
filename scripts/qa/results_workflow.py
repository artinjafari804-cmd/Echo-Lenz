"""Staged measurements: web-only winner, incremental charts and face trait reporting."""
import sys,os,json,threading,base64
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
os.environ['PW_TEST_SCREENSHOT_NO_FONTS_READY']='1'
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'}
threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  image=f'http://127.0.0.1:{port}/dataset-image/284279846a791a0d'
  page.route('**/dataset-image/284279846a791a0d',lambda r:r.fulfill(status=200,content_type='image/jpeg',body=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes()))
  def route(pattern,data):page.route(pattern,lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps(data)))
  route('**/site-stats',{'counts':{},'total':0});route('**/caption',{'caption':'A fish','category':'living','service_query':''})
  route('**/experimental/local-search',{'results':[{'image_id':'qa'+str(i),'title':'Local '+str(i),'thumbnail_url':image,'score':.99} for i in range(6)]})
  web=[{'title':'Web '+str(i),'thumbnail_url':image,'source_page':'https://example.com/'+str(i)} for i in range(6)]
  route('**/search',{'provider':'searchapi','results':web})
  pending=[];batches=[]
  page.route('**/experimental/visual-similarity',lambda r:pending.append(r))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v53#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.locator('#fileInput').set_input_files(str(root/'data/open_images/images/validation/284279846a791a0d.jpg'));page.locator('#searchBtn').click()
  for n in range(4):
   page.wait_for_timeout(100)
   for _ in range(100):
    if pending:break
    page.wait_for_timeout(100)
   assert pending,'Missing measurement batch'
   request=pending.pop(0);targets=request.request.post_data_json['targets'];batches.append([t['key'] for t in targets]);assert len(targets)==3
   if n==0:assert all(t['source']=='internet' for t in targets)
   assert page.locator('.best-crown').count()==0,'Winner appeared before all scores completed'
   values=[{'key':t['key'],'color':99 if t['source']=='internal' else 80-i,'shape':99 if t['source']=='internal' else 70-i,'size':99 if t['source']=='internal' else 60-i,'overall':99 if t['source']=='internal' else [52,96,60,88,45,75][int(t['key'].split(':')[1])],'metric_count':3} for i,t in enumerate(targets)]
   request.fulfill(status=200,content_type='application/json',body=json.dumps({'results':values}))
   page.wait_for_function('(n)=>document.querySelectorAll(".visual-metric[data-pending=false]").length >= n',arg=(n+1)*9)
   if n<3:assert page.locator('.visual-metric[data-pending=true]').count()>0
  page.wait_for_function("document.querySelectorAll('.web-results-section .best-crown').length===1")
  assert page.locator('.local-results-section .best-crown').count()==0
  assert 'Web 1' in page.locator('.is-best-match').inner_text()
  assert 'Web 1' in page.locator('.web-results-section .rank-card').first.inner_text()
  page.locator('.web-results-section .result-like').first.click(force=True)
  with page.expect_download() as downloaded:page.locator('[data-export="json"]').click(force=True)
  report=json.loads(Path(downloaded.value.path()).read_text(encoding='utf8'))
  assert report['results'][0]['title']=='Web 1' and report['results'][0]['liked'] is True
  assert report['results'][0]['measurements'][0]['value']==79
  assert report['results'][0]['source']=='SearchAPI'
  assert page.locator('.visual-metric[data-pending=true]').count()==0
  page.locator('.web-results-section').scroll_into_view_if_needed()
  page.wait_for_function("[...document.querySelectorAll('.web-results-section img')].every(i=>i.complete&&i.naturalWidth>0)")
  page.locator('.web-results-section').screenshot(style='.site-header{visibility:hidden!important}',path=str(root/'docs/web-best-charts-v53.png'),timeout=5000)
  # A failed measurement batch finishes honestly and does not strand the others.
  page.locator('#clearPhoto').click();page.unroute('**/experimental/visual-similarity');failed=[]
  def partial(r):
   targets=r.request.post_data_json['targets'];failed.append(targets)
   if len(failed)==1:r.fulfill(status=503,content_type='application/json',body='{}');return
   r.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[{'key':t['key'],'color':80,'shape':80,'size':80,'overall':99 if t['source']=='internal' else 80-int(t['key'].split(':')[1]),'metric_count':3} for t in targets]}))
  page.route('**/experimental/visual-similarity',partial)
  page.locator('#fileInput').set_input_files(str(root/'data/open_images/images/validation/284279846a791a0d.jpg'));page.locator('#searchBtn').click()
  page.wait_for_function("document.querySelectorAll('.web-results-section .best-crown').length===1 && !document.querySelector('.visual-metric[data-pending=true]')")
  assert len(failed)==4 and page.locator('.local-results-section .best-crown').count()==0
  assert 'Web 3' in page.locator('.is-best-match').inner_text()
  # Face searches send explicit features and use supported-trait counts, not local/identity embeddings.
  page.locator('#clearPhoto').click();page.locator('#modeText').click()
  features={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#211b29'}
  verified={'matches':{k:(None if k=='nose' else True) for k in features},'confirmed_count':8,'trait_count':9,'index':88.9,'method':'visible_traits','skin':'light','uncertain':['nose']}
  face_photo='data:image/jpeg;base64,'+base64.b64encode((root/'site/assets/portrait-woman-hd.jpg').read_bytes()).decode()
  sent=[];semantic=[]
  def face(r):sent.append(r.request.post_data_json);r.fulfill(status=200,content_type='application/json',body=json.dumps({'provider':'searchapi','face_filter':{'applied':True,'strict_skin':True},'results':[{**web[0],'thumbnail_url':face_photo,'face_verification':verified}]}))
  page.route('**/internet-search',face);page.route('**/semantic-similarity',lambda r:(semantic.append(r),r.abort()))
  page.evaluate('(features)=>window.echoLenzFaceReference={query:"portrait query",features,image:null}',features)
  page.locator('#textQuery').fill('portrait query');page.locator('#searchBtn').click()
  page.wait_for_function("document.querySelector('.face-trait-details')")
  assert sent[0]['face_features']==features and not semantic
  assert page.locator('.local-results-section').count()==0
  assert '88.9' in page.locator('.visual-metric').get_attribute('data-value')
  page.locator('.face-trait-details summary').click()
  assert page.locator('.face-trait-details dd[data-confirmed=false]').count()==1
  page.locator('.web-results-section').scroll_into_view_if_needed()
  page.wait_for_function("[...document.querySelectorAll('.web-results-section img')].every(i=>i.complete&&i.naturalWidth>0)")
  page.locator('.web-results-section').screenshot(style='.site-header{visibility:hidden!important}',path=str(root/'docs/face-results-v53.png'),timeout=5000)
  assert not errors,errors
  (root/'docs/result-quality-validation.json').write_text(json.dumps({'passed':True,'batches':batches,'local_score':99,'web_winner_score':96,'web_only_winner':True,'failed_batch_settles_and_continues':True,'face_payload':features,'uncertain_traits_visible':True,'face_uses_local_identity_embeddings':False,'errors':errors},indent=2),encoding='utf8')
  page.unroute_all(behavior='ignoreErrors');browser.close();print('PASS ranked results, matching report order and measurements, likes, staged charts, partial recovery and face traits.',flush=True)
finally:httpd.shutdown();httpd.server_close()
