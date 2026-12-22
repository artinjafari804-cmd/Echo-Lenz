import json,time,os,shutil
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[2]
os.environ['PW_TEST_SCREENSHOT_NO_FONTS_READY']='1'
photo=ROOT/'data/open_images/images/validation/601f47f5b112ecf9.jpg'
with sync_playwright() as pw:
 browser=pw.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
 context=browser.new_context(viewport={'width':1440,'height':1000},permissions=['geolocation'],geolocation={'latitude':51.5135,'longitude':-0.127,'accuracy':25});page=context.new_page();errors=[];responses=[]
 page.on('pageerror',lambda e:errors.append(str(e)))
 def response(r):
  if any(r.url.endswith(x) for x in ['/experimental/local-search','/search','/experimental/visual-similarity']):
   try:
    data=r.json();responses.append({'endpoint':r.url.rsplit('/',1)[-1],'http':r.status,'data':data});print('RESPONSE',r.url.rsplit('/',1)[-1],r.status,flush=True)
   except Exception:pass
 page.on('response',response)
 page.goto('http://127.0.0.1:8767/?v=chart-photo-test#studio',wait_until='domcontentloaded',timeout=20000)
 page.locator('#introSkip').evaluate('(b)=>b.click()')
 page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'",timeout=15000)
 page.locator('#regionLocation').click()
 page.locator('#fileInput').set_input_files(str(photo))
 if page.locator('#internetConsent').is_visible():page.locator('#internetConsent').check()
 page.locator('#searchBtn').click();start=time.monotonic();cards=[]
 while time.monotonic()-start<170:
  page.wait_for_timeout(1000)
  cards=page.locator('.rank-card').evaluate_all("cards=>cards.map(c=>({text:c.innerText.slice(0,160),metrics:[...c.querySelectorAll('.visual-metric')].map(m=>({kind:m.dataset.metric,value:m.dataset.value,pending:m.dataset.pending}))}))")
  complete=[c for c in cards if len(c['metrics'])>=3 and all(m['value']!='' and m['pending']!='true' for m in c['metrics'])]
  if cards and all(c['metrics'] and all(m['pending']!='true' for m in c['metrics']) for c in cards) and page.locator('.regional-place').count():break
  if int(time.monotonic()-start)%30==0:print('Waiting for real chart measurements',len(cards),flush=True)
 complete=[c for c in cards if len(c['metrics'])>=3 and all(m['value']!='' and m['pending']!='true' for m in c['metrics'])]
 summary={'caption':page.locator('#queryCaption').inner_text(),'caption_data':page.locator('#queryCaption').evaluate('(n)=>({...n.dataset})'),'places':page.locator('.regional-place').count(),'location_test':'Simulated London coordinate; real places API; not photo GPS','complete_cards':complete,'cards':cards,'seconds':round(time.monotonic()-start,1),'errors':errors,'responses':responses,'mocked':False}
 (ROOT/'docs/live-cafe-all-features.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
 if complete:
  matches=page.locator('.rank-card').filter(has=page.locator('.visual-metric[role=none]'))
  chosen=page.locator('.rank-card').nth(cards.index(complete[0]));chosen.scroll_into_view_if_needed();chosen.screenshot(path=str(ROOT/'docs/live-cafe-all-features-card.png'));page.locator('#queryCaption').scroll_into_view_if_needed();page.screenshot(path=str(ROOT/'docs/live-cafe-all-features.png'))
  shutil.copy2(photo,ROOT.parent/'Echo Lenz - Simple Cafe.jpg')
 print(json.dumps({'complete_cards':len(complete),'cards':cards,'caption':summary['caption'],'caption_data':summary['caption_data'],'places':summary['places'],'errors':errors,'seconds':summary['seconds']}),flush=True)
 browser.close()
