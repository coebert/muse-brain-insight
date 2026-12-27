// Keep the actual MindGuard compatibility checks in the data path.
import {readFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
const mod = process.env.MG_APP_ROOT
  ? pathToFileURL(resolve(process.env.MG_APP_ROOT,'src/lib/eeg/harmonization.ts'))
  : new URL('../../src/lib/eeg/harmonization.ts',import.meta.url)
const {isHarmonizationFitCompatible, planHarmonization} = await import(mod.href)
const sources=JSON.parse(readFileSync(0,'utf8'))
const results=sources.map(source=>{
  const record=planHarmonization(source)
  if (!isHarmonizationFitCompatible(record,['delta','theta','alpha','beta']).compatible)
    throw Error('unsupported recording bandwidth')
  return record
})
process.stdout.write(JSON.stringify(results))
