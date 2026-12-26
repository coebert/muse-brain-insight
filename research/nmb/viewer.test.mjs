// Software fixtures only. No fitted model, clinical cases, source IDs or real EEG.
import { JSDOM, VirtualConsole } from 'jsdom'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const template=readFileSync(new URL('./viewer.html',import.meta.url),'utf8')
assert.equal(template.split('__PAYLOAD__').length,2)
assert.ok(template.includes("connect-src 'none'"))
assert.doesNotMatch(template,/\bfetch\s*\(|XMLHttpRequest|WebSocket|sendBeacon|localStorage|(?:src|href)=/i)
let fits={}
for (const n of ['absolute','within']) for(const s of ['included','omitted']) for(const t of ['','_exclude5']){
 fits[n+'_'+s+t]={p:Array.from({length:t?5:6},()=>[.1,.55,.7]),counts:[0,1,3],exact:[0,1]}
}
const fixture={metrics:{lock:'fixture',oslo:{frontal:{protocol_rank:{auc:.5}}}},supplement:{},examples:{},
  latency:{ROC:{all:{events:2,with_two_usable:2,aligned:1,right_censored:1,median_s:16}}},
  challenge:{fits,alpha:Array.from({length:6},()=>[-10,-11,-12])}}
for (const key of ['transition','moaas']){
 const selected=key==='transition'?'spec':'wave'
 const M={metrics:{},selected,choice:{},exports:[],screen:{n:1,ood:1,abstention:.5},groups:{},excluded:{gap:1},
  stress:{},event_count:3,class_coverage:[{total:2,usable:1},{total:1,usable:1}]}
 for(const k of ['delta','ratio','linear','wave','spec','app','legacy']){
   M.metrics[k]={n:2,cm:[[0,1],[1,0]],auc:.5,interval:{auc:[0,1]},calibration:[{n:2,pred:.5,obs:.5}]}
   M.choice[k]={history:Array.from({length:30},(_,i)=>[2-i/20,1.5-i/40]),choice:{auc:.5},parameters:12}
   M.exports.push({kind:k,maximum_absolute_error:1e-7})
 }
 for(const k of ['attenuate','muscle','swap','motion','flat'])M.stress[k]={excluded:2,usable:0}
 fixture.metrics[key]=M
 fixture.supplement[key]={prior:M.metrics.app,contrasts:{app:{delta:0,interval:[-1,1]}}}
 fixture.examples[key]=[0,1].map(i=>({alias:'R0'+(i+1),raw:[Array(1000).fill(1),Array(1000).fill(-1)],spec:Array.from({length:29},()=>Array(12).fill(-4)),power:[1,2,3,4,5,6],drivers:{alpha:.1},y:i,score:1-i,scores:{wave:.5,spec:.6},suppression:{low_voltage_fraction:0},ood:i===1}))
}
fixture.metrics.transition.lag_comparison={guarded:{n:1,auc:.5},immediate:{n:1,auc:.5}}
const errors=[],consoleCapture=new VirtualConsole()
let lines=0
consoleCapture.on('jsdomError',e=>errors.push(String(e.cause||e)))
const {window}=new JSDOM(template.replace('__PAYLOAD__',JSON.stringify(fixture)),{
 runScripts:'dangerously',virtualConsole:consoleCapture,beforeParse(win){
 win.HTMLCanvasElement.prototype.getContext=()=>new Proxy({},{get:(o,key)=>o[key]||(()=>{lines++})})
 }})
const $=id=>window.document.getElementById(id)
const goto=page=>window.document.querySelector('[data-page="'+page+'"]').click()
const set=(key,v)=>{const a=$(key);a.value=v;a.dispatchEvent(new window.Event('change'))}
assert.deepEqual(errors,[])
assert.ok($('fig').textContent.includes('P5'))
set('deviation','_exclude5');set('fold','omitted')
assert.ok(!$('fig').textContent.includes('P5'))
for(const key of ['transition','moaas']){
 goto('review');set('end',key);set('filter','all')
 assert.equal($('casechoice').options.length,2)
 $('next').click();assert.ok($('sample').textContent.includes('R02'))
 $('zoom').click();$('prev').click()
 set('subject','R01');set('filter','ood');assert.match($('sample').textContent,/No matching/)
 set('subject','all');set('filter','err');assert.ok($('sample').textContent.includes('COEBIS-2'))
 goto('models');assert.ok($('view').textContent.includes('Calibration'))
 goto('stress');assert.ok($('view').textContent.includes('Perturbations'))
}
assert.ok(lines>2000)
assert.deepEqual(errors,[])
assert.equal(window.document.querySelectorAll('input,form,iframe,a').length,0)
window.close()
console.log('Local viewer · fixture interactions passed')
