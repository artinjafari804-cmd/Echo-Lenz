"""Inspect the current Studio in a real local Chromium browser."""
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
thread = threading.Thread(target=httpd.serve_forever, daemon=True)
thread.start()
chrome = Path('C:/Program Files/Google/Chrome/Application/chrome.exe')
errors = []
try:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=str(chrome), headless=True,
                                             args=['--no-sandbox', '--disable-gpu'])
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, device_scale_factor=1)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.goto(f'http://127.0.0.1:{port}/?v=idea-v39#studio', wait_until='domcontentloaded', timeout=30000)
        page.locator('#introSkip').click(timeout=10000)
        page.wait_for_timeout(800)
        assert page.locator('#studio').is_visible(), 'Studio did not open'
        assert page.locator('#faceExtraToggle').is_visible(), 'Extra is hidden'
        assert page.locator('#blendDisclosure').is_visible(), 'Blend is hidden'
        assert page.locator('#searchModel option[value="simple"]').count() == 1, 'Local model is missing'
        assert page.locator('#studioAdvanced').count() == 1, 'Advanced settings missing'
        left = page.locator('#studio .search-left').bounding_box()
        right = page.locator('#studio .search-right').bounding_box()
        screenshot = root / 'docs' / 'visual-review-v39.png'
        page.locator('.search-workspace').screenshot(path=str(screenshot))
        page.locator('#faceExtraToggle').click()
        page.wait_for_function("!document.querySelector('.face-pending') && document.querySelector('.face-live-preview')?.width===1024")
        for gender in ('man','woman'):
            page.locator('[data-feature="gender"]').select_option(gender)
            for trait, value in [('face','square'),('skin','#684337'),('eyes','round'),('brows','arched'),('nose','wide'),('mouth','full')]:
                selector = page.locator(f'[data-feature="{trait}"]')
                original = selector.input_value()
                page.wait_for_function("!document.querySelector('.face-pending') && document.querySelector('.face-live-preview')?.getContext('2d').getImageData(60,60,1,1).data[3] === 255")
                before = page.locator('.face-live-preview').evaluate('(c)=>c.toDataURL()')
                print('checking',gender,trait,flush=True)
                selector.select_option(value)
                page.wait_for_function("before => {const c=document.querySelector('.face-live-preview');return !document.querySelector('.face-pending') && c && c.getContext('2d').getImageData(60,60,1,1).data[3]===255 && c.toDataURL()!==before}",arg=before,timeout=5000)
                selector.select_option(original)
        print('Live pixels changed for all six facial controls on both portraits.')
        page.locator('.face-choices button[data-value="square"]').click()
        assert page.locator('[data-feature="face"]').input_value()=='square'
        assert page.locator('.face-choices button[data-value="square"]').get_attribute('aria-pressed')=='true'
        page.locator('.face-choices button[data-value="oval"]').click()
        page.keyboard.press('Escape')
        assert page.locator('#faceExtraPanel').is_hidden()
        page.locator('#faceExtraToggle').click()
        page.locator('#faceExtraPanel').screenshot(path=str(root / 'docs' / 'visual-review-extra-woman-v39.png'))
        page.locator('[data-feature="gender"]').select_option('man')
        page.wait_for_function("!document.querySelector('.face-pending') && document.querySelector('.face-live-preview')?.width===1024")
        page.locator('#faceExtraPanel').screenshot(path=str(root / 'docs' / 'visual-review-extra-man-v39.png'))
        page.locator('.face-zoom').click()
        assert page.locator('.face-zoom').get_attribute('aria-pressed')=='true'
        assert page.locator('.face-preview').evaluate("(p)=>p.classList.contains('face-zoomed')")
        page.locator('#faceExtraPanel').screenshot(path=str(root/'docs'/'visual-review-extra-zoom-v39.png'))
        page.locator('.face-zoom').click()

        page.locator('.face-close').click()
        page.locator('#blendDisclosure > summary').click()
        page.locator('#blendPanel').screenshot(path=str(root / 'docs' / 'visual-review-blend-v39.png'))
        page.locator('#blendDisclosure > summary').click()
        page.evaluate("""() => { const filler=document.createElement('div'); filler.style.height='900px';
            filler.id='layoutTestFiller'; document.querySelector('#resultsContent').append(filler); }""")
        grown_left = page.locator('#studio .search-left').bounding_box()
        grown_right = page.locator('#studio .search-right').bounding_box()
        assert abs(grown_left['height'] - left['height']) < 2, 'Input stretched when Output grew'
        assert grown_right['height'] > right['height'] + 500, 'Output did not grow'
        assert left and right and abs(left['width'] - right['width']) <= 3, (left, right)
        page.route('**/caption', lambda route: route.fulfill(status=200, content_type='application/json',
                                                              body='{"caption":"Car","pending":false}'))
        photo = root / 'data/open_images/images/validation/4fddfe2560cf0975.jpg'
        page.locator('#fileInput').set_input_files(str(photo))
        page.locator('#photoDetails').wait_for(state='visible', timeout=20000)
        page.locator('#blendDisclosure > summary').click()
        import base64,json
        actual_image='data:image/png;base64,'+base64.b64encode((root/'docs/pollinations-live-composition.png').read_bytes()).decode()
        page.route('**/compose-image',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps({'image':actual_image,'mime':'image/png','provider':'pollinations'})))
        page.route('**/search',lambda route:route.fulfill(status=200,content_type='application/json',body='{"results":[],"count":0}'))
        page.locator('#blendFiles').set_input_files([str(photo),str(root/'data/open_images/images/validation/11f399f4aa46b261.jpg')])
        page.wait_for_function("document.querySelectorAll('.blend-thumb').length===2")
        page.locator('#blendPrompt').fill('Put the car on the roof')
        page.locator('#blendRun').click()
        page.locator('#blendGenerated').wait_for(state='visible',timeout=15000)
        assert page.locator('#blendGenerated img').get_attribute('src')==actual_image
        assert page.locator('#blendGenerated a').get_attribute('href')==actual_image
        print('Blend UI displayed and downloaded the recorded live Pollinations result.')
        page.locator('#blendPrompt').fill('Put the car on the roof')
        page.locator('#faceExtraToggle').click()
        page.locator('#faceExtraConsent').check()
        page.locator('.face-close').click()
        page.locator('#studioAdvanced > summary').click()
        page.locator('#clearPhoto').click()
        assert page.locator('#blendDisclosure').get_attribute('open') is None, 'Blend stayed open after Clear'
        assert page.locator('#faceExtraPanel').is_hidden(), 'Extra stayed open after Clear'
        assert not page.locator('#faceExtraConsent').is_checked(), 'Extra consent stayed checked'
        assert page.locator('#blendPrompt').input_value() == '', 'Blend prompt stayed filled'
        assert page.locator('#studioAdvanced').get_attribute('open') is None, 'Advanced settings stayed open'
        assert page.locator('#photoDetails').is_hidden(), 'Selected photo stayed visible'
        assert page.locator('#ideaEffects').is_hidden(), 'Photo effects stayed open'
        assert page.locator('#ideaPhotoMenu').is_hidden(), 'Photo chooser stayed open'
        assert page.locator('#ideaCamera').is_hidden(), 'Camera stayed open'
        assert not page.locator('#internetConsent').is_checked(), 'Web upload consent stayed checked'
        print('screenshot:', screenshot)
        print('input_width:', round(left['width']), 'output_width:', round(right['width']))
        print('page_errors:', errors[:3])
        recorded_hair='data:image/jpeg;base64,'+base64.b64encode((root/'docs/hair-short-live-v36.jpg').read_bytes()).decode()
        page.route('**/face-portrait',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps({'image':recorded_hair,'provider':'pollinations'})))
        page.locator('#faceExtraToggle').click()
        page.locator('#faceExtraConsent').check()
        page.locator('.face-choices button[data-value="short"]').click()
        page.wait_for_function("document.querySelector('.face-preview > img')?.src.startsWith('data:image/')")
        assert page.locator('.face-preview > img').get_attribute('src')==recorded_hair
        page.locator('.face-close').click()
        page.route('**/experimental/local-search',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[{'image_id':'4fddfe2560cf0975','title':'Car','score':.32,'thumbnail_url':'/dataset-image/4fddfe2560cf0975'}]})))
        page.route('https://example.com/house.jpg',lambda route:route.fulfill(status=200,content_type='image/jpeg',body=(root/'data/open_images/images/validation/11f399f4aa46b261.jpg').read_bytes()))
        page.route('**/internet-search',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps({'provider':'searchapi','results':[{'title':'House','thumbnail_url':'https://example.com/house.jpg'}]})))
        page.route('**/semantic-similarity',lambda route:route.fulfill(status=200,content_type='application/json',body=json.dumps({'results':[{'key':'internal:4fddfe2560cf0975','overall':32,'metric':'semantic'},{'key':'internet:0','overall':21,'metric':'semantic'}]})))
        page.locator('#modeText').click()
        page.locator('#textQuery').fill('a photograph of a car')
        page.locator('#searchBtn').click()
        page.locator('.best-crown').wait_for(state='visible',timeout=10000)
        assert page.locator('#internalResultsHeading').is_visible()
        assert page.locator('.visual-similarity').count()==2
        assert page.locator('.is-best-match').get_attribute('data-match-percent')=='32'
        assert page.locator('#resultCounter').inner_text()=='2'
        assert page.locator('#resultsContent > section').first.get_attribute('aria-labelledby')=='internetResultsHeading'
        assert page.locator('.web-results-section .result-source').inner_text()=='SearchAPI'
        assert page.locator('.web-results-section h3').evaluate('(h)=>Number(getComputedStyle(h).fontWeight)')>=750
        input_color=page.locator('#studio .search-left').evaluate("(p)=>getComputedStyle(p,'::before').color")
        output_color=page.locator('#studio .search-right').evaluate("(p)=>getComputedStyle(p,'::before').color")
        assert input_color!=output_color
        page.locator('#resultsContent .rank-photo img').evaluate_all("(images)=>images.forEach(img=>img.loading='eager')")
        page.wait_for_function("[...document.querySelectorAll('#resultsContent .rank-photo img')].every(img=>img.complete && img.naturalWidth>0)")
        page.evaluate('window.scrollTo(0,0)')
        page.screenshot(path=str(root/'docs/results-hierarchy-desktop-v39.png'),full_page=True)

        print('Hair auto-generation, text charts, accepted local rows and Best match passed with recorded/mocked provider responses.')
        for export_format in ('json','txt','html','jpeg'):
            with page.expect_download(timeout=20000) as download:
                page.locator(f'[data-export="{export_format}"]').click()
            artifact=download.value
            assert artifact.failure() is None
            assert artifact.suggested_filename.endswith('.'+export_format)
            assert Path(artifact.path()).stat().st_size>20
        liked=page.locator('[data-result-like]').first
        liked.click()
        assert liked.get_attribute('aria-pressed')=='true'
        page.evaluate("window.print=()=>{window.__printCalled=true}")
        page.locator('[data-export="pdf"]').click()
        page.wait_for_function('window.__printCalled===true',timeout=20000)
        assert page.locator('#echoPrintReport img').count()>0
        print('JSON, TXT, HTML, JPEG downloads, PDF print preparation and likes passed.')
        page.set_viewport_size({'width':390,'height':844})
        page.locator('#studio .search-left').screenshot(path=str(root/'docs/input-mobile-v39.png'))
        page.locator('#studio .search-right').screenshot(path=str(root/'docs/output-mobile-v39.png'))
        page.locator('#faceExtraToggle').click()
        page.locator('#faceExtraPanel').screenshot(path=str(root / 'docs' / 'visual-review-extra-mobile-v39.png'))
        assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'Mobile layout overflows'
        browser.close()
finally:
    httpd.shutdown()
    httpd.server_close()
