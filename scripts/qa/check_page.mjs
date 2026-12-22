// Execute the actual page scripts against a local DOM, without a browser or remote assets.
import {parseHTML} from './vendor/linkedom.mjs';
import fs from 'node:fs';
import {deflateSync} from 'node:zlib';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {fileURLToPath} from 'node:url';
const html=fs.readFileSync(new URL('../../site/index.html',import.meta.url),'utf8');
const {window}=parseHTML(html),document=window.document;
const live=process.argv.includes('--live');
const timers=new Set(),errors=[],requests=[],captionRequests=[];let randomPhotoCalls=0;
const stored=new Map();const storage={getItem:k=>stored.get(k)||null,setItem:(k,v)=>stored.set(k,v),removeItem:k=>stored.delete(k)};
const context={document,console,URL,Blob,FormData,AbortController,AbortSignal,TextEncoder,TextDecoder,
  Event:window.Event,CustomEvent:window.CustomEvent,HTMLElement:window.HTMLElement,
  localStorage:storage,sessionStorage:storage,location:{protocol:'http:',hostname:'127.0.0.1',origin:'http://127.0.0.1:8765',hash:'#studio'},
  navigator:{language:'en'},performance,innerWidth:1280,innerHeight:900,scrollY:0,
  captionLag:0,imageLag:0,imageLagAfter:0,qualityPattern:'flat',qualityFail:false,matchMedia:()=>({matches:true,addEventListener(){}}),getComputedStyle:()=>({getPropertyValue:()=>'',display:'block'}),
  requestAnimationFrame:()=>0,cancelAnimationFrame(){},scrollTo(){},
  setTimeout:(fn,ms)=>{const t=setTimeout(()=>{try{fn()}catch(e){errors.push(e)}},ms);timers.add(t);return t},clearTimeout,
  queueMicrotask,addEventListener:window.addEventListener.bind(window),removeEventListener:window.removeEventListener.bind(window),
  fetch:async(url,options)=>{
    if(String(url).startsWith('data:'))return fetch(url,options);
    if(String(url).includes('/report-image?')){context.reportImageRequests=(context.reportImageRequests||0)+1;return {ok:true,blob:async()=>new Blob([fixture],{type:'image/png'})};}
    if(String(url).endsWith('/health'))return live?fetch(url,options):{ok:true,json:async()=>({service:'echo-lenz-original-model',build:'random40-varied-2'})};
    if(String(url).endsWith('/random-image')&&!live){randomPhotoCalls++;return {ok:true,json:async()=>({id:String(randomPhotoCalls),title:'Fresh photograph',image:'data:image/jpeg;base64,'+Buffer.concat([fixture,Buffer.from([randomPhotoCalls])]).toString('base64')})};}
    if(String(url).endsWith('/caption')&&!live){let body={};try{body=JSON.parse(options?.body||'{}')}catch{}captionRequests.push(body);const image=String(body.image||'');const text=body.scope==='region'?'A close view of the selected image region.':image.startsWith('data:image/jpeg')?'Discovered '+image.slice(-12):'A blue circle centered on a pale square background.';const payload={ok:true,json:async()=>({caption:text})};const lag=context.captionLag||0;context.captionLag=0;if(lag)return new Promise(resolve=>setTimeout(()=>resolve(payload),lag));return payload;}
    requests.push({url,options});
    if(live)return fetch(url,options);
    return {ok:true,json:async()=>({results:Array.from({length:12},(_,i)=>({title:'Expected image match '+i,thumbnail_url:'https://example.com/thumb-'+i+'.jpg',media_url:'https://example.com/original-'+i+'.jpg',source_page:'https://example.com/result-'+i}))})};
  },
  Image:class {naturalWidth=256;naturalHeight=256;set src(v){const [w,h]=imageSize(v);this.naturalWidth=w;this.naturalHeight=h;const skip=context.imageLagAfter||0;const lag=!skip&&context.imageLag||0;if(skip)context.imageLagAfter--;else if(lag)context.imageLag=0;const fire=()=>this.onload?.();if(lag&&!skip)setTimeout(fire,lag);else queueMicrotask(fire);}},
  FileReader:class {readAsDataURL(blob){blob.arrayBuffer().then(b=>{this.result='data:'+blob.type+';base64,'+Buffer.from(b).toString('base64');this.onload?.()}).catch(e=>this.onerror?.(e))}},
};
context.window=context;context.self=context;
window.HTMLCanvasElement.prototype.getContext=function(){return {fillRect(){},drawImage(){context.reportDraws=(context.reportDraws||0)+1},fillText(){},strokeRect(){},clearRect(){},getImageData:(x,y,w,h)=>{w=w|0;h=h|0;const data=new Uint8ClampedArray(Math.max(0,w)*Math.max(0,h)*4);if(context.qualityFail&&!(w===36&&h===36))throw new Error('pixels');if(w===36&&h===36||context.qualityPattern!=='sharp'){data.fill(128);return {data};}for(let i=0,p=0;i<w*h;i++,p+=4){const on=(((i%w)>>2)^(((i/w)|0)>>2))&1,v=on?20:235;data[p]=data[p+1]=data[p+2]=v;data[p+3]=255;}return {data};}}};
window.HTMLCanvasElement.prototype.toBlob=function(cb,type){cb(new Blob([fixture],{type:type||'image/png'}))};
for(const el of document.querySelectorAll('dialog')){el.showModal=function(){this.open=true};el.close=function(){this.open=false}}
for(const el of document.querySelectorAll('select')){
  let value=el.querySelector('option')?.value||'';
  Object.defineProperty(el,'value',{get:()=>value,set:v=>{value=v},configurable:true});
  Object.defineProperty(el,'selectedOptions',{get:()=>[...el.querySelectorAll('option')].filter(o=>o.value===value),configurable:true});
}
function imageSize(src){const tail=String(src||'').slice(-32);let h=0;for(let i=0;i<tail.length;i++)h=(h+tail.charCodeAt(i)*(i+1))%400;return [960+h,720+(h%180)];}
const qualityValue=name=>document.querySelector(`#queryQuality [data-q="${name}"]`)?.textContent||'';
async function waitForQuality(src){const expected=imageSize(src).join(' × ');const deadline=Date.now()+2000;while(Date.now()<deadline){if(qualityValue('resolution')===expected&&document.querySelector('#queryQualityError').classList.contains('hidden')&&!document.querySelector('#queryQuality').classList.contains('is-loading'))return expected;await new Promise(r=>setTimeout(r,20));}assert.equal(qualityValue('resolution'),expected);return expected;}
function crc32(bytes){let c=0xffffffff;for(const b of bytes){c^=b;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0)}return (c^0xffffffff)>>>0}
function pngChunk(type,bytes){const t=Buffer.from(type),length=Buffer.alloc(4),crc=Buffer.alloc(4);length.writeUInt32BE(bytes.length);crc.writeUInt32BE(crc32(Buffer.concat([t,bytes])));return Buffer.concat([length,t,bytes,crc])}
const pixels=Buffer.alloc(256*(256*3+1));let pi=0;
for(let y=0;y<256;y++){pixels[pi++]=0;for(let x=0;x<256;x++){const r=Math.hypot(x-128,y-128);const color=r<52?[25,42,67]:r<67?[130,135,145]:x>30&&x<225&&y>65&&y<195?[45,45,50]:[235,235,240];for(const c of color)pixels[pi++]=c}}
const ihdr=Buffer.alloc(13);ihdr.writeUInt32BE(256,0);ihdr.writeUInt32BE(256,4);ihdr[8]=8;ihdr[9]=2;
const fixture=Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),pngChunk('IHDR',ihdr),pngChunk('IDAT',deflateSync(pixels)),pngChunk('IEND',Buffer.alloc(0))]);

const sandbox=vm.createContext(context);
try{
  for(const [i,script] of [...document.querySelectorAll('script')].entries()){
    new vm.Script(script.textContent,{filename:'page-script-'+i}).runInContext(sandbox,{timeout:10000});
  }
  assert.equal(document.querySelector('#searchModel').value,'serpapi','Feature initialization completed');
  assert.ok(document.querySelector('#introSplash'),'Opening animation is preserved');
  assert.ok(document.querySelector('#replayOpening'),'Opening animation can be replayed');
  assert.ok(document.querySelector('.studio-visual img[src="/assets/studio-transparent-art.png"]'),'Studio visual is present');
  assert.equal(document.querySelector('#searchModel option[value="serpapi"]').textContent,'SerpApi');
  assert.equal(document.querySelector('#searchModel option[value="searchapi"]').textContent,'SearchAPI');
  const file=new Blob([fixture],{type:'image/png'});file.name='generated-test.png';
  const input=document.querySelector('#fileInput');Object.defineProperty(input,'files',{value:[file],configurable:true});
  input.dispatchEvent(new window.Event('change'));
  await new Promise(r=>setTimeout(r,30));
  assert.equal(document.querySelector('#searchBtn').disabled,false,'Upload enabled search');
  assert.equal(requests.length,0,'No upload without consent');
  const captionDeadline=Date.now()+2000;
  while(Date.now()<captionDeadline&&captionRequests.length<1)await new Promise(r=>setTimeout(r,20));
  assert.equal(captionRequests.length,1,'Uploading an image creates one caption request');
  assert.equal(captionRequests[0].scope,'full');
  assert.ok(String(captionRequests[0].image).startsWith('data:image/'),'Caption uses the uploaded image pixels');
  assert.equal(captionRequests[0].url,undefined,'Caption request has no result URL');
  const preview=document.querySelector('#uploadedPreview'),box=document.querySelector('#uploadCaptionBox'),details=document.querySelector('#photoDetails'),region=document.querySelector('#cropToggle'),mode=document.querySelector('#searchModel');
  assert.equal(box.classList.contains('hidden'),false,'Caption box is visible for the upload');
  assert.equal(document.querySelector('#queryCaption').textContent,'A blue circle centered on a pale square background.');
  assert.equal(preview.contains(box),false,'Caption box is outside the image preview');
  assert.equal(box.querySelector('.caption-label').textContent,'Caption');
  assert.equal(document.querySelector('.search-left').contains(box),false,'Caption box is outside the upload box');
  const order=[...document.querySelectorAll('#uploadedPreview,#photoDetails,#cropToggle,#searchModel,#uploadCaptionBox')].map(node=>node.id);
  assert.deepEqual(order,['uploadedPreview','photoDetails','cropToggle','searchModel','uploadCaptionBox'],'Caption sits below the complete upload box');
  assert.equal(document.querySelector('#resultsContent').contains(box),false);
  const uploadedQuality=await waitForQuality(captionRequests[0].image);
  assert.equal(qualityValue('overall'),'Poor','A featureless image is not rated high quality');
  assert.equal(qualityValue('sharpness'),'Poor');
  assert.equal(qualityValue('lighting'),'Excellent');
  assert.equal(qualityValue('blur'),'High');
  assert.equal(document.querySelector('#queryQualityError').classList.contains('hidden'),true);
  assert.deepEqual([...box.querySelectorAll('.caption-label')].map(node=>node.textContent),['Caption','Image quality']);
  assert.deepEqual([...box.children].map(node=>node.tagName),['H3','P','HR','SECTION']);
  assert.match(box.querySelector('.quality-note').textContent,/does not rate how appealing/);
  assert.equal(box.contains(document.querySelector('#imageQuality')),true,'Image Quality stays inside the Caption card');
  window.HTMLCanvasElement.prototype.toDataURL=function(){return 'data:image/png;base64,cmVnaW9u'};
  document.querySelector('#centerCrop').dispatchEvent(new window.Event('click'));
  const regionDeadline=Date.now()+2000;
  while(Date.now()<regionDeadline&&(captionRequests.length<2||document.querySelector('#queryCaption').textContent==='Generating caption…'))await new Promise(r=>setTimeout(r,20));
  assert.equal(captionRequests.length,2,'A selected region updates the same caption');
  assert.equal(captionRequests[1].scope,'region');
  assert.ok(String(captionRequests[1].image).startsWith('data:image/'));
  assert.equal(captionRequests[1].url,undefined);
  assert.equal(document.querySelectorAll('#uploadCaptionBox').length,1);
  assert.equal(document.querySelector('#queryCaption').textContent,'A close view of the selected image region.');
  const regionQuality=await waitForQuality(captionRequests[1].image);
  assert.notEqual(regionQuality,uploadedQuality,'A selected region updates the quality assessment');
  document.querySelector('#cropReset').dispatchEvent(new window.Event('click'));
  await waitForQuality(captionRequests[0].image);
  assert.equal(qualityValue('resolution'),uploadedQuality,'Restoring the full image restores its quality assessment');
  assert.equal(captionRequests.length,2,'Returning to the full image reuses its caption');
  assert.equal(document.querySelector('#queryCaption').textContent,'A blue circle centered on a pale square background.');
  const consent=document.querySelector('#internetConsent');document.querySelector('#searchBtn').dispatchEvent(new window.Event('click'));
  const deadline=Date.now()+(live?155000:3000);
  while(Date.now()<deadline){
    await new Promise(r=>setTimeout(r,100));
    if(requests.length&&document.querySelector('#resultsContent').getAttribute('aria-busy')!=='true')break;
  }
  assert.equal(requests.length,1,'Uploaded image generated one request');
  const payload=JSON.parse(requests[0].options.body);assert.equal(payload.mode,'full');assert.equal(payload.consent,true);assert.equal(payload.provider,'serpapi');assert.ok(payload.image.startsWith('data:image/png;base64,'));
  const cards=document.querySelectorAll('#resultsContent article');
  assert.ok(cards.length>0,document.querySelector('#resultsContent').textContent);
  assert.ok(document.querySelector('#resultsContent img')?.getAttribute('src'),'Result images rendered');
  assert.ok(cards.length<=6,'Maximum six result cards');
  assert.equal(captionRequests.length,2,'Search does not caption result images');
  assert.ok(captionRequests.every(body=>body.url===undefined&&String(body.image).startsWith('data:image/')),'Only uploaded image data is captioned');
  assert.equal(document.querySelectorAll('#resultsContent .upload-caption-box, #resultsContent .caption-box, #resultsContent .result-caption, #resultsContent [data-caption-for], #resultsContent .image-quality, #resultsContent .quality-divider').length,0,'Result cards have no caption boxes');
  if(!live)assert.equal(cards.length,6,'Twelve provider results are capped at six');
  let like=document.querySelector('#resultsContent [data-result-like]');
  assert.ok(like,'Every result has a like button');
  assert.equal(document.querySelectorAll('#resultsContent [data-result-like]').length,cards.length);
  assert.equal(like.getAttribute('aria-pressed'),'false');
  like.dispatchEvent(new window.Event('click',{bubbles:true}));
  assert.equal(like.getAttribute('aria-pressed'),'true');
  assert.equal(JSON.parse(storage.getItem('echolenz-result-likes')).length,1);
  document.querySelector('#savedResultsView').dispatchEvent(new window.Event('click'));
  assert.equal(document.querySelectorAll('#resultsContent article').length,1,'Likes view shows selected image only');
  assert.equal(document.querySelector('#savedCount').textContent,'1');
  assert.equal(JSON.parse(storage.getItem('echolenz-liked-images')).length,1);
  const downloads=[];const originalURL=URL.createObjectURL;URL.createObjectURL=blob=>{downloads.push(blob);return originalURL(blob)};
  document.querySelector('[data-export="html"]').dispatchEvent(new window.Event('click'));
  await new Promise(r=>setTimeout(r,10));assert.match(await downloads.at(-1).text(),/<img[^>]+src=/,'HTML report includes image');
  const beforeJpegDraws=context.reportDraws||0;
  document.querySelector('[data-export="jpeg"]').dispatchEvent(new window.Event('click'));
  await new Promise(r=>setTimeout(r,60));assert.equal(downloads.at(-1).type,'image/jpeg','JPEG report downloads as an image');
  assert.ok((context.reportDraws||0)>beforeJpegDraws,'JPEG report draws the reference or result image');
  assert.ok((context.reportImageRequests||0)>=1,'JPEG report fetches a result image through the local image route');
  document.querySelector('[data-export="json"]').dispatchEvent(new window.Event('click'));
  await new Promise(r=>setTimeout(r,10));assert.equal(JSON.parse(await downloads.at(-1).text()).results.length,1,'JSON includes liked result');
  document.querySelector('[data-export="txt"]').dispatchEvent(new window.Event('click'));
  await new Promise(r=>setTimeout(r,10));assert.match(await downloads.at(-1).text(),/Expected image match/,'TXT includes liked result');
  let prints=0;context.print=()=>{prints++};
  document.querySelector('[data-export="pdf"]').dispatchEvent(new window.Event('click'));
  const printImages=document.querySelectorAll('#echoPrintReport img');assert.equal(printImages.length,1,'PDF report includes liked photo');
  for(const img of printImages)img.dispatchEvent(new window.Event('load'));
  await new Promise(r=>setTimeout(r,20));assert.equal(prints,1,'Printing waits for report images');
  URL.createObjectURL=originalURL;

  const language=document.querySelector('#languageSelect');language.value='fr';language.dispatchEvent(new window.Event('change'));
  language.value='en';language.dispatchEvent(new window.Event('change'));
  assert.equal(document.querySelector('#randomDiscover [data-i="randomAction"]').textContent,'Try random picture');
  language.value='fr';language.dispatchEvent(new window.Event('change'));
  assert.equal(document.querySelector('#searchModel option[value="serpapi"]').textContent,'SerpApi');
  assert.equal(document.querySelector('#searchModel option[value="searchapi"]').textContent,'SearchAPI');
  assert.equal(document.querySelector('#uploadCaptionBox [data-i="captionTitle"]').textContent,'Légende de l’image');
  assert.equal(qualityValue('overall'),'Faible','Quality grade follows the selected language');
  assert.ok(captionRequests.some(body=>body.language==='fr'),'Caption is requested in French after switching language');
  like=document.querySelector('#resultsContent [data-result-like]');
  assert.equal(like.getAttribute('aria-pressed'),'true','Like survives re-render');
  assert.match(like.textContent,/Aimé/,'Like text is translated');
  like.dispatchEvent(new window.Event('click',{bubbles:true}));
  assert.equal(like.getAttribute('aria-pressed'),'false');
  assert.equal(JSON.parse(storage.getItem('echolenz-result-likes')).length,0);
  assert.equal(document.querySelectorAll('#resultsContent article').length,0,'Unlike removes photo from Likes view');
  document.querySelector('#allResultsView').dispatchEvent(new window.Event('click'));
  language.value='en';language.dispatchEvent(new window.Event('change'));
  if(!live){
    const beforeFallback=requests.length;
    document.querySelector('#searchModel').value='serpapi';
    document.querySelector('#searchModel').dispatchEvent(new window.Event('change'));
    document.querySelector('#searchBtn').dispatchEvent(new window.Event('click'));
    await new Promise(r=>setTimeout(r,50));
    assert.equal(document.querySelector('#searchModel').value,'serpapi','SerpApi selection does not switch provider');
    assert.equal(requests.length,beforeFallback+1,'SerpApi issues only one request');
    assert.equal(JSON.parse(requests.at(-1).options.body).provider,'serpapi');
    assert.equal(JSON.parse(requests.at(-1).options.body).mode,'full');
    assert.equal(document.querySelectorAll('#resultsContent article').length,6);
  }


  if(!live){
    const beforeDemo=requests.length;consent.checked=false;
    document.querySelector('#randomDiscover').dispatchEvent(new window.Event('click'));
    for(let i=0;i<50&&document.querySelector('#randomDiscover').disabled;i++)await new Promise(r=>setTimeout(r,20));
    assert.equal(requests.length,beforeDemo+1,'Random discovery sends exactly one search');
    assert.equal(document.querySelector('#searchModel').value,'serpapi','Random discovery does not switch provider');
    assert.equal(JSON.parse(requests.at(-1).options.body).provider,'serpapi','Selected SerpApi handles the discovery search');
    assert.equal(document.querySelectorAll('#resultsContent article').length,6,'Random sample results displayed');
    assert.equal(consent.checked,false,'Demo does not authorize later private uploads');
    const first=JSON.parse(requests.at(-1).options.body).image;
    const discoveryCaptions=()=>captionRequests.filter(body=>String(body.image||'').startsWith('data:image/jpeg')&&body.scope==='full');
    const waitForCaption=async expected=>{const deadline=Date.now()+2000;let text='';while(Date.now()<deadline){text=document.querySelector('#queryCaption').textContent;if(text===expected&&!document.querySelector('#uploadCaptionBox').classList.contains('hidden'))return;await new Promise(r=>setTimeout(r,20));}assert.equal(text,expected);};
    await waitForCaption('Discovered '+discoveryCaptions()[0].image.slice(-12));
    const firstQuality=await waitForQuality(discoveryCaptions()[0].image);
    assert.equal(qualityValue('overall'),'Poor');
    assert.equal(document.querySelector('#queryCaption').textContent.startsWith('Discovered '),true);
    assert.equal(discoveryCaptions().length,1,'The first random image is captioned');
    assert.equal(discoveryCaptions()[0].url,undefined);
    context.qualityPattern='sharp';
    document.querySelector('#searchModel').value='searchapi';
    document.querySelector('#searchModel').dispatchEvent(new window.Event('change'));
    document.querySelector('#randomDiscover').dispatchEvent(new window.Event('click'));
    for(let i=0;i<50&&document.querySelector('#randomDiscover').disabled;i++)await new Promise(r=>setTimeout(r,20));
    assert.equal(requests.length,beforeDemo+2);assert.equal(randomPhotoCalls,2,'Every discovery fetches a new online photograph');
    assert.equal(document.querySelector('#searchModel').value,'searchapi','Random discovery keeps SearchAPI selected');
    assert.equal(JSON.parse(requests.at(-1).options.body).provider,'searchapi','Selected SearchAPI handles the discovery search');
    assert.notEqual(JSON.parse(requests.at(-1).options.body).image,first,'Consecutive discoveries use different samples');
    await waitForCaption('Discovered '+discoveryCaptions()[1].image.slice(-12));
    const secondQuality=await waitForQuality(discoveryCaptions()[1].image);
    assert.notEqual(secondQuality,firstQuality,'A second random image updates the quality assessment');
    assert.equal(qualityValue('overall'),'Excellent');
    assert.equal(qualityValue('sharpness'),'Excellent');
    assert.equal(qualityValue('lighting'),'Excellent');
    assert.equal(qualityValue('blur'),'Low');
    assert.equal(discoveryCaptions().length,2,'A second random image replaces the caption');
    assert.notEqual(discoveryCaptions()[0].image,discoveryCaptions()[1].image);
    context.captionLag=300;
    context.imageLag=300;
    context.imageLagAfter=1;
    document.querySelector('#randomDiscover').dispatchEvent(new window.Event('click'));
    for(let i=0;i<50&&document.querySelector('#randomDiscover').disabled;i++)await new Promise(r=>setTimeout(r,20));
    assert.equal(document.querySelector('#queryCaption').textContent,'Generating caption…','A new discovery shows the loading state');
    const slowKey=document.querySelector('#queryCaption').dataset.captionFor;
    context.captionLag=0;
    document.querySelector('#randomDiscover').dispatchEvent(new window.Event('click'));
    for(let i=0;i<50&&document.querySelector('#randomDiscover').disabled;i++)await new Promise(r=>setTimeout(r,20));
    const latestKey=document.querySelector('#queryCaption').dataset.captionFor;
    const latestQuality=document.querySelector('#imageQuality').dataset.qualityFor;
    assert.notEqual(latestKey,slowKey,'A newer discovery replaces the caption target before the older response returns');
    assert.notEqual(latestQuality,slowKey,'A newer discovery replaces the quality target before the older response returns');
    const latestText='Discovered '+latestKey.slice(-12);
    await waitForCaption(latestText);
    const settledQuality=await waitForQuality(document.querySelector('#previewImg').src);
    await new Promise(r=>setTimeout(r,400));
    assert.equal(document.querySelector('#queryCaption').textContent,latestText,'An older discovery response does not replace the latest caption');
    assert.equal(document.querySelector('#queryCaption').dataset.captionFor,latestKey);
    assert.equal(qualityValue('resolution'),settledQuality,'An older quality result does not replace the latest assessment');
    assert.equal(document.querySelector('#imageQuality').dataset.qualityFor,latestQuality);
    const latestRequest=discoveryCaptions().find(body=>body.image.endsWith(latestKey.slice(-12)));
    assert.ok(latestRequest,'The newest random image is captioned');
    assert.equal(latestRequest.url,undefined);
    context.qualityFail=true;
    document.querySelector('#randomDiscover').dispatchEvent(new window.Event('click'));
    for(let i=0;i<50&&document.querySelector('#randomDiscover').disabled;i++)await new Promise(r=>setTimeout(r,20));
    const failedCaption=document.querySelector('#queryCaption').textContent;
    assert.match(failedCaption,/^Discovered /);
    const errorDeadline=Date.now()+2000;
    while(Date.now()<errorDeadline&&document.querySelector('#queryQualityError').classList.contains('hidden'))await new Promise(r=>setTimeout(r,20));
    assert.equal(document.querySelector('#queryQualityError').classList.contains('hidden'),false,'A failed assessment does not hide the caption');
    assert.equal(document.querySelector('#queryQualityError').textContent,'Image quality unavailable.');
    assert.equal(document.querySelector('#queryCaption').textContent,failedCaption);
    assert.equal(document.querySelector('#uploadCaptionBox').classList.contains('hidden'),false);
    context.qualityFail=false;
    document.querySelector('#clearPhoto').dispatchEvent(new window.Event('click'));
    assert.equal(document.querySelector('#uploadCaptionBox').classList.contains('hidden'),true,'Clearing the image hides the caption');
    assert.equal(document.querySelector('#queryCaption').textContent,'');
    assert.equal(qualityValue('overall'),'');
    assert.equal(qualityValue('resolution'),'');
    assert.equal(qualityValue('sharpness'),'');
    assert.equal(qualityValue('lighting'),'');
    assert.equal(qualityValue('blur'),'');
    assert.equal(document.querySelector('#queryQualityError').classList.contains('hidden'),true);
    assert.equal(document.querySelector('#imageQuality').dataset.qualityFor,undefined);
    assert.equal(document.querySelectorAll('#resultsContent .upload-caption-box, #resultsContent .caption-box, #resultsContent .result-caption, #resultsContent [data-caption-for], #resultsContent .image-quality, #resultsContent .quality-divider').length,0,'Result cards have no caption boxes');
  }
  assert.equal(errors.length,0,errors.map(e=>e.stack).join('\n'));
  console.log(JSON.stringify({page_initialized:true,uploaded_via_ui:true,live_provider:live,result_cards:cards.length,image_elements:document.querySelectorAll('#resultsContent img').length,like_toggle_and_persistence:true,result_limit:6}));
}finally{for(const t of timers)clearTimeout(t)}



