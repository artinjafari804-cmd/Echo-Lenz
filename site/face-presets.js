/* Local, pre-generated photographs. Missing combinations remain explicit cache misses. */
(()=>{
 const images=new Map();
 const manifest=fetch('/assets/face-presets/manifest.json',{cache:'no-cache'}).then(r=>r.ok?r.json():null).catch(()=>null);
 function matches(entry,features){
  return Object.entries(features).every(([key,value])=>value==='any'||entry.features?.[key]===value);
 }
 window.echoFacePresets={
  async get(features){
   const data=await manifest;
   const entry=data?.presets?.find(p=>matches(p,features)&&/^\/assets\/face-presets\/[a-f0-9]{16}\.jpg$/.test(p.url));
   if(!entry)return null;
   if(!images.has(entry.url))images.set(entry.url,(async()=>{
    const response=await fetch(entry.url);if(!response.ok)throw Error('preset_not_found');
    const blob=await response.blob();if(!blob.type.startsWith('image/'))throw Error('preset_not_image');
    return await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result);reader.onerror=reject;reader.readAsDataURL(blob)});
   })().catch(()=>{images.delete(entry.url);return null}));
   return images.get(entry.url);
  }
 };
})();
