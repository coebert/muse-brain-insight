import puppeteer from 'puppeteer-core';import chromium from '@sparticuz/chromium';import {strict as assert} from 'node:assert';import {resolve} from 'node:path';import {pathToFileURL} from 'node:url';
const browser=await puppeteer.launch({executablePath:await chromium.executablePath(),args:chromium.args,headless:true});
try{const page=await browser.newPage(),errors=[];page.on('pageerror',e=>errors.push(String(e)+' '+e.stack));page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push('network')});
for(const width of [1370,375,320]) {await page.setViewport({width,height:930});await page.goto(pathToFileURL(resolve(process.argv[2],'MindGuard-EEG-Review-09.html')).href);

assert.deepEqual(errors,[]);
await page.evaluate(()=>document.querySelectorAll('details').forEach(b=>b.open=true));
for(const k of ['pre','early']) {await page.select('#timing',k);await page.select('#epoch',k);
for(const [i,v] of ['fixed','lower'].entries()){await page.select('#cut',v);
const miss=await page.$eval('#outcome .cardsm div:nth-child(2) strong',e=>Number(e.innerText));assert.equal(miss,k==='pre'?[208,20][i]:[189,35][i])}
for(const l of ['F3','F4','Fz','Cz','Pz','O1','O2','Oz'])await page.select('#lead',l);
const check=await page.evaluate(()=>({width:document.body.scrollWidth,graphs:document.querySelectorAll('#graphs tbody tr').length,tables:document.querySelectorAll('table').length,missing:document.body.innerText.match(/.{0,15}(undefined|NaN|null).{0,20}/g),svg:document.querySelectorAll('svg path').length,missingpath:[...document.querySelectorAll('svg path')].some(p=>p.getAttribute('d').includes('NaN'))}))
assert.equal(check.graphs,11);assert.equal(check.svg,6);assert.equal(check.missing,null);assert.equal(check.missingpath,false);assert.ok(check.width<=width);assert.deepEqual(errors,[])}}
}finally{await browser.close()}