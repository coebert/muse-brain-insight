"""Local-only integrity and reporting audit. Standard library only. Never opens the reserve."""
from pathlib import Path
import json,sys,hashlib,os
from collections import Counter
ROOT=Path(__file__).resolve().parent
PIN='fbec4d36ca7b2565b5925a7fac5f39dcfeb2bb1bc123636575b9227d6da167dc'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,reason):
    if not ok:raise ValueError(reason)
def audit(run,original=False):
    read=lambda n:json.loads((run/n).read_text())
    key=sha(run/'lock.json')
    require(not original or key==PIN,'This is not the original internal fit')
    require(key==(run/'lock.sha256').read_text().split()[0],'invalid lock')
    lock=read('lock.json')
    expected={'models.py','train.py','safety.py','dose.py','analysis_data.py','cohort.py','statistics_nmb.py','incumbent.mjs'}
    require(set(lock['code'])==expected,'unexpected source list')
    for name,h in {**lock['code'],'protocol.json':lock['protocol']}.items():
        require(sha(ROOT/name)==h,'source mismatch '+name)
    require(lock['version']=='nmb-01','wrong version')
    results=read('metrics.json')
    for data in [results,read('sensitivity.json'),read('latency.json')]:
        require(data['lock']==key,'mixed evaluation')
    dev=read('development.json');test=read('test-inputs.json')
    allcases=dev+test
    require(len({r['id'] for r in allcases})==146==len(allcases),'wrong participant groups')
    require(len({r['sha256'] for r in allcases})==146,'repeated source recording')
    require(Counter(r['split'] for r in dev)=={'train':80,'choose':18,'calibrate':18},'development allocation')
    require(len(test)==30 and all(r['split']=='test' for r in test),'internal set')
    require(all(r['nmb']=='unknown' for r in allcases),'exposure drift')
    require(results['awake']['scored']==0 and results['awake']['false_reassurance_rate'] is None,'invalid NMB claim')
    for end in ('transition','moaas'):
        task=lock['outcomes'][end];event=results[end]
        require(set(task['models'])=={'spec','wave','delta','linear','ratio','legacy'},'incomplete model family')
        for name,spec in task['models'].items():
            require(sha(run/(end+'-'+name+'.pt'))==spec['weights_sha256'],'checkpoint mismatch')
        require(event['selected']==task['selected'],'selection drift')
        require(event['clinical_status']=='abstain' and event['ordinary_abstention']==1,'unsafe status')
        require({'wave','spec',task['selected']}=={i['kind'] for i in event['exports']},'missing export')
        for exp in event['exports']:
            name=end+'-'+exp['kind']
            require(exp==read(name+'.io.json') and sha(run/(name+'.onnx'))==exp['onnx_sha256'],'ONNX mismatch')
            require(0<=exp['maximum_absolute_error']<=1e-5 and exp['consciousness_inference'] is None,'unsafe export')
        raw=read(end+'-examples.json')
        require({r['alias'] for r in raw}<={r['id'] for r in test},'wrong study IDs')
        cm=[[0,0],[0,0]]
        for r in raw:
            require(abs(r['t']-r['start']-14)<.001 and 0<=r['score']<=1,'event mismatch')
            cm[r['y']][int(r['score']>=.5)]+=1
        require(cm==event['metrics'][event['selected']]['cm'],'incorrect classification totals')
        if original:
            require(cm=={'transition':[[30,28],[20,50]],'moaas':[[45,22],[44,551]]}[end],'original totals disagree')
        print(end,task['selected'],len(raw),'verified internal events')
    return key
if __name__=='__main__':print('Verified',audit(Path(sys.argv[1]),'--original' in sys.argv[2:]))
