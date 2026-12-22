import os,json,time
from pathlib import Path
from playwright.sync_api import sync_playwright
os.environ['PW_TEST_SCREENSHOT_NO_FONTS_READY']='1'
root=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
 page=browser.new_page(viewport={'width':1440,'height':1000});errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8768/?v=submission-v56#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
 assert page.locator('html').get_attribute('data-interface-build')=='56'
 page.wait_for_function("document.querySelector('.connection-strip').dataset.state==='online'",timeout=60000)
 page.locator('#searchModel').select_option('searchapi')
 page.locator('#fileInput').set_input_files(str(root/'data/open_images/images/validation/284279846a791a0d.jpg'))
 start=time.monotonic()
 with page.expect_response(lambda r:r.url.endswith('/search'),timeout=180000) as response:
  page.locator('#searchBtn').click()
 result=response.value;data=result.json();assert result.status==200,(result.status,data.get('detail'))
 page.wait_for_function("document.querySelectorAll('.web-results-section .rank-card').length===6",timeout=30000)
 page.locator('.web-results-section').scroll_into_view_if_needed()
 page.wait_for_function("[...document.querySelectorAll('.web-results-section img')].filter(i=>i.complete&&i.naturalWidth>0).length>=3",timeout=40000)
 if data['search_method']=='related_topic':assert 'description' in page.locator('.web-results-section .face-match-note').inner_text()
 page.locator('.web-results-section').screenshot(path=str(root/'docs/validation/live-browser.png'),style='.site-header{visibility:hidden!important}',timeout=5000)
 assert not errors,errors
 summary={'passed':True,'mocked_endpoints':False,'http':result.status,'web_cards':6,'method':data['search_method'],'provider':data['provider'],'seconds':round(time.monotonic()-start,1),'loaded_photos':page.locator('.web-results-section img').evaluate_all('(imgs)=>imgs.filter(i=>i.complete&&i.naturalWidth>0).length'),'errors':errors}
 (root/'docs/validation/package-live-browser.json').write_text(json.dumps(summary,indent=2),encoding='utf8');print(json.dumps(summary),flush=True)
 browser.close()
