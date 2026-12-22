"""Render the actual liquid logo with the bundled font for visual review."""
import sys,os,threading
from pathlib import Path
from http.server import ThreadingHTTPServer
from playwright.sync_api import sync_playwright
os.environ['PW_TEST_SCREENSHOT_NO_FONTS_READY']='1'
root=Path(__file__).resolve().parents[2];sys.path.insert(0,str(root/'scripts'));import server
httpd=ThreadingHTTPServer(('127.0.0.1',0),server.Handler);port=httpd.server_port;server.PORT=port;server.ORIGINS={f'http://127.0.0.1:{port}'};threading.Thread(target=httpd.serve_forever,daemon=True).start()
try:
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
  page=browser.new_page(viewport={'width':1440,'height':1000});page.goto(f'http://127.0.0.1:{port}/#studio',wait_until='domcontentloaded');page.locator('#introSkip').evaluate('(b)=>b.click()')
  page.evaluate("document.querySelector('#resultsContent').innerHTML='<div class=search-radar role=status></div>'")
  logo=page.locator('.echo-liquid');logo.wait_for();logo.scroll_into_view_if_needed();page.wait_for_function("document.fonts.check('40px \"Echo Display\"')");page.wait_for_timeout(2400)
  page.screenshot(path=str(root/'docs/liquid-font-review-v46.png'),clip=logo.bounding_box(),timeout=5000)
  print('Liquid preview saved with bundled Changa One Italic.',flush=True);browser.close()
finally:httpd.shutdown();httpd.server_close()
