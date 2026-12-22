"""End-to-end Extra search in a local Chrome window with configured provider."""
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / 'scripts'))
import server

httpd = ThreadingHTTPServer(('127.0.0.1', 0), server.Handler)
port = httpd.server_address[1]
server.PORT = port
server.ORIGINS = {'null', f'http://127.0.0.1:{port}', f'http://localhost:{port}'}
threading.Thread(target=httpd.serve_forever, daemon=True).start()
errors = []
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',
                                             headless=True, args=['--no-sandbox', '--disable-gpu'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{port}/?v=idea-v27#studio', wait_until='domcontentloaded')
        page.locator('#introSkip').click()
        page.locator('#faceExtraToggle').click()
        page.locator('#faceExtraConsent').check()
        page.locator('#faceExtraSearch').click()
        page.locator('#internetResultsHeading').wait_for(timeout=20000)
        cards = page.locator('#internetResultsHeading').locator('..').locator('.rank-card')
        cards.first.wait_for(timeout=90000)
        count = cards.count()
        assert 1 <= count <= 6, count
        assert page.locator('#textQuery').input_value().startswith('real woman photographic face portrait')
        assert page.locator('#modeText').get_attribute('aria-selected') == 'true'
        assert not errors, errors[:3]
        page.locator('#internetResultsHeading').locator('..').screenshot(
            path=str(root / 'docs' / 'visual-review-face-results-v27.png'))
        print('face_web_results:', count)
        print('page_errors:', errors[:3])
        browser.close()
finally:
    httpd.shutdown()
    httpd.server_close()
