"""Real reference-pixel edits; replayed provider response for hairstyle UI only."""
import sys, os, json, threading, base64, hashlib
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
  page=browser.new_page(viewport={'width':1440,'height':1000},accept_downloads=True)
  errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v49#studio',wait_until='domcontentloaded')
  page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.locator('#faceExtraToggle').click()
  def ready():
   page.wait_for_function("document.querySelector('#faceExtraPanel canvas:not(.face-pending)') && !document.querySelector('#faceExtraPanel .face-pending')",timeout=20000)
  def digest():
   ready();return hashlib.sha256(page.locator('#faceExtraPanel canvas').evaluate("n=>n.toDataURL()").encode()).hexdigest()
  def tab(i):page.locator('.face-section-tabs button').nth(i).click()
  def pick(key,value):page.locator(f'[data-face-key={key}] .face-choices button[data-value="{value}"]').click()
  tools=page.locator('.face-edit-tools button')
  baseline=digest();checks=[]
  for section,key,value in [(0,'face','round'),(0,'skin','#684337'),(1,'eyes','round'),(1,'brows','bold'),(1,'nose','wide'),(1,'mouth','full')]:
   tab(section);pick(key,value);assert digest()!=baseline,key
   tools.nth(0).click();assert digest()==baseline,'Undo '+key
   checks.append(key)
  tab(0);pick('gender','man');male=digest();assert male!=baseline
  pick('face','square');assert digest()!=male
  page.screenshot(path=str(root/'docs/face-desktop-v49.png'),timeout=5000)
  tools.nth(2).click();assert page.locator('.face-original-layer').is_visible()
  tools.nth(2).click();assert page.locator('.face-original-layer').count()==0
  with page.expect_download() as download:tools.nth(3).click()
  target=root/'tmp/face-studio-v49.png';download.value.save_as(str(target));assert target.stat().st_size>10000
  tools.nth(1).click();assert digest()==baseline
  calls=[];pending=[]
  page.route('**/face-portrait',lambda r:(calls.append(r.request.post_data_json['features']),pending.append(r)))
  tab(2);pick('hair','curly');pick('hairColor','#656671')
  page.wait_for_timeout(1100);assert calls[-1]['hair']=='curly' and calls[-1]['hairColor']=='#656671'
  data='data:image/jpeg;base64,'+base64.b64encode((root/'docs/hair-curly-silver-live-v37.jpg').read_bytes()).decode()
  for r in list(pending):r.fulfill(status=200,content_type='application/json',body=json.dumps({'image':data,'provider':'pollinations'}))
  pending.clear();page.wait_for_function("document.querySelector('.face-preview-kind').textContent==='AI portrait'")
  tab(1);pick('eyes','round');ready()
  assert page.locator('.face-preview-kind').inner_text()=='Live preview','Stale generated portrait'
  # Reset aborts the queued provider edit, and returns all feature choices to defaults.
  tools.nth(1).click();assert digest()==baseline
  for lang in ['en','ar','fr','hi','zh','es','de']:
   page.locator('.face-close').click();page.locator('#languageSelect').select_option(lang);page.locator('#faceExtraToggle').click()
   assert all(page.locator('.face-section-tabs button').all_text_contents())
  page.locator('.face-close').click();page.locator('#languageSelect').select_option('en');page.locator('#faceExtraToggle').click()
  page.set_viewport_size({'width':390,'height':844});tab(2)
  assert page.locator('#faceExtraPanel').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
  page.screenshot(path=str(root/'docs/face-mobile-v49.png'),timeout=5000)
  page.keyboard.press('Escape');assert page.locator('#faceExtraPanel').is_hidden()
  assert not errors,errors
  (root/'docs/face-validation-v49.json').write_text(json.dumps({'passed':True,'pixel_changes_and_undo':checks,'male_reference':True,'original_comparison':True,'portrait_download':True,'stale_generated_portrait_fixed':True,'hairstyle_payload_verified':calls,'provider_response':'Replayed previously generated portrait; no new provider generation in this UI test','languages':7,'mobile_width':390,'errors':errors},indent=2),encoding='utf8')
  print('PASS face: six pixel edits + Undo, male reference, reset, original, download, hairstyle payload, stale AI preview, seven locales and mobile layout.',flush=True)
  page.unroute_all(behavior='ignoreErrors')
  browser.close()
finally:httpd.shutdown();httpd.server_close()
