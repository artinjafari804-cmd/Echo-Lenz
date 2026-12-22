import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const source=fs.readFileSync(new URL('../../site/index.html',import.meta.url),'utf8');
function slice(from,to){const a=source.indexOf(from),b=source.indexOf(to,a);assert.ok(a>=0&&b>a,`Missing i18n marker: ${from}`);return source.slice(a,b)}
const program=[
  slice('const T={','const localizedPhotoLabels='),
  slice('const depthCopy=',"$$('[data-local-sample]')"),
  slice('const premiumEnglish=','const pc='),
  slice('const conceptLabels=','function paintLibrary'),
  source.split(/\r?\n/).find(line=>line.startsWith('const visualEffectLabels=')),
  slice('const LANGS=','PHOTO_LIBRARY.splice(0);'),
  slice('const randomCopy=','let refreshModeCopy=()=>{};'),
].join('\n');
const ctx={};vm.runInNewContext(program+'\nthis.translations=T;this.grades=qualityGrades',ctx);
const keys=new Set([
  ...[...source.matchAll(/data-i="([^"]+)"/g)].map(match=>match[1]),
  ...[...source.matchAll(/\btrf?\('([^']+)'\)/g)].map(match=>match[1]),
]);
const langs=['en','ar','fr','hi','zh','es','de'];
for(const lang of langs){
  const missing=[...keys].filter(key=>!ctx.translations[lang]?.[key]);
  assert.deepEqual(missing,[],`${lang} has untranslated interface keys`);
  assert.ok(ctx.translations[lang].captionTitle);
  assert.ok(ctx.translations[lang].captionLoading);
  assert.ok(ctx.translations[lang].captionUnavailable);
  assert.ok(ctx.grades[lang]?.Excellent);
}
for(const lang of langs.slice(1))assert.notEqual(ctx.translations[lang].captionTitle,ctx.translations.en.captionTitle);
console.log(JSON.stringify({languages:langs,interface_keys:keys.size,caption_and_quality_localized:true}));
