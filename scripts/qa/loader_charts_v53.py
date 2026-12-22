"""Verify real SVG fill/empty rendering and the existing six-card chart workflow."""
import sys, os, threading, json
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
from PIL import Image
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
  counts={'nature':10,'fashion':20,'industry':5,'living':35,'food':25,'other':5}
  page.route('**/site-stats',lambda r:r.fulfill(status=200,content_type='application/json',body=json.dumps({'counts':counts,'total':100})))
  page.goto(f'http://127.0.0.1:{port}/?v=idea-v53#studio',wait_until='domcontentloaded')
  page.locator('#introSkip').evaluate('(b)=>b.click()')
  assert page.locator('html').get_attribute('data-interface-build')=='55'
  page.evaluate("document.querySelector('#resultsContent').innerHTML='<div class=search-radar role=status></div>'")
  logo=page.locator('.echo-liquid');logo.wait_for();logo.scroll_into_view_if_needed()
  assert logo.locator('clipPath path').count()==8
  samples={}
  for name,t in [('empty',0),('half',1.75),('full',3.5),('empty_again',6.99)]:
   logo.evaluate('(s,t)=>{s.pauseAnimations();s.setCurrentTime(t)}',t)
   page.wait_for_timeout(60)
   path=root/f'docs/loader-{name}-v53.png';logo.screenshot(path=str(path),timeout=5000)
   with Image.open(path).convert('RGB') as img:
    samples[name]=sum(min(pixel)>220 for pixel in img.getdata())
  assert samples['full']>5000,samples
  assert samples['empty']<samples['full']*.02,samples
  assert samples['empty_again']<samples['full']*.02,samples
  assert samples['full']*.1<samples['half']<samples['full']*.9,samples
  # Looping an exact surface period must not pop at the repeat boundary.
  surface=logo.locator('.liquid-white path animateTransform')
  assert surface.get_attribute('to')=='-120 0'
  assert logo.locator('.liquid-level>animateTransform').get_attribute('values').count('0 55')==2
  page.wait_for_function("document.querySelector('[data-cat=food]').dataset.count==='25'")
  for key,value in counts.items():
   row=page.locator(f'[data-cat={key}]')
   assert float(row.evaluate("n=>n.style.getPropertyValue('--category-percent').replace('%','')"))==value
   assert row.locator('strong').inner_text()==f'{value} · {value}%'
  page.locator('.idea-stat-section').scroll_into_view_if_needed()
  page.screenshot(path=str(root/'docs/statistics-desktop-v53.png'),timeout=5000)
  page.set_viewport_size({'width':390,'height':844})
  assert page.evaluate('document.documentElement.scrollWidth<=innerWidth+1')
  assert page.locator('.idea-stat-section').evaluate('n=>n.scrollWidth<=n.clientWidth+1')
  page.screenshot(path=str(root/'docs/statistics-mobile-v53.png'),timeout=5000)
  reduced=browser.new_page(viewport={'width':1100,'height':900},reduced_motion='reduce')
  reduced.goto(f'http://127.0.0.1:{port}/#studio',wait_until='domcontentloaded')
  reduced.locator('#introSkip').evaluate('(b)=>b.click()')
  reduced.evaluate("document.querySelector('#resultsContent').innerHTML='<div class=search-radar role=status></div>'")
  reduced.locator('.echo-liquid').wait_for()
  assert reduced.locator('.echo-liquid animateTransform').count()==0
  assert not errors,errors
  (root/'docs/loader-charts-validation-v53.json').write_text(json.dumps({'passed':True,'actual_bright_pixel_counts':samples,'statistics_fixture':counts,'mobile_width':390,'reduced_motion':True,'errors':errors},indent=2),encoding='utf8')
  print('PASS actual SVG frames: fully empty / half / fully white / empty; real percentage widths; mobile and reduced motion.',flush=True)
  browser.close()
finally:httpd.shutdown();httpd.server_close()
