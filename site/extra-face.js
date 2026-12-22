(()=>{
  const bridge=window.echoLenzReference, blend=document.querySelector('#blendPanel');
  if(!bridge||!blend)return;
  const copy={
    en:['Extra · Face builder','Build a face','Choose features to create a portrait, then find photos of people with those traits. This is not identity recognition.','Face shape','Skin tone','Eyes','Eyebrows','Nose','Mouth','Hair','Hair color','Find similar people','I allow these selected facial traits to be sent as a web search query. The portrait is not uploaded.','Select permission to search the web.','Portrait ready. Searching for people with similar traits…'],
    ar:['إضافي · إنشاء وجه','أنشئ وجهًا','اختر الملامح وأنشئ صورة، ثم ابحث عن صور أشخاص بهذه الصفات. هذا ليس تحققًا من الهوية.','شكل الوجه','لون البشرة','العيون','الحواجب','الأنف','الفم','الشعر','لون الشعر','ابحث عن أشخاص مشابهين','أوافق على إرسال صفات الوجه المختارة كبحث ويب. لن تُرفع الصورة.','اسمح بالبحث عبر الويب أولًا.','الصورة جاهزة. جارٍ البحث عن أشخاص بملامح مشابهة…'],
    fr:['Extra · Créateur de visage','Créer un visage','Créez un portrait, puis trouvez des photos de personnes ayant ces traits. Ce n’est pas une identification.','Forme du visage','Teint','Yeux','Sourcils','Nez','Bouche','Cheveux','Couleur des cheveux','Trouver des personnes similaires','J’autorise l’envoi des traits choisis comme recherche Web. Le portrait n’est pas envoyé.','Autorisez d’abord la recherche Web.','Portrait prêt. Recherche de traits similaires…'],
    hi:['Extra · चेहरा बनाएँ','चेहरा बनाएँ','चेहरा बनाकर उन विशेषताओं वाले लोगों की तस्वीरें खोजें। यह पहचान सत्यापन नहीं है।','चेहरे का आकार','त्वचा का रंग','आँखें','भौहें','नाक','मुँह','बाल','बालों का रंग','मिलते-जुलते लोग खोजें','मैं चुनी गई चेहरे की विशेषताओं को वेब खोज के लिए भेजने की अनुमति देता/देती हूँ। चित्र अपलोड नहीं होगा।','पहले वेब खोज की अनुमति दें।','चित्र तैयार है। मिलती-जुलती विशेषताओं वाले लोग खोजे जा रहे हैं…'],
    zh:['Extra · 面容设计','设计面容','选择五官生成肖像，再搜索具有这些特征的人物照片。这不是身份识别。','脸型','肤色','眼睛','眉毛','鼻子','嘴巴','发型','发色','寻找相似的人','我同意将所选面部特征作为网络搜索词发送。肖像不会上传。','请先同意网络搜索。','肖像已完成，正在搜索相似特征的人物…'],
    es:['Extra · Creador de rostros','Crea un rostro','Crea un retrato y encuentra fotos de personas con esos rasgos. No identifica a nadie.','Forma del rostro','Tono de piel','Ojos','Cejas','Nariz','Boca','Cabello','Color de cabello','Buscar personas similares','Permito enviar los rasgos elegidos como consulta web. El retrato no se sube.','Autoriza primero la búsqueda web.','Retrato listo. Buscando personas con rasgos similares…'],
    de:['Extra · Gesicht gestalten','Gesicht gestalten','Erstelle ein Porträt und finde Fotos von Menschen mit diesen Merkmalen. Dies ist keine Identifikation.','Gesichtsform','Hautton','Augen','Augenbrauen','Nase','Mund','Haare','Haarfarbe','Ähnliche Menschen finden','Ich erlaube, die gewählten Gesichtsmerkmale als Websuchanfrage zu senden. Das Porträt wird nicht hochgeladen.','Erlaube zuerst die Websuche.','Porträt fertig. Menschen mit ähnlichen Merkmalen werden gesucht…']
  };
  const options={gender:['woman','man'],face:['oval','round','square'],skin:['#f3c4a4','#d99c79','#a96645','#684337'],eyes:['almond','round','narrow'],brows:['soft','arched','bold'],nose:['small','straight','wide'],mouth:['soft','full','smile'],hair:['short','medium','long','curly'],hairColor:['#211b29','#5b342b','#a66b37','#d5b470','#656671']};
  const names={gender:['Woman','Man'],face:['Oval','Round','Square'],skin:['Light','Warm','Brown','Deep'],eyes:['Almond','Round','Narrow'],brows:['Soft','Arched','Bold'],nose:['Small','Straight','Wide'],mouth:['Soft','Full','Smile'],hair:['Short','Medium','Long','Curly'],hairColor:['Black','Brown','Auburn','Blonde','Silver']};
  Object.assign(options,{eyeColor:['any','brown','blue','green','hazel','gray'],hairTexture:['any','straight','wavy','curly','coily'],expression:['any','neutral','gentle smile','broad smile']});
  Object.assign(names,{eyeColor:['Any','Brown','Blue','Green','Hazel','Gray'],hairTexture:['Any','Straight','Wavy','Curly','Coily'],expression:['Any','Neutral','Gentle smile','Broad smile']});
  const detailLabels={en:['Eye color','Hair texture','Expression'],ar:['لون العين','ملمس الشعر','تعبير الوجه'],fr:['Couleur des yeux','Texture des cheveux','Expression'],hi:['आँखों का रंग','बालों की बनावट','भाव'],zh:['瞳色','发质','表情'],es:['Color de ojos','Textura del cabello','Expresión'],de:['Augenfarbe','Haarstruktur','Ausdruck']};
  const detailNote={en:'This is a photographic reference preview. Select permission and create the updated photo to apply all selected traits.',ar:'هذه معاينة لصورة مرجعية. اسمح بإنشاء الصورة لتطبيق جميع الصفات.',fr:'Aperçu photographique de référence. Autorisez puis créez la photo pour appliquer tous les traits.',hi:'यह संदर्भ फ़ोटो है। अनुमति देकर चुनी विशेषताओं वाला फ़ोटो बनाएँ।',zh:'当前为参考照片。授权并生成更新照片，以应用全部特征。',es:'Vista de una foto de referencia. Autoriza y crea la foto para aplicar todos los rasgos.',de:'Fotografische Referenzvorschau. Erlaube die Erstellung, um alle Merkmale anzuwenden.'};
  const detailKeys=['eyeColor','hairTexture','expression'];
  const detailValues={ar:[['أي','بني','أزرق','أخضر','عسلي','رمادي'],['أي','ناعم','مموج','مجعد','ملتف'],['أي','محايد','ابتسامة خفيفة','ابتسامة واسعة']],fr:[['Tous','Marron','Bleu','Vert','Noisette','Gris'],['Tous','Raides','Ondulés','Bouclés','Crépus'],['Toutes','Neutre','Sourire léger','Grand sourire']],hi:[['कोई भी','भूरा','नीला','हरा','हेज़ल','धूसर'],['कोई भी','सीधे','लहरदार','घुँघराले','कसकर घुँघराले'],['कोई भी','सामान्य','हल्की मुस्कान','चौड़ी मुस्कान']],zh:[['不限','棕色','蓝色','绿色','榛色','灰色'],['不限','直发','波浪','卷发','紧卷'],['不限','自然','浅笑','灿笑']],es:[['Cualquiera','Marrón','Azul','Verde','Avellana','Gris'],['Cualquiera','Liso','Ondulado','Rizado','Muy rizado'],['Cualquiera','Neutra','Sonrisa leve','Sonrisa amplia']],de:[['Beliebig','Braun','Blau','Grün','Haselnuss','Grau'],['Beliebig','Glatt','Wellig','Lockig','Kraus'],['Beliebig','Neutral','Leichtes Lächeln','Breites Lächeln']]};
  const genderLabel={en:'Person',ar:'الشخص',fr:'Personne',hi:'व्यक्ति',zh:'人物',es:'Persona',de:'Person'};
  const genderNames={en:['Woman','Man'],ar:['امرأة','رجل'],fr:['Femme','Homme'],hi:['महिला','पुरुष'],zh:['女性','男性'],es:['Mujer','Hombre'],de:['Frau','Mann']};
  const traitNames={
    ar:[['بيضاوي','مستدير','مربع'],['فاتح','دافئ','بني','داكن'],['لوزية','مستديرة','ضيقة'],['ناعمة','مقوسة','كثيفة'],['صغير','مستقيم','عريض'],['طبيعية','ممتلئة','ابتسامة'],['قصير','متوسط','طويل','مجعد'],['أسود','بني','نحاسي','أشقر','فضي']],
    fr:[['Ovale','Rond','Carré'],['Clair','Chaud','Brun','Foncé'],['En amande','Ronds','Étroits'],['Doux','Arquées','Épais'],['Petit','Droit','Large'],['Naturelles','Pulpeuses','Sourire'],['Courts','Mi-longs','Longs','Bouclés'],['Noirs','Bruns','Auburn','Blonds','Argentés']],
    hi:[['अंडाकार','गोल','चौकोर'],['हल्का','गर्म','भूरा','गहरा'],['बादामी','गोल','संकीर्ण'],['हल्की','मेहराबदार','घनी'],['छोटी','सीधी','चौड़ी'],['प्राकृतिक','भरे हुए','मुस्कान'],['छोटे','मध्यम','लंबे','घुँघराले'],['काले','भूरे','तांबई','सुनहरे','चाँदी जैसे']],
    zh:[['椭圆','圆形','方形'],['浅色','暖色','棕色','深色'],['杏眼','圆眼','细长'],['柔和','弧形','浓密'],['小巧','挺直','宽鼻'],['自然','丰满','微笑'],['短发','中长发','长发','卷发'],['黑色','棕色','赤褐色','金色','银色']],
    es:[['Ovalado','Redondo','Cuadrado'],['Claro','Cálido','Moreno','Oscuro'],['Almendrados','Redondos','Estrechos'],['Suaves','Arqueadas','Pobladas'],['Pequeña','Recta','Ancha'],['Naturales','Carnosos','Sonrisa'],['Corto','Medio','Largo','Rizado'],['Negro','Castaño','Cobrizo','Rubio','Plateado']],
    de:[['Oval','Rund','Eckig'],['Hell','Warm','Braun','Dunkel'],['Mandelförmig','Rund','Schmal'],['Weich','Geschwungen','Kräftig'],['Klein','Gerade','Breit'],['Natürlich','Voll','Lächeln'],['Kurz','Mittellang','Lang','Lockig'],['Schwarz','Braun','Rotbraun','Blond','Silbern']]
  };
  const facePermission={en:'I allow the selected traits to be sent for web search and AI checking of result photos. My portrait is not uploaded to image search.',ar:'أسمح بإرسال الصفات المختارة للبحث والتحقق بالذكاء الاصطناعي من صور النتائج. لن تُرفع صورتي إلى بحث الصور.',fr:'J’autorise l’envoi des traits pour rechercher et vérifier les photos par IA. Mon portrait n’est pas envoyé à la recherche d’images.',hi:'मैं चुनी विशेषताओं को वेब खोज और परिणामों की AI जाँच के लिए भेजने की अनुमति देता/देती हूँ। मेरा चित्र इमेज खोज में अपलोड नहीं होता।',zh:'我同意将所选特征用于网络搜索及 AI 结果核查。肖像不会上传到图片搜索。',es:'Permito enviar los rasgos para buscar y comprobar las fotos con IA. Mi retrato no se sube al buscador de imágenes.',de:'Ich erlaube die Merkmale für Websuche und KI-Prüfung der Ergebnisfotos zu senden. Mein Porträt wird nicht zur Bildsuche hochgeladen.'};
  const referenceLabels={en:'Selected base portrait · apply your features to this person',ar:'مرجع بصري · ستظهر صورتك هنا',fr:'Référence visuelle · votre portrait apparaîtra ici',hi:'दृश्य संदर्भ · आपका चित्र यहाँ दिखेगा',zh:'视觉参考 · 生成的肖像将显示在这里',es:'Referencia visual · tu retrato aparecerá aquí',de:'Bildreferenz · dein Porträt erscheint hier'};
  const toggle=document.createElement('button');toggle.id='faceExtraToggle';toggle.type='button';toggle.setAttribute('aria-expanded','false');
  const panel=document.createElement('section');panel.id='faceExtraPanel';panel.hidden=true;
  panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true');panel.setAttribute('aria-labelledby','faceStudioTitle');
  panel.innerHTML='<header class="face-studio-header"><div><h3 id="faceStudioTitle"></h3><p></p></div><button class="face-close" type="button" aria-label="Close">×</button></header><div class="face-builder-layout"><div class="face-preview" role="img" aria-label="Portrait preview"></div><div class="face-extra-grid"></div></div><label class="face-consent"><input id="faceExtraConsent" type="checkbox"><span></span></label><div class="face-actions"><button id="faceExtraGenerate" type="button"></button><button id="faceExtraSearch" type="button"></button></div><small id="faceExtraStatus" role="status"></small>';
  panel.querySelector('.face-actions').before(panel.querySelector('#faceExtraStatus'));
  (blend.closest('#blendDisclosure')||blend).insertAdjacentElement('afterend',toggle);document.body.append(panel);
  const keys=Object.keys(options),grid=panel.querySelector('.face-extra-grid'),preview=panel.querySelector('.face-preview'),status=panel.querySelector('#faceExtraStatus');
  keys.forEach((key,index)=>{const label=document.createElement('label');label.dataset.faceKey=key;const span=document.createElement('span');span.className='face-label';const select=document.createElement('select');select.dataset.feature=key;options[key].forEach((value,i)=>select.add(new Option(names[key][i],value)));label.append(span,select);grid.append(label)});
  grid.querySelectorAll('label').forEach(label=>{
    const select=label.querySelector('select');
    const choices=document.createElement('div');
    choices.className='face-choices';
    choices.setAttribute('role','group');
    [...select.options].forEach(option=>{
      const button=document.createElement('button');
      button.type='button';
      button.dataset.value=option.value;
      button.addEventListener('click',event=>{
        event.preventDefault();
        select.value=option.value;
        select.dispatchEvent(new Event('change',{bubbles:true}));
      });
      if(['skin','hairColor'].includes(select.dataset.feature)){
        button.className='face-swatch';
        button.style.setProperty('--swatch',option.value);
      }
      choices.append(button);
    });
    label.append(choices);
    select.classList.add('face-native-select');select.tabIndex=-1;
  });
  function syncChoices(){
    grid.querySelectorAll('label').forEach(label=>{
      const select=label.querySelector('select');
      const title=label.querySelector('.face-label').textContent;
      label.querySelector('.face-choices').setAttribute('aria-label',title);
      if(['skin','hairColor'].includes(select.dataset.feature)){let caption=label.querySelector('.face-swatch-name');if(!caption){caption=document.createElement('small');caption.className='face-swatch-name';label.append(caption)}caption.textContent=select.selectedOptions[0].textContent;}
      label.querySelectorAll('.face-choices button').forEach((button,index)=>{
        const text=select.options[index].textContent;
        button.textContent=text;
        button.setAttribute('aria-label',title+' · '+text);
        button.setAttribute('aria-pressed',String(button.dataset.value===select.value));
      });
    });
  }
  const previewColumn=document.createElement('div');
  previewColumn.className='face-preview-column';
  preview.before(previewColumn);
  previewColumn.append(preview);
  const zoomButton=document.createElement('button');
  zoomButton.type='button';
  zoomButton.className='face-zoom';
  zoomButton.setAttribute('aria-pressed','false');
  previewColumn.append(zoomButton,panel.querySelector('#faceExtraStatus'));
  zoomButton.addEventListener('click',()=>{
    const zoomed=preview.classList.toggle('face-zoomed');
    zoomButton.setAttribute('aria-pressed',String(zoomed));
  });
  const state=()=>Object.fromEntries(keys.map(key=>[key,panel.querySelector(`[data-feature="${key}"]`).value]));
  const faceUI={en:['Shape & skin','Facial features','Hair','Undo','Reset','Original','Save portrait','Approximate base preview','AI portrait for selected traits'],ar:['الشكل والبشرة','ملامح الوجه','الشعر','تراجع','إعادة ضبط','الأصل','حفظ الصورة','معاينة مباشرة','صورة مولدة'],fr:['Forme et teint','Traits du visage','Cheveux','Annuler','Réinitialiser','Original','Enregistrer','Aperçu en direct','Portrait IA'],hi:['आकार और त्वचा','चेहरे की विशेषताएँ','बाल','पूर्ववत','रीसेट','मूल','चित्र सहेजें','लाइव पूर्वावलोकन','AI चित्र'],zh:['脸型与肤色','五官','头发','撤销','重置','原图','保存肖像','实时预览','AI 肖像'],es:['Forma y piel','Rasgos faciales','Cabello','Deshacer','Restablecer','Original','Guardar retrato','Vista previa','Retrato IA'],de:['Form und Haut','Gesichtszüge','Haare','Rückgängig','Zurücksetzen','Original','Porträt speichern','Live-Vorschau','KI-Porträt']};
  const ui=()=>faceUI[document.documentElement.lang]||faceUI.en;
  const tabs=document.createElement('div');tabs.className='face-section-tabs';tabs.setAttribute('role','tablist');
  const groups=[['gender','face','skin'],['eyes','eyeColor','brows','nose','mouth','expression'],['hair','hairColor','hairTexture']];let section=0;
  groups.forEach((group,i)=>{const button=document.createElement('button');button.type='button';button.setAttribute('role','tab');button.id='face-section-'+i;button.setAttribute('aria-controls','face-feature-options');button.onclick=()=>{section=i;paintFaceUI()};button.addEventListener('keydown',event=>{if(['ArrowLeft','ArrowRight','Home','End'].includes(event.key)){event.preventDefault();section=event.key==='Home'?0:event.key==='End'?2:(section+(event.key==='ArrowRight'?1:2))%3;paintFaceUI();tabs.children[section].focus()}});tabs.append(button)});const controls=document.createElement('div');controls.className='face-controls-column';grid.before(controls);controls.append(tabs,grid);grid.id='face-feature-options';grid.setAttribute('role','tabpanel');
  const tools=document.createElement('div');tools.className='face-edit-tools';const undo=document.createElement('button'),reset=document.createElement('button'),original=document.createElement('button'),save=document.createElement('button');for(const b of [undo,reset,original,save])b.type='button';tools.append(undo,reset,original,save);previewColumn.append(tools);
  const badge=document.createElement('small');badge.className='face-preview-kind';previewColumn.prepend(badge);
  const history=[];let previous=null;let originalVisible=false;
  function paintFaceUI(){grid.setAttribute('aria-labelledby','face-section-'+section);[...tabs.children].forEach((tab,i)=>{tab.textContent=ui()[i];tab.setAttribute('aria-selected',String(section===i));tab.tabIndex=section===i?0:-1});grid.querySelectorAll('label').forEach(label=>label.hidden=!groups[section].includes(label.dataset.faceKey));[undo,reset,original,save].forEach((b,i)=>b.textContent=ui()[i+3]);undo.disabled=!history.length;save.disabled=!(generatedData&&generatedSignature===signature());original.setAttribute('aria-pressed',String(originalVisible));badge.textContent=originalVisible?ui()[5]:(generatedData&&generatedSignature===signature()?ui()[8]:({en:'Photo reference preview',ar:'معاينة الصورة المرجعية',fr:'Aperçu photographique',hi:'संदर्भ फ़ोटो',zh:'参考照片',es:'Vista de foto de referencia',de:'Fotografische Referenz'}[document.documentElement.lang]||ui()[7]));}
  function applyFeatures(features){generationId++;activeController?.abort();activeController=null;clearTimeout(hairTimer);hairChanged=false;generatedData='';generatedSignature='';preview.classList.remove('face-generating');preview.setAttribute('aria-busy','false');panel.querySelectorAll('.face-actions button').forEach(b=>b.disabled=false);keys.forEach(key=>panel.querySelector('[data-feature="'+key+'"]').value=features[key]||'any');originalVisible=false;preview.querySelector('.face-original-layer')?.remove();previous=state();status.textContent='';draw();paintFaceUI();scheduleHair();}
  undo.onclick=()=>{if(history.length)applyFeatures(history.pop())};
  reset.onclick=()=>{history.push(state());applyFeatures({gender:'woman',face:'oval',skin:'#f3c4a4',eyes:'almond',brows:'soft',nose:'small',mouth:'soft',hair:'long',hairColor:'#211b29'})};
  original.onclick=()=>{originalVisible=!originalVisible;preview.querySelector('.face-original-layer')?.remove();if(originalVisible){const image=document.createElement('img');image.className='face-original-layer';image.src='/assets/portrait-'+state().gender+'-hd.jpg';image.alt=ui()[5];preview.append(image)}paintFaceUI()};
  save.onclick=async()=>{await currentRender;const source=generatedData&&generatedSignature===signature()?generatedData:null;if(!source)return;const link=document.createElement('a');link.href=source;link.download='echo-lenz-portrait.'+(source.startsWith('data:image/jpeg')?'jpg':'png');link.click()};
  grid.addEventListener('change',()=>{if(previous){history.push(previous);if(history.length>20)history.shift()}queueMicrotask(()=>{previous=state()});originalVisible=false;preview.querySelector('.face-original-layer')?.remove();paintFaceUI()});
  function peopleQuery(f){
    const skin={"#f3c4a4":"light skin","#d99c79":"warm tan skin","#a96645":"brown skin","#684337":"deep brown skin"}[f.skin];
    const hairColor={"#211b29":"black","#5b342b":"brown","#a66b37":"auburn","#d5b470":"blonde","#656671":"silver"}[f.hairColor];
    const eyes={almond:'almond eyes',round:'round eyes',narrow:'narrow eyes'}[f.eyes];
    const mouth={soft:'natural lips',full:'full lips',smile:'smiling'}[f.mouth];
    return `real ${f.gender} photographic face portrait ${f.face} face "${skin}" ${eyes} ${f.brows} eyebrows ${f.nose} nose ${mouth} ${f.hair} ${hairColor} hair ${f.eyeColor!=='any'?f.eyeColor+' eyes':''} ${f.hairTexture!=='any'?f.hairTexture+' hair texture':''} ${f.expression!=='any'?f.expression:''} -illustration -drawing -cartoon -anime -avatar -ai -generated -prompt`;
  }
  let generatedData='',generatedSignature='',generatedGender='',generationId=0,activeController=null;
  const signature=()=>JSON.stringify(state());
  let renderRevision=0;
  let currentRender=Promise.resolve();
  function draw(){
    syncChoices();
    originalVisible=false;preview.querySelector('.face-original-layer')?.remove();
    const revision=++renderRevision;
    const features=state();
    const canvas=document.createElement('canvas');
    canvas.className='face-live-preview face-pending';
    canvas.setAttribute('aria-label','Photographic reference preview');
    preview.querySelector('.face-pending')?.remove();
    if(generatedData&&generatedSignature===signature()){
      const image=document.createElement('img');
      image.src=generatedData;
      image.alt=features.gender==='man'?'Realistic man portrait':'Realistic woman portrait';
      preview.replaceChildren(image);
      currentRender=Promise.resolve();paintFaceUI();
    }else{
      preview.append(canvas);
      currentRender=(async()=>{
        const cached=await window.echoFacePresets?.get(features);
        if(revision!==renderRevision)return;
        if(cached){
          generatedData=cached;generatedSignature=JSON.stringify(features);generatedGender=features.gender;
          const photo=document.createElement('img');photo.src=cached;photo.alt='Pre-generated portrait for selected features';
          preview.replaceChildren(photo);status.textContent='';paintFaceUI();return;
        }
        await window.echoDrawPortrait(canvas,features);
        if(revision!==renderRevision)return;
        [...preview.children].forEach(child=>{if(child!==canvas)child.remove()});
        canvas.classList.remove('face-pending');paintFaceUI();
      })().catch(()=>{
        canvas.remove();
        if(revision===renderRevision)status.textContent=(realCopy[document.documentElement.lang]||realCopy.en)[2];
      });
    }
    grid.querySelector('[data-face-key="skin"]')?.style.setProperty('--feature-color',features.skin);
    grid.querySelector('[data-face-key="hairColor"]')?.style.setProperty('--feature-color',features.hairColor);
  }
  const realCopy={
    en:['Create realistic portrait','Generating photographic portrait…','Portrait generation is unavailable. Check the image provider connection, API key and credit.','I allow the selected traits to be sent to the image provider for portrait generation and to the web for image search. The portrait is not uploaded for search.'],
    ar:['أنشئ صورة واقعية','جارٍ إنشاء صورة فوتوغرافية…','تتطلب الصورة الواقعية اتصال Pollinations. تحقق من الشبكة أو المفتاح.','أسمح بإرسال الصفات المختارة إلى Pollinations لإنشاء الصورة وإلى الويب للبحث. لن تُرفع الصورة للبحث.'],
    fr:['Créer un portrait réaliste','Création du portrait photo…','Le portrait réaliste nécessite Pollinations. Vérifiez la connexion ou la clé API.','J’autorise l’envoi des traits à Pollinations pour créer le portrait et au Web pour chercher. Le portrait n’est pas envoyé à la recherche.'],
    hi:['वास्तविक चित्र बनाएँ','फोटो जैसा चित्र बनाया जा रहा है…','वास्तविक चित्र के लिए Pollinations आवश्यक है। कनेक्शन या API कुंजी जाँचें।','मैं चित्र बनाने हेतु चुनी विशेषताएँ Pollinations और खोज हेतु वेब को भेजने की अनुमति देता/देती हूँ। चित्र खोज में अपलोड नहीं होगा।'],
    zh:['创建写实肖像','正在生成照片级肖像…','写实肖像需要 Pollinations。请检查连接或 API 密钥。','我同意将所选特征发送给 Pollinations 生成肖像，并发送到网络进行搜索。肖像不会上传用于搜索。'],
    es:['Crear retrato realista','Generando retrato fotográfico…','El retrato realista requiere Pollinations. Comprueba la conexión o la clave API.','Permito enviar los rasgos a Pollinations para generar el retrato y a la web para buscar. El retrato no se sube a la búsqueda.'],
    de:['Realistisches Porträt erstellen','Fotografisches Porträt wird erstellt…','Für ein realistisches Porträt ist Pollinations nötig. Prüfe Verbindung oder API-Schlüssel.','Ich erlaube, die Merkmale zur Porträterstellung an Pollinations und zur Suche ans Web zu senden. Das Porträt wird nicht für die Suche hochgeladen.']
  };
  function paint(){const language=document.documentElement.lang,t=copy[language]||copy.en,r=realCopy[language]||realCopy.en;window.echoLenzFaceLabels=Object.fromEntries(keys.map((key,i)=>[key,i===0?(genderLabel[language]||genderLabel.en):(detailKeys.includes(key)?(detailLabels[language]||detailLabels.en)[detailKeys.indexOf(key)]:t[i+2])]));toggle.textContent=t[0];panel.querySelector('h3').textContent=t[1];panel.querySelector('p').textContent=t[2]+' '+(detailNote[language]||detailNote.en);grid.querySelectorAll('.face-label').forEach((span,i)=>span.textContent=window.echoLenzFaceLabels[keys[i]]);panel.querySelector('[data-feature="gender"]').querySelectorAll('option').forEach((item,i)=>item.textContent=(genderNames[language]||genderNames.en)[i]);grid.querySelectorAll('select').forEach((select,index)=>{if(index===0)return;const detail=detailKeys.indexOf(keys[index]);const labels=(detail>=0?detailValues[language]?.[detail]:traitNames[language]?.[index-1])||names[keys[index]];select.querySelectorAll('option').forEach((option,i)=>option.textContent=labels[i])});const zoomLabels={en:'Zoom details ×2',ar:'تكبير التفاصيل ×2',fr:'Agrandir les détails ×2',hi:'विवरण बड़ा करें ×2',zh:'放大细节 ×2',es:'Ampliar detalles ×2',de:'Details vergrößern ×2'};zoomButton.textContent=zoomLabels[language]||zoomLabels.en;const closeLabels={en:'Close',ar:'إغلاق',fr:'Fermer',hi:'बंद करें',zh:'关闭',es:'Cerrar',de:'Schließen'};
    panel.querySelector('.face-close').setAttribute('aria-label',closeLabels[language]||closeLabels.en);
    panel.querySelector('.face-consent span').textContent=facePermission[language]||facePermission.en;panel.querySelector('#faceExtraGenerate').textContent=r[0];panel.querySelector('#faceExtraSearch').textContent=t[11];syncChoices();}
  async function ensureRealPortrait(){
    await currentRender;
    const current=signature();if(generatedData&&generatedSignature===current)return generatedData;
    if(!panel.querySelector('#faceExtraConsent').checked){status.textContent=(copy[document.documentElement.lang]||copy.en)[13];throw Error('consent_required')}
    const t=copy[document.documentElement.lang]||copy.en,r=realCopy[document.documentElement.lang]||realCopy.en;
    const id=++generationId;activeController?.abort();const controller=new AbortController();activeController=controller;const timer=setTimeout(()=>controller.abort(),165000);status.textContent=r[1];preview.classList.add('face-generating');preview.setAttribute('aria-busy','true');panel.querySelectorAll('.face-actions button').forEach(button=>button.disabled=true);
    try{const base=document.querySelector('#echoApiBase').value.trim().replace(/\/+$/,'');const response=await fetch(base+'/face-portrait',{signal:controller.signal,method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({features:state(),image:generatedGender===state().gender&&generatedData?generatedData:undefined})});const data=await response.json();if(!response.ok||!data.image)throw Error(data.detail?.error||'portrait_failed');if(id!==generationId||current!==signature())throw Error('portrait_changed');generatedData=data.image;generatedSignature=current;generatedGender=state().gender;draw();status.textContent='';return generatedData}
    catch(error){if(id===generationId&&error.name!=='AbortError'&&error.message!=='consent_required'&&error.message!=='portrait_changed'){status.textContent=error.message==='pollinations_http_402'?({en:'Portrait was not created: insufficient Pollinations credit. The image shown is only an approximate preview.',ar:'لم تُنشأ الصورة: رصيد Pollinations غير كافٍ. الصورة المعروضة معاينة تقريبية فقط.',fr:'Portrait non créé : crédit Pollinations insuffisant. L’image affichée est un aperçu approximatif.',hi:'Pollinations क्रेडिट अपर्याप्त है; चित्र नहीं बना। दिखाई गई छवि केवल अनुमानित पूर्वावलोकन है।',zh:'Pollinations 额度不足，肖像未生成。当前图像仅为近似预览。',es:'No se creó el retrato: crédito insuficiente en Pollinations. La imagen es solo una vista aproximada.',de:'Porträt nicht erstellt: Pollinations-Guthaben reicht nicht. Das Bild ist nur eine ungefähre Vorschau.'}[document.documentElement.lang]||r[2]):r[2];if(/^pollinations_http_\d{3}$/.test(error.message)&&error.message!=='pollinations_http_402')status.textContent+=' (Pollinations HTTP '+error.message.slice(-3)+')';}throw error}
    finally{clearTimeout(timer);if(id===generationId){activeController=null;preview.classList.remove('face-generating');preview.setAttribute('aria-busy','false');panel.querySelectorAll('.face-actions button').forEach(button=>button.disabled=false)}}
  }
  function open(){
    panel.hidden=false;toggle.setAttribute('aria-expanded','true');
    document.body.classList.add('face-studio-open');
    panel.querySelector('.face-close').focus();
  }
  function close(){
    clearTimeout(hairTimer);
    preview.classList.remove('face-zoomed');zoomButton.setAttribute('aria-pressed','false');
    panel.hidden=true;toggle.setAttribute('aria-expanded','false');
    document.body.classList.remove('face-studio-open');toggle.focus();
  }
  panel.querySelector('.face-close').addEventListener('click',close);
  panel.addEventListener('keydown',event=>{
    if(event.key==='Escape'){event.preventDefault();close()}
    if(event.key==='Tab'){
      const items=[...panel.querySelectorAll('button:not(:disabled),input:not(:disabled)')].filter(item=>item.getClientRects().length);
      if(event.shiftKey&&document.activeElement===items[0]){event.preventDefault();items.at(-1).focus()}
      else if(!event.shiftKey&&document.activeElement===items.at(-1)){event.preventDefault();items[0].focus()}
    }
  });
  const genderSelect=panel.querySelector('[data-feature="gender"]'),hairSelect=panel.querySelector('[data-feature="hair"]');
  hairSelect.value='long';
  genderSelect.addEventListener('change',()=>{hairSelect.value=genderSelect.value==='man'?'short':'long';draw()});
  let hairTimer=null;
  let hairChanged=false;
  function scheduleHair(){
    clearTimeout(hairTimer);paintFaceUI();
    if(panel.hidden)return;
    if(!panel.querySelector('#faceExtraConsent').checked){status.textContent=(realCopy[document.documentElement.lang]||realCopy.en)[3];return;}
    hairTimer=setTimeout(async()=>{
      if(panel.hidden||!panel.querySelector('#faceExtraConsent').checked)return;
      try{await ensureRealPortrait();hairChanged=false;}catch{}
    },800);
  }
  grid.addEventListener('change',event=>{
    if(activeController){generationId++;activeController.abort();activeController=null;preview.classList.remove('face-generating');preview.setAttribute('aria-busy','false');panel.querySelectorAll('.face-actions button').forEach(button=>button.disabled=false);status.textContent='';}
    if(event.target.dataset.feature==='expression'&&event.target.value==='neutral'&&panel.querySelector('[data-feature="mouth"]').value==='smile')panel.querySelector('[data-feature="mouth"]').value='soft';
    if(event.target.dataset.feature==='mouth'&&event.target.value==='smile'&&panel.querySelector('[data-feature="expression"]').value==='neutral')panel.querySelector('[data-feature="expression"]').value='gentle smile';
    if(event.target.dataset.feature==='hair'&&event.target.value==='curly')panel.querySelector('[data-feature="hairTexture"]').value='curly';
    if(event.target.dataset.feature==='hairTexture'&&!['any','curly'].includes(event.target.value)&&hairSelect.value==='curly')hairSelect.value='long';
    hairChanged=true;
    scheduleHair();
  });
  panel.querySelector('#faceExtraConsent').addEventListener('change',()=>{
    if(!panel.querySelector('#faceExtraConsent').checked){
      clearTimeout(hairTimer);generationId++;activeController?.abort();activeController=null;
      preview.classList.remove('face-generating');preview.setAttribute('aria-busy','false');
      panel.querySelectorAll('.face-actions button').forEach(button=>button.disabled=false);
      status.textContent='';return;
    }
    scheduleHair();
  });
  toggle.addEventListener('click',()=>panel.hidden?open():close());grid.addEventListener('change',draw);
  panel.querySelector('#faceExtraGenerate').addEventListener('click',async()=>{clearTimeout(hairTimer);const button=panel.querySelector('#faceExtraGenerate');button.disabled=true;try{await ensureRealPortrait()}catch{}finally{button.disabled=false}});
  panel.querySelector('#faceExtraSearch').addEventListener('click',async()=>{
    const t=copy[document.documentElement.lang]||copy.en;
    if(!panel.querySelector('#faceExtraConsent').checked){status.textContent=t[13];return}
    const button=panel.querySelector('#faceExtraSearch');button.disabled=true;status.textContent=t[14];
    try{clearTimeout(hairTimer);const data=await ensureRealPortrait(),features=state(),loaded=await bridge.openImage(data);bridge.setReference(loaded,data,generatedData&&generatedSignature===signature()?'AI portrait for selected traits':'Photo reference preview');bridge.getPhoto().uploaded=true;document.querySelector('#searchModel').value='searchapi';document.querySelector('#searchModel').dispatchEvent(new Event('change',{bubbles:true}));document.querySelector('#modeText').click();window.echoLenzFaceReference={query:peopleQuery(features),image:data,features:{...features}};document.querySelector('#textQuery').value=peopleQuery(features);document.querySelector('#textQuery').dispatchEvent(new Event('input',{bubbles:true}));document.querySelector('#searchBtn').click();close();}catch(error){if(!status.textContent)status.textContent=(realCopy[document.documentElement.lang]||realCopy.en)[2]}finally{button.disabled=false}
  });
  document.addEventListener('echo-reference-cleared',()=>{window.echoLenzFaceReference=null;history.length=0;section=0;originalVisible=false;previous=null;clearTimeout(hairTimer);hairChanged=false;generationId++;activeController?.abort();activeController=null;preview.classList.remove('face-generating');preview.setAttribute('aria-busy','false');panel.querySelectorAll('.face-actions button').forEach(button=>button.disabled=false);generatedData='';generatedSignature='';close();panel.querySelector('#faceExtraConsent').checked=false;status.textContent='';grid.querySelectorAll('select').forEach(select=>select.selectedIndex=0);hairSelect.value='long';previous=state();paintFaceUI();draw();});
  document.querySelector('#languageSelect')?.addEventListener('change',()=>{paint();paintFaceUI();draw()});paint();previous=state();paintFaceUI();draw();
})();
