/* Query categories use whole words, never provider text or result metadata. */
(() => {
  const vocabulary = {
    food: 'food|drink|meal|pizza|burger|bread|coffee|tea|restaurant|cafe|cooked|fried|rice|salad|fruit|apple|banana|cake|خوراکی|غذا|نوشیدنی|رستوران|میوه|طعام|مطعم|قهوة|nourriture|repas|café|essen|lebensmittel|comida|alimento|खाना|भोजन|食品|食物|餐厅',
    fashion: 'fashion|dress|dresses|shirt|shirts|shoe|shoes|clothing|outfit|jacket|trousers|skirt|لباس|پوشاک|کفش|پیراهن|ملابس|فستان|حذاء|robe|vêtement|vêtements|chaussures|kleidung|kleid|schuhe|ropa|vestido|zapatos|कपड़े|पोशाक|जूते|服装|衣服|裙子|鞋',
    living: 'cat|cats|dog|dogs|bird|birds|animal|animals|person|people|human|humans|man|woman|men|women|girl|boy|child|children|face|portrait|flower|plant|fish|butterfly|horse|lion|tiger|elephant|monkey|snake|frog|sheep|cow|rabbit|macaw|parrot|cardinal|sparrow|eagle|duck|penguin|crow|blackbird|wildlife|squirrel|deer|zebra|giraffe|bear|wolf|spider|insect|pet|puppy|kitten|shepherd|حیوان|انسان|گربه|سگ|پرنده|موجود|زن|مرد|کودک|چهره|گیاه|گل|ماهی|اسب|شیر|فیل|حيوان|قطة|كلب|طائر|امرأة|رجل|طفل|وجه|chat|chien|oiseau|oiseaux|femme|homme|enfant|visage|animal|plante|katze|hund|vogel|vögel|frau|mann|kind|gesicht|tier|pflanze|gato|perro|pájaro|mujer|hombre|niño|rostro|planta|बिल्ली|कुत्ता|पक्षी|महिला|पुरुष|बच्चा|चेहरा|जानवर|猫|狗|鸟|人|女人|男人|儿童|脸|动物|植物|鱼',
    industry: 'industry|machine|machines|machinery|factory|robot|car|cars|truck|engine|vehicle|industrial|tractor|motorcycle|bus|train|bicycle|computer|صنعت|ماشین|خودرو|کارخانه|موتور|ربات|سيارة|مصنع|آلة|voiture|usine|camion|industrie|auto|fabrik|maschine|fahrzeug|coche|fábrica|máquina|vehículo|कार|मशीन|कारखाना|汽车|工厂|机器|车辆',
    nature: 'nature|mountain|mountains|forest|sea|lake|river|desert|landscape|ocean|waterfall|beach|sunset|طبیعت|کوه|جنگل|دریا|دریاچه|رودخانه|بیابان|طبيعة|جبل|غابة|بحر|forêt|montagne|mer|rivière|natur|wald|berg|meer|naturaleza|bosque|montaña|río|प्रकृति|पहाड़|जंगल|नदी|自然|山|森林|海|湖|河'
  };
  const groups=Object.fromEntries(Object.entries(vocabulary).map(([key,words])=>[key,new Set(words.split('|'))]));
  window.echoSearchCategory = text => {
    const cleaned=String(text||'').normalize('NFKC').toLowerCase().replace(/(^|\s)-\S+/g,' ');
    const tokens=new Set(cleaned.match(/[\p{L}\p{M}]+/gu)||[]);
    for(const token of [...tokens])if(token.length>3&&token.endsWith('s'))tokens.add(token.slice(0,-1));
    if(typeof Intl.Segmenter==='function'){
      for(const item of new Intl.Segmenter(undefined,{granularity:'word'}).segment(cleaned)){
        if(item.isWordLike)tokens.add(item.segment);
      }
    }
    for(const [key,words] of Object.entries(groups)){
      if([...tokens].some(word=>words.has(word)))return key;
    }
    return 'other';
  };
})();
