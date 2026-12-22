import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
let commands=[];
const methods=['beginPath','moveTo','lineTo','bezierCurveTo','quadraticCurveTo','closePath','fill','stroke','fillRect','ellipse','save','restore','clip'];
class Path {constructor(){this.commands=[]}}
for(const name of methods)Path.prototype[name]=function(...args){this.commands.push([name,...args])};
const raw={};
for(const name of methods)raw[name]=(...args)=>commands.push([name,...args.map(a=>a instanceof Path?a.commands:a)]);
for(const name of ['createLinearGradient','createRadialGradient'])raw[name]=(...args)=>({addColorStop:(...stop)=>commands.push([name,...args,...stop])});
const ctx=new Proxy(raw,{set(target,key,value){commands.push([key,value]);target[key]=value;return true}});
const canvas={isConnected:true,dataset:{},getContext:()=>ctx};
const sandbox={window:{},Path2D:Path,Math,JSON,parseInt};
vm.runInNewContext(fs.readFileSync(new URL('../../site/face-renderer.js',import.meta.url),'utf8'),sandbox);
const base={gender:'woman',face:'oval',skin:'#f3c4a4',eyes:'almond',brows:'soft',nose:'small',mouth:'soft',hair:'long',hairColor:'#211b29',eyeColor:'any',hairTexture:'any',expression:'any'};
const choices={gender:['woman','man'],face:['oval','round','square'],skin:['#f3c4a4','#d99c79','#a96645','#684337'],eyes:['almond','round','narrow'],brows:['soft','arched','bold'],nose:['small','straight','wide'],mouth:['soft','full','smile'],hair:['short','medium','long','curly'],hairColor:['#211b29','#5b342b','#a66b37','#d5b470','#656671'],eyeColor:['any','brown','blue','green','hazel','gray'],hairTexture:['any','straight','wavy','curly','coily'],expression:['any','neutral','gentle smile','broad smile']};
for(const [key,values] of Object.entries(choices)){
 const hashes=[];
 for(const value of values){commands=[];await sandbox.window.echoDrawPortrait(canvas,{...base,[key]:value});hashes.push(createHash('sha256').update(JSON.stringify(commands)).digest('hex'))}
 assert.ok(new Set(hashes).size>=2,`${key} has no rendering effect`);
}
assert.equal(canvas.dataset.previewKind,'illustration');
console.log('PASS: all 12 controls change drawing commands. Pixel/browser verification is a separate test.');
