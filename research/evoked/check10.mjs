import puppeteer from 'puppeteer-core'
import chromium from '@sparticuz/chromium'
import {strict as assert} from 'node:assert'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
const instance=await puppeteer.launch({executablePath:await chromium.executablePath(),args:chromium.args,headless:true})
try{
 const page=await instance.newPage(),errors=[]
 page.on('pageerror',e=>errors.push(String(e)))
 page.on('request',r=>{if(!r.url().startsWith('file:'))errors.push('external request')})
 for(const width of [1380,375,320]){
  await page.setViewport({width,height:910})
  await page.goto(pathToFileURL(resolve(process.argv[2],"MindGuard-EEG-Review-10.html")).href)
  assert.deepEqual(errors,[])
  await page.evaluate(()=>document.querySelectorAll("details").forEach(v=>v.open=true))
  for(const [k,counts] of Object.entries({press:[0,111,1006],late:[0,42,70],india:[0,4,371]})){
   await page.select('#site',k)
   for(const [i,u] of ['fixed','at_cut','balanced'].entries()){
    await page.select('#rule',u)
    assert.equal(await page.$eval('#outcome .cardsm div:nth-child(2) strong',el=>Number(el.innerText.replaceAll(',',''))),counts[i])
    const ok=await page.evaluate(()=>!(/undefined|null|NaN/.test(document.body.innerText)))
    assert.ok(ok)
   }
  }
  for(const s of ['1','4','8','16'])await page.select('#size',s)
  for(const k of ['press','late','focus']){
   await page.select('#view',k)
   for(const l of ['F3','F4','Fz','Cz','Pz','O1','O2','Oz'])await page.select('#lead',l)
   const q=await page.evaluate(()=>({width:document.body.scrollWidth,graphs:document.querySelectorAll('#graphs tbody tr').length,count:document.querySelectorAll('#curves svg path').length,missing:/undefined|NaN|null/.test(document.body.innerText)||[...document.querySelectorAll('svg path')].some(p=>p.getAttribute('d').includes('NaN'))}))
   assert.equal(q.graphs,16)
   assert.equal(q.count,2)
   assert.equal(q.missing,false)
   assert.ok(q.width<=width)
   assert.deepEqual(errors,[])
  }
  console.log('Offline viewer passed',width)
 }
}finally{await instance.close()}
