/* Add starting actions without replacing search or translation state. */
(()=>{
 function init(){
  const drop=document.querySelector('#dropZone'),blend=document.querySelector('#blendDisclosure'),face=document.querySelector('#faceExtraToggle');
  if(drop&&blend&&face&&!document.querySelector('.studio-create-tools')){
   const tools=document.createElement('div');tools.className='studio-create-tools';
   drop.insertAdjacentElement('afterend',tools);tools.append(blend,face);
  }
  const results=document.querySelector('#resultsContent');
  if(!results)return;
  const words={en:['Choose a photo','Search with text'],ar:['اختر صورة','ابحث بالنص'],fr:['Choisir une photo','Rechercher par texte'],hi:['फ़ोटो चुनें','टेक्स्ट से खोजें'],zh:['选择照片','文字搜索'],es:['Elegir una foto','Buscar con texto'],de:['Foto auswählen','Mit Text suchen']};
  function update(){
   const empty=results.querySelector('.results-empty');
   if(!empty)return;
   let actions=empty.querySelector('.experience-start');
   if(!actions){
    actions=document.createElement('div');actions.className='experience-start';
    for(const action of ['photo','text']){const button=document.createElement('button');button.type='button';button.dataset.start=action;actions.append(button)}
    empty.append(actions);
   }
   const copy=words[document.documentElement.lang]||words.en;
   [...actions.children].forEach((button,index)=>{if(button.textContent!==copy[index])button.textContent=copy[index]});
  }
  results.addEventListener('click',event=>{
   const button=event.target.closest('[data-start]');if(!button)return;
   if(button.dataset.start==='photo'){document.querySelector('#modeImage')?.click();document.querySelector('#fileInput')?.click()}
   else{document.querySelector('#modeText')?.click();const input=document.querySelector('#textQuery');input?.scrollIntoView({block:'center',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});input?.focus({preventScroll:true})}
  });
  new MutationObserver(update).observe(results,{childList:true,subtree:true});
  document.querySelector('#languageSelect')?.addEventListener('change',update);
  update();
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();
