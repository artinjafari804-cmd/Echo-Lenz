import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const source=fs.readFileSync(new URL('../../site/index.html',import.meta.url),'utf8');
const start=source.indexOf('function applyInternalResults(');
const end=source.indexOf('function renderTextSearch(',start);
assert.ok(start>=0&&end>start);
const result={innerHTML:'',dataset:{},attributes:{},setAttribute(k,v){this.attributes[k]=v},removeAttribute(k){delete this.attributes[k]}};
const count={textContent:''};
const context={document:{documentElement:{lang:'en'},querySelector(selector){return selector==='#resultsContent'?result:selector==='#resultCounter'?count:null}},
  trf:key=>key,esc:value=>String(value),decorateResultLikes(rows){context.likesRows=rows},internalResultCards:()=>'<local-cards>',
  internetResultCards:()=>'<web-cards>',sourceErrorText:()=>'',lang:'en'};
vm.runInNewContext(source.slice(start,end)+'\nthis.render=renderSplitResults;',context);
const state={mode:'image',selectedModel:'simple',provider:'serpapi',internalStatus:'ok',internalError:null,
  internal:[{image_id:'car',score:.32}],internetStatus:'ok',internetError:null,internet:[{title:'Web'}],visual:null};
context.render(state);
assert.ok(result.innerHTML.includes('internalResultsHeading'));
assert.ok(result.innerHTML.includes('internetResultsHeading'));
assert.equal(count.textContent,'2');
assert.ok(result.innerHTML.indexOf('internetResultsHeading') < result.innerHTML.indexOf('internalResultsHeading'));
assert.equal(context.likesRows[0].title,'Web');
state.visual={'internal:car':{overall:60}};context.render(state);
assert.ok(result.innerHTML.includes('internalResultsHeading'));
state.visual={'internal:car':{overall:60.1}};context.render(state);
assert.ok(result.innerHTML.includes('internalResultsHeading'));
assert.equal(count.textContent,'2');
state.selectedModel='serpapi';context.render(state);
assert.ok(result.innerHTML.includes('internalResultsHeading'));
state.internal=[];context.render(state);assert.ok(!result.innerHTML.includes('internalResultsHeading'));console.log('Backend-approved local matches remain visible across providers; empty matches stay hidden.');
