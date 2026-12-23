/* Browser search for the public Echo Lenz Studio. No queries are uploaded. */
(() => {
  'use strict';
  const base = new URL('./', location.href);
  const local = file => new URL(file, base).href;
  const fa = () => document.documentElement.lang === 'fa';
  const say = (en, persian) => fa() ? persian : en;
  const memory = new Map();
  function cached(key, create) {
    if (!memory.has(key)) memory.set(key, create().catch(err => { memory.delete(key); throw err; }));
    return memory.get(key);
  }
  async function load(name) {
    return cached(name, async () => {
      const response = await fetch(local('assets/catalog/' + name));
      if (!response.ok) throw Error('Index not available');
      if (name.endsWith('.json')) return response.json();
      const raw = await response.arrayBuffer();
      return name === 'visual.dat' ? new Uint8Array(raw) : new Int8Array(raw);
    });
  }
  const translations = {
    'گربه':'cat','بچه‌گربه':'kitten','سگ':'dog','توله':'puppy','اسب':'horse','خرگوش':'rabbit',
    'شیر':'lion','فیل':'elephant','زرافه':'giraffe','گاو':'cow','ماهی':'fish','پرنده':'bird',
    'پروانه':'butterfly','خرس':'bear','ببر':'tiger','گوسفند':'sheep','حیوان':'animal',
    'مبل':'couch','صندلی':'chair','میز':'table','تخت':'bed','خانه':'house','اتاق':'room',
    'ماشین':'car','خودرو':'car','اتومبیل':'car','موتور':'motorcycle','دوچرخه':'bicycle','هواپیما':'airplane',
    'قطار':'train','کامیون':'truck','کشتی':'ship','قایق':'boat','اتوبوس':'bus','جاده':'road',
    'دوربین':'camera','لنز':'lens','قهوه':'coffee','فنجان':'cup','کتاب':'book','تلفن':'phone',
    'گوشی':'phone','کامپیوتر':'computer','لپتاپ':'laptop','ساعت':'watch','توپ':'ball',
    'سفید':'white','قرمز':'red','سیاه':'black','مشکی':'black','سبز':'green','آبی':'blue',
    'نارنجی':'orange','زرد':'yellow','بنفش':'purple','صورتی':'pink','قهوه‌ای':'brown',
    'درخت':'tree','غروب':'sunset','گل':'flower','جنگل':'forest','برف':'snow','دریا':'sea',
    'طبیعت':'nature','آسمان':'sky','ساحل':'beach','کوه':'mountain','رودخانه':'river','آب':'water',
    'ابر':'cloud','خیابان':'street','شهر':'city','ساختمان':'building','برج':'tower','پل':'bridge',
    'غذا':'food','سیب':'apple','میوه':'fruit','پیتزا':'pizza','کیک':'cake','کفش':'shoe','لباس':'clothing',
    'آدم':'person','انسان':'person','مرد':'man','زن':'woman','کودک':'child','بچه':'child',
    'روی':'on','کنار':'near','داخل':'in','با':'with','و':'and','یک':'a','عکس':'photo',
    'تصویر':'image','از':'of','در':'in','کوچک':'small','بزرگ':'large'
  };
  const clean = text => String(text).toLowerCase().replace(/ي/g,'ی').replace(/ك/g,'ک')
    .replace(/[^\p{L}\p{N}\u200c]+/gu,' ').trim();
  const translated = text => clean(text).split(' ').map(w => translations[w] || w).join(' ');
  const ignore = new Set('a an of and from or in the on with at by to me find near is show photo image pictures picture images'.split(' '));
  const groups = [['couch','sofa','loveseat'],['car','automobile','vehicle'],['cat','kitten','cats'],['dog','puppy','dogs'],
    ['bike','bicycle'],['plane','aircraft','airplane'],['ocean','sea'],['phone','smartphone','mobile phone']];
  function lexical(db, text) {
    const words = translated(text).split(' ').filter(w => w && !ignore.has(w)).slice(0,20);
    const variants = words.map(w => {
      const singular = w.length > 3 && w.endsWith('s') ? w.slice(0,-1) : w;
      return [...new Set([w, singular, ...(groups.find(g => g.includes(singular)) || [])])];
    });
    const tags = db.labels.map(clean);
    const hits = variants.map(options => tags.map(t => {
      const index = options.indexOf(t);
      if (index >= 0) return index === 0 ? 1 : .85;
      return options.some(w => (' '+t+' ').includes(' '+w+' ')) ? .7 : 0;
    }));
    const counts = hits.map(() => 0);
    const matrix = db.rows.map(([,labels,,,title]) => {
      const caption = ' '+ clean(title)+' ';
      return hits.map((hit,j) => {
        let v = 0;
        for (const id of labels) v = Math.max(v,hit[id]);
        if (!v && variants[j].some(w => caption.includes(' '+w+' '))) v=.55;
        if (v) counts[j]++;
        return v;
      });
    });
    const weight = counts.map((n,j) => (/^(red|white|black|green|yellow|blue|small|large|pink|brown|purple)$/.test(words[j]) ? .33 : 1)
      * Math.log(2 + db.rows.length / Math.max(1,n)));
    const denom = weight.reduce((a,b)=>a+b,0) || 1;
    return matrix.map(line => line.reduce((s,n,j)=>s+n*weight[j],0) / denom);
  }
  async function picture(src) {
    if (!/^data:image\/(jpeg|webp|png|jpg);base64,/i.test(src) && !src.startsWith(local('assets/'))) throw Error('Unsupported image');
    const img = new Image();
    img.src=src;
    await img.decode();
    return img;
  }
  function canvas(w,h) {
    const c=document.createElement('canvas');
    c.width=w; c.height=h;
    return c;
  }
  async function signature(src) {
    const ctx = canvas(8,8).getContext('2d');
    ctx.imageSmoothingQuality='high';
    ctx.drawImage(await picture(src),0,0,8,8);
    return ctx.getImageData(0,0,8,8).data.filter((_,i)=>i%4!==3);
  }
  function visual(src, data, i) {
    const offset=i*192;
    let dist=0, edges=0;
    for(let j=0;j<192;j++) {
      const d=src[j]-data[offset+j];
      dist+=d*d;
      if(j>=24) edges+=Math.abs(d-src[j-24]+data[offset+j-24]);
      if(j%24>=3) edges+=Math.abs(d-src[j-3]+data[offset+j-3]);
    }
    return Math.max(0,1-.75*Math.sqrt(dist/192)/255-.25*edges/(336*510));
  }
  function cosine(a, index, i) {
    let cross=0,norm=0,q=0;
    for(let j=0,k=i*a.length;j<a.length;j++,k++){
      cross+=a[j]*index[k]; norm+=index[k]**2; q+=a[j]**2;
    }
    return cross / (Math.sqrt(norm*q)||1);
  }
  async function downloadDino() {
    const response=await fetch(local('assets/catalog/dinov2-small.onnx'));
    if(!response.ok)throw Error('DINOv2 failed to load');
    if(!response.body)return new Uint8Array(await response.arrayBuffer());
    const reader=response.body.getReader(), chunks=[];
    let received=0;
    while(true){
      const {done,value}=await reader.read();
      if(done)break;
      received+=value.byteLength;
      chunks.push(value);
      const progress=byId('modelProgress');
      if(progress)progress.textContent='DINOv2 · '+(received/1e6).toFixed(1)+' / 24.9 MB';
    }
    const bytes=new Uint8Array(received);
    let offset=0;
    for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}
    return bytes;
  }
  async function localDino() {
    const ort = await import('./ort/ort.wasm.min.mjs');
    ort.env.wasm.numThreads=1;
    ort.env.wasm.wasmPaths=local('assets/ort/');
    const session=await ort.InferenceSession.create(await downloadDino(),{executionProviders:['wasm']});
    return async src=>{
      const img=await picture(src);
      const side=Math.min(img.width,img.height)*224/256;
      const ctx=canvas(224,224).getContext('2d');
      ctx.imageSmoothingQuality='high';
      ctx.drawImage(img,(img.width-side)/2,(img.height-side)/2,side,side,0,0,224,224);
      const pixels=ctx.getImageData(0,0,224,224).data;
      const size=224*224, x=new Float32Array(size*3);
      for(let c=0;c<3;c++){
        const mean=[.485,.456,.406][c],std=[.229,.224,.225][c];
        for(let i=0;i<size;i++) x[c*size+i]=(pixels[i*4+c]/255-mean)/std;
      }
      const result=await session.run({image:new ort.Tensor('float32',x,[1,3,224,224])});
      return result.embedding.data;
    };
  }
  async function encoder(type) {
    return cached('model-'+type,async()=>{
      if(type==='dino')return localDino();
      const lib=await import('https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.8.1/dist/transformers.min.js');
      lib.env.allowLocalModels=false;
      lib.env.backends.onnx.wasm.numThreads=1;
      const repo='onnx-community/CLIP-ViT-B-32-laion2B-s34B-b79K-ONNX';
      const opt={revision:'de693d0c5a5b263ae94ece9bf751e0cda14305d8'};
      const [model,processor,tokenizer]=await Promise.all([
        lib.AutoModel.from_pretrained(repo,{...opt,device:'wasm',dtype:'q8'}),
        lib.AutoProcessor.from_pretrained(repo,opt),lib.AutoTokenizer.from_pretrained(repo,opt)]);
      return async (src,text)=>{
        const input=src?await lib.RawImage.fromURL(src):new lib.RawImage(new Uint8ClampedArray(3),1,1,3);
        const pixels=await processor(input);
        const tokens=tokenizer(translated(text||'photo'),{padding:true,truncation:true,max_length:77});
        const output=await model({...pixels,...tokens});
        const data=(src?output.image_embeds:output.text_embeds).data;
        if(data.length!==512||!data.every(Number.isFinite))throw Error('Invalid model output');
        return data;
      };
    });
  }
  function byId(id){return document.getElementById(id);}
  function modeLabel(key) {
    const labels={quick:say('Labels & visual layout','برچسب و چیدمان تصویر'),clip:'OpenCLIP',dino:'DINOv2'};
    return labels[key];
  }
  async function search(body,signal) {
    const db=await load('index.json');
    const sources=body.images?.length?body.images.map(x=>x.data||x):body.image?[body.image]:[];
    const text=body.query||body.prompt||'';
    const selected=byId('publicEngine')?.value||'quick';
    let engine=selected, scores, note='';
    if(engine==='auto')engine=sources.length?'dino':'quick';
    if(!sources.length && engine==='dino')engine='quick';
    if(engine!=='quick'){
      const model=engine;
      let timer,skip;
      byId('modelLoading')?.remove();
      const box=document.createElement('div'), label=document.createElement('span'), quick=document.createElement('button');
      box.id='modelLoading'; label.id='modelProgress';
      label.textContent=say('Loading model…','در حال بارگیری مدل…');
      quick.type='button';quick.textContent=say('Use quick search now','جست‌وجوی سریع');
      box.append(label,quick);
      byId('resultsContent')?.before(box);
      const cancelled=()=>skip(new DOMException('Aborted','AbortError'));
      try{
        const deadline=new Promise((_,reject)=>{
          skip=reject;
          quick.onclick=()=>reject(Error('use quick'));
          timer=setTimeout(()=>reject(Error('Model timeout')),200000);
        });
        signal?.addEventListener('abort',cancelled,{once:true});
        const infer=async()=>{
          const [embed,vectors]=await Promise.all([encoder(model),load(model+'.dat')]);
          const embeddings=[];
          for(const src of sources)embeddings.push(await embed(src,''));
          if(!sources.length)embeddings.push(await embed(null,text));
          const prompt=sources.length&&text&&model==='clip'?await embed(null,text):null;
          return db.rows.map((_,i)=>{
            const mean=embeddings.reduce((s,a)=>s+cosine(a,vectors,i),0)/embeddings.length;
            return prompt ? .68*cosine(prompt,vectors,i)+.32*mean:mean;
          });
        };
        scores=await Promise.race([infer(),deadline]);
      }catch(error){
        if(signal?.aborted)throw error;
        if(error.message!=='use quick')console.warn('Model unavailable, using quick search',error.message);
        note=error.message==='use quick'?'':say('Model unavailable. Quick search used. ','مدل در دسترس نبود. جست‌وجوی سریع انجام شد. ');
        engine='quick';
      }finally{clearTimeout(timer);box.remove();signal?.removeEventListener('abort',cancelled);}
    }
    if(signal?.aborted)throw new DOMException('Aborted','AbortError');
    if(engine==='quick'){
      const words=text?lexical(db,text):null;
      if(sources.length){
        const pixels=await Promise.all(sources.map(signature)),data=await load('visual.dat');
        scores=db.rows.map((_,i)=>{
          const mean=pixels.reduce((a,b)=>a+visual(b,data,i),0)/pixels.length;
          return words ? .7*mean+.3*words[i] : mean;
        });
      }else scores=words||[];
    }
    const items=scores.map((score,i)=>({i,score})).filter(r=>r.score>0).sort((a,b)=>b.score-a.score).slice(0,6);
    const results=items.map(({i,score})=>{
      const [id,indices,creator,source_page,title]=db.rows[i];
      const labels=indices.map(v=>db.labels[v]);
      const image_url='https://open-images-dataset.s3.amazonaws.com/validation/'+id+'.jpg';
      return {image_id:id,labels,creator,source_page,title:title||labels[0]||id,image_url,
        license_url:'https://creativecommons.org/licenses/by/2.0/',score};
    });
    return {results,method:note+modeLabel(engine)};
  }
  async function compose(images){
    const c=canvas(1024,768),ctx=c.getContext('2d');
    ctx.fillStyle='#141221';ctx.fillRect(0,0,c.width,c.height);
    const photos=await Promise.all(images.slice(0,4).map(picture));
    const h=photos.length>2?384:768;
    photos.forEach((img,i)=>{
      const w=photos.length===3&&i===2?1024:512;
      const scale=Math.min((w-10)/img.width,(h-10)/img.height);
      const width=img.width*scale,height=img.height*scale;
      ctx.drawImage(img,(i%2)*512+(w-width)/2,Math.floor(i/2)*h+(h-height)/2,width,height);
    });
    return {image:c.toDataURL('image/jpeg',.92),mime:'image/jpeg',provider:'local_composite'};
  }
  let counter=Math.floor(Math.random()*6);
  const stats={total:0,counts:{nature:0,fashion:0,industry:0,living:0,food:0,other:0}};
  const guide=[
    [/blen|mix|ترکیب/i,'Add two to four images and a description. Studio makes a collage and ranks the closest matches.','دو تا چهار عکس و یک توضیح وارد کن تا استودیو کلاژ بسازد و عکس‌های نزدیک را بیابد.'],
    [/priv|upload|save|امن|خصوصی|ذخیره/i,'Search runs on your device. Your photo stays here. Result images load from Open Images.','عکس شما در مرورگر پردازش می‌شود. عکس‌های نتیجه از Open Images دریافت می‌شوند.'],
    [/crop|region|برش|قسمت/i,'Open an image in Studio, choose Select a region, draw a rectangle and press Search.','عکس را در استودیو باز کن، انتخاب محدوده را بزن و کادر را روی سوژه بکش. سپس جست‌وجو کن.'],
    [/model|clip|dino|مدل/i,'Quick search uses labels and visual layout. OpenCLIP compares image and text vectors. DINOv2 compares images only.','جست‌وجوی سریع برچسب و چیدمان را مقایسه می‌کند. OpenCLIP برای متن و عکس و DINOv2 برای تصویر است.'],
    [/.*/,'Open Studio and try “white cat” in Text Search or select an image. Ask about models, cropping, blending or privacy.','در استودیو «گربه سفید» را جست‌وجو کن یا یک عکس انتخاب کن. دربارهٔ مدل‌ها، برش، ترکیب عکس یا حریم خصوصی بپرس.']
  ];
  async function request(url,options={}){
    const payload=options.body?JSON.parse(options.body):{};
    const endpoint=new URL(url,base).pathname;
    let data;
    if(endpoint.endsWith('/experimental/local-search')) data=await search(payload,options.signal);
    else if(endpoint.endsWith('/random-image')){
      const files=['demo-camera.webp','demo-coffee.webp','demo-space.png','demo-lens.webp','embedded/image-59dc4e5716e6cf06.webp','embedded/image-1020c5bab68d0fba.png'];
      const idx=counter++%files.length;
      const img=await picture(local('assets/'+files[idx]));
      const scale=Math.min(1,900/Math.max(img.width,img.height)), c=canvas(img.width*scale,img.height*scale);
      c.getContext('2d').drawImage(img,0,0,c.width,c.height);
      data={id:files[idx],image:c.toDataURL('image/jpeg',.91),title:'Echo Lenz'};
    }else if(endpoint.endsWith('/caption')){
      const bytes=await signature(payload.image);
      let brightness=0;
      for(let i=0;i<bytes.length;i+=3)brightness+=.2126*bytes[i]+.7152*bytes[i+1]+.0722*bytes[i+2];
      const tone=brightness/64;
      data={caption:tone<85?say('Dark tones','رنگ‌های تیره'):tone>170?say('Light tones','رنگ‌های روشن'):say('Midtones','روشنایی متوسط')};
    }else if(endpoint.endsWith('/compose-image'))data=await compose(payload.images);
    else if(endpoint.endsWith('/site-stats')){
      if(payload.category && Object.hasOwn(stats.counts,payload.category)){stats.total++;stats.counts[payload.category]++;}
      data=stats;
    }else if(endpoint.endsWith('/chat')){
      const [,en,persian]=guide.find(([regex])=>regex.test(payload.message));
      data={provider:'local_guide',answer:/[\u0600-\u06ff]/.test(payload.message)?persian:say(en,persian)};
    }else if(endpoint.endsWith('/health'))data={service:'echo-lenz-original-model',build:document.documentElement.dataset.apiBuild};
    else return Response.json({detail:{error:'unsupported'}},{status:404});
    return Response.json(data);
  }
  const texts={
    en:{serverOnline:'Browser search ready',heroLead:'Search 10,000 images with a photo, a crop or a few words. Your input stays on this device.',
      textSearchLead:'Use a few words to search the Open Images collection.',
      finalNote:'Search by photo, selected region or text.',flowP:'Find related images in the public Open Images collection.',
      demoLabel:'Preview · Open Studio to search',faqOneP:'The browser compares your query with 10,000 indexed photos from Open Images.',
      faqTwoP:'Your photo stays on this device. The browser downloads model files and matching photos.',
      faqThreeP:'The index measures similarity or label overlap. A high score is not a guarantee of relevance.',
      proofLibrary:'images in the search index',proofLanguages:'interface languages',flowOneP:'Upload a photo or choose a sample. Image processing runs in your browser.',
      webDisclosure:'Results from Open Images. The scores compare features or labels, not probabilities.',
      onlineHelp:'Search happens on this device. Result photos load from the Open Images collection.',
      privacyNote:'Your upload stays in your browser.',chatWelcome:'Ask me about search, cropping, privacy, blending or the models.',
      chatPowered:'Studio guide',chatPrivacy:'Answers come from the built-in guide on this device.',
      internalSource:'Open Images',textResultsNote:'Open Images · 10,000 images',internalLoading:'Searching the archive…',
      textPlaceholder:'Try a white cat, a red car or a mountain…',footerTruth:'Echo Lenz · Visual search in your browser',
      noMatchText:'No matching labels found. Try a simpler query or choose OpenCLIP.',captionTitle:'Image tone',
      searchBtn:'Search',studioAfterP:'Quick mode compares visual layout and labels. Choose a model for semantic or visual embeddings.'},
    fa:{serverOnline:'جست‌وجو در مرورگر آماده است',serverChecking:'در حال آماده‌سازی',heroLead:'با عکس، برش تصویر یا چند کلمه در ۱۰ هزار تصویر جست‌وجو کن. ورودی تو روی دستگاهت می‌ماند.',
      textSearchLabel:'توصیف عکس',textSearchLead:'یک عبارت ساده مثل «گربه سفید» یا توضیح انگلیسی بنویس.',
      textExample:'مثال · یک ماشین قرمز',imageSourceLead:'یک عکس انتخاب کن',randomAction:'عکس تصادفی',
      faqOneP:'این نسخه در میان ۱۰ هزار عکس از مجموعهٔ Open Images جست‌وجو می‌کند.',
      faqTwoP:'عکس شما در مرورگر پردازش می‌شود. فایل مدل و تصاویر نتیجه از اینترنت دریافت می‌شوند.',
      faqThreeP:'عدد شباهت میزان نزدیکی ویژگی‌ها یا برچسب‌ها را نشان می‌دهد و تضمین درستی نیست.',
      proofLibrary:'عکس در آرشیو',proofLanguages:'زبان رابط کاربری',modeText:'جست‌وجوی متنی',modeImage:'جست‌وجوی تصویری',
      flowOneP:'یک عکس انتخاب کن یا از تصویرهای نمونه استفاده کن.',textPlaceholder:'مثلاً گربه سفید، ماشین قرمز یا کوه',
      onlineHelp:'جست‌وجو در مرورگر انجام می‌شود. عکس‌های نتیجه از Open Images بارگیری می‌شوند.',webDisclosure:'امتیازها میزان شباهت را نشان می‌دهند.',
      internalLoading:'در حال جست‌وجو…',internalSource:'Open Images',textResultsNote:'جست‌وجو در ۱۰ هزار عکس',
      noMatchText:'برچسب مرتبطی پیدا نشد. عبارت ساده‌تری بنویس یا OpenCLIP را انتخاب کن.',chatPowered:'راهنمای استودیو',
      chatPrivacy:'پاسخ‌ها از راهنمای داخل سایت می‌آیند.',chatWelcome:'دربارهٔ جست‌وجو، برش یا مدل‌ها بپرس.',captionTitle:'روشنایی عکس',
      footerTruth:'اکو لنز · جست‌وجوی تصویری در مرورگر',uploadChoice:'انتخاب عکس',randomChoice:'عکس تصادفی',searchBtn:'جست‌وجو',similarityScore:'شباهت',creatorLabel:'عکاس',sourcePageLabel:'منبع عکس',attributionLabel:'مشخصات و منبع',licenseLabel:'مجوز',searchKindLabel:'انتخاب روش جست‌وجو',textLabel:'توصیف عکس',textHint:'عبارت فارسی ساده یا توضیح انگلیسی وارد کن.'}
  };
  function localize(T){
    for(const [language,labels] of Object.entries(T)){
      const custom=texts[language]||{};
      for(const key of Object.keys(labels)) if(typeof labels[key]==='string' && /one search checks|checks the local database/i.test(labels[key])) labels[key]='Use a few words to search the Open Images collection.';
      for(const [key,value] of Object.entries(labels)){
        if(typeof value==='string' && /Google Lens|SerpApi|SearchAPI|OpenRouter|Cloudflare|temporary (?:image|external)|online image search/i.test(value)) labels[key]=texts.en.onlineHelp;
      }
      Object.assign(labels,custom);
      if(language==='fa') T.fa={...T.en,...labels};
    }
  }
  function paint(){
    const engine=byId('publicEngine');if(!engine)return;
    const language=fa()?'fa':'en';
    byId('engineLabel').textContent=say('Search method','روش جست‌وجو');
    engine.options[0].textContent=say('Auto · DINOv2 + labels','خودکار · DINOv2 و برچسب‌ها');
    engine.options[1].textContent=say('Quick search','جست‌وجوی سریع');
    byId('engineNote').textContent=engine.value==='quick'?
      say('Text uses labels. Photos use color and layout. Choose a model for deeper matches.','جست‌وجوی سریع با برچسب، رنگ و چیدمان کار می‌کند. برای جست‌وجوی معنایی مدل را انتخاب کن.'):
      (engine.value==='clip'?say('OpenCLIP · First download about 155 MB. Use English descriptions.','بارگیری اولیهٔ OpenCLIP حدود ۱۵۵ مگابایت است. توضیح انگلیسی بهتر است.'):
      say('DINOv2 · About 40 MB on first image search. Text uses quick search.','DINOv2 برای عکس، بار اول حدود ۴۰ مگابایت. متن با روش سریع جست‌وجو می‌شود.'))+
      say(' If unavailable, quick search takes over.',' در صورت خطا جست‌وجوی سریع انجام می‌شود.');
    const disclosure=document.querySelector('.results-explainer p');
    if(disclosure)disclosure.textContent=texts[language].webDisclosure;
    const strip=document.querySelector('.privacy-note');
    if(strip)strip.textContent=texts[language].onlineHelp;
    const stats=document.querySelectorAll('.site-proof strong');
    if(stats.length===3){stats[0].textContent='10,000';stats[2].textContent='8';}
  }
  document.addEventListener('DOMContentLoaded',()=>{
    byId('publicEngine').addEventListener('change',paint);
    byId('languageSelect').addEventListener('change',()=>setTimeout(paint,0));
    paint();
  });
  window.echoWeb={request,localize,paint};
})();
