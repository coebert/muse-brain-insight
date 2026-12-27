import {readFileSync} from "node:fs"
import {pathToFileURL} from "node:url"
import {resolve} from "node:path"
const path=process.env.MG_APP_ROOT ? pathToFileURL(resolve(process.env.MG_APP_ROOT,"src/lib/eeg/harmonization.ts")) : new URL("../../src/lib/eeg/harmonization.ts",import.meta.url)
const {planHarmonization,isHarmonizationFitCompatible}=await import(path.href)
const records=JSON.parse(readFileSync(0,"utf8")).map(({source,bands})=>{
 if (!bands.length || !bands.every(b=>["theta","alpha","beta"].includes(b))) throw Error("unsupported study band")
 const rec=planHarmonization(source)
 if(!isHarmonizationFitCompatible(rec,bands).compatible) throw Error("cannot harmonise required bands")
 return rec
})
process.stdout.write(JSON.stringify(records))
