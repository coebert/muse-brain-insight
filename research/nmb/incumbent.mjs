// Offline evaluation adapter. Read and transform the project's TypeScript on this machine.
// No code or voltages are fetched over the network. Original estimator state resets per interval.
import {readFileSync} from 'node:fs'
import {stripTypeScriptTypes} from 'node:module'
import {createInterface} from 'node:readline'
const read = name => readFileSync(new URL('../../src/lib/eeg/'+name,import.meta.url),'utf8')
const js = p => stripTypeScriptTypes(read(p).replace('constructor(private readonly c: BiquadCoeffs) {}','constructor(c) {this.c=c}').replace(/private readonly (covariates|model):/g,'$1:').replace(/\) \{\}\s+reset\(/,') {this.covariates=covariates;this.model=model}\n reset('))
const moduleURL = s=>'data:text/javascript;base64,'+Buffer.from(s).toString('base64')
const dsp=moduleURL(js('dsp.ts'))
const code=js('coebis-v2.ts').replace(/from ["']\.\/dsp["']/,'from "'+dsp+'"')
 .replace(/import weights from ["']\.\/coebis-v2-weights\.json["'];/,'const weights='+read('coebis-v2-weights.json')+';')
const {CoebisV2Estimator,coebisV2Applicability}=await import(moduleURL(code))
for await (const line of createInterface({input:process.stdin})) {
 const {hz,channels,samples}=JSON.parse(line)
 if(coebisV2Applicability(null,hz,channels)==='extrapolated')throw Error('unsupported input')
 const values=samples.map(raw=>{
    const e=new CoebisV2Estimator()
    let v
    for(let k=4*hz;k<=raw.length;k+=hz) v=e.update(Float64Array.from(raw.slice(k-4*hz,k)),hz,1)
    return v.index
 })
 console.log(JSON.stringify(values.reduce((a,b)=>a+b,0)/values.length))
}
