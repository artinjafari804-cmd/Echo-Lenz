import {parseHTML} from './vendor/linkedom.mjs';
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';

const page=fs.readFileSync(new URL('../../site/index.html',import.meta.url),'utf8');
const script=page.match(/<script id="studio-cleanup-script">([\s\S]*?)<\/script>/)?.[1];
assert.ok(script);
const {window}=parseHTML(`<html lang="en"><body><section id="studio"><div class="search-control">
<div id="comparisonCollection"></div><p id="onlineSearchHelp"></p><span class="studio-keyboard-hint"></span>
<div class="privacy-note"></div><label id="segmentationProviderWrap"></label><label id="internetConsentWrap"></label>
<button id="searchBtn"></button></div><div id="uploadCaptionBox"><section id="imageQuality"></section></div></section>
<select id="languageSelect"></select></body></html>`);
const document=window.document;
vm.runInNewContext(script,{document});
document.dispatchEvent(new window.Event('DOMContentLoaded'));
const advanced=document.querySelector('#studioAdvanced');
assert.ok(advanced&&advanced.querySelectorAll(':scope > :not(summary)').length===5);
assert.ok(!advanced.hasAttribute('open'));
assert.ok(!advanced.contains(document.querySelector('#internetConsentWrap')));
assert.ok(document.querySelector('#qualityDisclosure #imageQuality'));
assert.equal(document.querySelectorAll('#searchBtn').length,1);
console.log('Compact Studio settings and quality disclosure passed.');
