import {JSDOM,VirtualConsole} from 'jsdom'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
import {webcrypto} from 'node:crypto'
const src=readFileSync(new URL('./MindGuard-Research.html',import.meta.url),'utf8')
assert.ok(src.includes("connect-src 'none'"))
assert.doesNotMatch(src,/\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|localStorage|(?:src|href)=|__PAYLOAD__/i)
for (const url of ['file:///review.html','https://example.invalid/']){
 const err=[],cap=new VirtualConsole()
 cap.on('jsdomError',e=>err.push(String(e.cause||e)))
 const {window:w}=new JSDOM(src,{url,runScripts:'dangerously',virtualConsole:cap})
 const $=id=>w.document.getElementById(id)
 const show=page=>w.document.querySelector('[data-page="'+page+'"]').click()
 assert.deepEqual(err,[])
 assert.match($('view').textContent,/1 of 6/)
 for (const k of ['transition','moaas']){
  show('models');$('end').value=k;$('end').dispatchEvent(new w.Event('change'))
  assert.match($('view').textContent,k==='transition'?/0\.6288/:/0\.8528/)
  show('stress');assert.match($('view').textContent,/Screening/)
  show('review');assert.equal($('files').disabled,url.startsWith('https:'))
  if(url.startsWith('file:')){
   await $('files').onchange({target:{files:[]}})
   assert.match($('msg').textContent,/Could not verify/)
   const bad={name:'lock.json',text:async()=>'modified'}
   Object.defineProperty(w,'crypto',{value:webcrypto,configurable:true})
   Object.assign(w,{TextEncoder})
   await $('files').onchange({target:{files:[bad]}})
   assert.match($('msg').textContent,/Could not verify/)
  }
 }
 assert.deepEqual(err,[])
 w.close()
}
console.log('Aggregate dashboard and local-only boundary passed')

/* Check folder ingestion with a nonclinical pinned test key. No real files. */
const v = new VirtualConsole(), errors=[]
v.on('jsdomError',e=>errors.push(String(e.cause||e)))
const lock='fixture-only'; const pin=Buffer.from(await webcrypto.subtle.digest('SHA-256',new TextEncoder().encode(lock))).toString('hex')
const {window:w}=new JSDOM(src.replaceAll(/fbec4d36ca7b2565b5925a7fac5f39dcfeb2bb1bc123636575b9227d6da167dc/g,pin),{
 url:'file:///fixture.html',runScripts:'dangerously',virtualConsole:v,beforeParse(win){
 Object.defineProperty(win,'crypto',{value:webcrypto,configurable:true});Object.assign(win,{TextEncoder})
 win.HTMLCanvasElement.prototype.getContext=()=>new Proxy({},{get:(o,k)=>o[k]||(()=>{})})
 }})
const metrics={lock:pin},files=[{name:'lock.json',text:async()=>lock}]
for(const [k,m,selected] of [['transition',[[30,28],[20,50]],'spec'],['moaas',[[45,22],[44,551]],'wave']]){
 metrics[k]={selected,metrics:{[selected]:{cm:m}}}
 const samples=[]
 for(let a=0;a<2;a++)for(let b=0;b<2;b++)for(let i=0;i<m[a][b];i++){
  samples.push({raw:[Array(1000).fill(1),Array(1000).fill(2)],t:14,start:0,y:a,score:b,alias:'private-id',
   scores:{},spec:[[0]],drivers:{},suppression:{},power:[]})
 }
 files.push({name:k+'-examples.json',text:async()=>JSON.stringify(samples)})
}
files.push({name:'metrics.json',text:async()=>JSON.stringify(metrics)})
for(const name of ['sensitivity.json','latency.json']) files.push({name,text:async()=>JSON.stringify({lock:pin})})
w.document.querySelector('[data-page="review"]').click()
await w.document.getElementById('files').onchange({target:{files}})
assert.match(w.document.body.textContent,/Recorded EEG/)
assert.doesNotMatch(w.document.getElementById('sample').textContent,/private-id/)
assert.deepEqual(errors,[])
w.close()
console.log('Fixture-only folder ingestion and aliasing passed')
