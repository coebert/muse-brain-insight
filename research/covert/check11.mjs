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
  await page.goto(pathToFileURL(resolve(process.argv[2],"MindGuard-EEG-Review-11.html")).href)
  assert.deepEqual(errors,[])
  await page.evaluate(()=>document.querySelectorAll("details").forEach(v=>v.open=true))
  for(const [idx,n] of [613,989,1058].entries()){
   await page.select("#limit",String(idx))
   assert.equal(await page.$eval('#pairs .card strong',e=>Number(e.innerText.replaceAll(',',''))),n)
  }
  for(const [k,counts] of Object.entries({overt:[422,1],imagery:[2217,956],us_overt:[4609,106],us_imagery:[4592,1911]})){
   await page.select('#site',k)
   const first=await page.$eval('#choice',e=>e.value)
   const options=await page.$$eval('#choice option',els=>els.map(e=>e.value))
   assert.equal(options.length,k.startsWith("us_")?5:6)
   for(const key of options){
    await page.select('#choice',key)
    for(const [i,u] of ['forced','selective'].entries()){
     await page.select('#cut',u)
     const state=await page.evaluate(()=>({count:[...document.querySelectorAll('#confusion strong')].reduce((s,e)=>s+Number(e.innerText.replaceAll(',','')),0),
       width:document.body.scrollWidth,missing:/undefined|null|NaN/.test(document.body.innerText)}))
     if(key===first)assert.equal(state.count,counts[i])
     assert.ok(state.width<=width)
     assert.ok(!state.missing)
    }
   }
  }
  for(const k of ['imagery','overt']){
   await page.select('#view',k)
   for(const ch of ['C3','C4']){
    await page.select('#lead',ch)
    const q=await page.evaluate(()=>({graphs:document.querySelectorAll('#graphs tbody tr').length,count:document.querySelectorAll('svg').length,missing:[...document.querySelectorAll('svg path')].some(p=>/NaN|undefined|Infinity/.test(p.getAttribute('d')))}))
    assert.equal(q.graphs,10)
    assert.equal(q.count,3)
    assert.equal(q.missing,false)
   }
  }
  assert.deepEqual(errors,[])
  console.log('Offline viewer passed',width)
 }
 if(process.argv.includes('--private-reviews')){
  for(const task of ['imagery','overt']){
   await page.goto(pathToFileURL(resolve(process.argv[2],"private-review",task+"-error-1.html")).href)
   assert.deepEqual(errors,[])
   assert.ok(await page.$eval('#summary',e=>e.innerText.startsWith('Error 1 of ')))
   for(const lead of ['C3','C4']){
    await page.select('#lead',lead)
    assert.ok(await page.evaluate(()=>[...document.querySelectorAll('canvas')].every(e=>{
     const pixels=e.getContext('2d').getImageData(0,0,e.width,e.height).data
     return pixels.filter((x,i)=>i%4===3&&x>100).length>2000
    })))
   }
   assert.deepEqual(errors,[])
   console.log('Private review passed',task)
  }
 }
}finally{await instance.close()}
