from pathlib import Path
from playwright.sync_api import sync_playwright
root=Path(__file__).resolve().parents[2]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='C:/Program Files/Google/Chrome/Application/chrome.exe',headless=True)
 page=b.new_page(viewport={'width':1400,'height':1000})
 errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
 page.goto('http://127.0.0.1:8767/#studio',wait_until='domcontentloaded')
 page.locator('#introSkip').evaluate('(e)=>e.click()')
 page.locator('#faceExtraToggle').click(force=True)
 page.wait_for_function("document.querySelector('.face-preview canvas')?.dataset.previewKind==='illustration'")
 result=page.evaluate("""async()=>{
 const base={gender:'woman',face:'oval',skin:'#f3c4a4',eyes:'almond',brows:'soft',nose:'small',mouth:'soft',hair:'long',hairColor:'#211b29',eyeColor:'any',hairTexture:'any',expression:'any'};
 const canvas=document.createElement('canvas');document.body.append(canvas);
 const hash=()=>{let h=2166136261;for(const byte of canvas.getContext('2d').getImageData(0,0,canvas.width,canvas.height).data)h=Math.imul(h^byte,16777619);return h>>>0};
 const result={};for(const select of document.querySelectorAll('.face-extra-grid select')){const key=select.dataset.feature,values=[...select.options].map(o=>o.value),seen=[];for(const value of values){await echoDrawPortrait(canvas,{...base,[key]:value});seen.push(hash())}result[key]=new Set(seen).size}canvas.remove();return result;
 }""")
 for key,count in result.items():assert count>=2,(key,count)
 page.locator('#face-section-2').click()
 page.locator('[data-face-key="hair"] [data-value="curly"]').click()
 page.wait_for_function("JSON.parse(document.querySelector('.face-preview canvas:not(.face-pending)').dataset.renderedFeatures).hair==='curly'")
 page.locator('.face-preview').screenshot(path=str(root/'docs/live-face-curly.png'))
 page.set_viewport_size({'width':390,'height':844})
 assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
 assert not errors,errors
 print('PASS: all 12 controls change rendered pixels; Curly click applies; mobile; no JS errors',result)
 b.close()
