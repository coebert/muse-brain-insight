"""Self-contained offline viewer for restricted, previously evaluated excerpts."""
from pathlib import Path
import sys,json,os,hashlib,math

HASH=lambda b:hashlib.sha256(b).hexdigest()
def build(run,challenge,output):
    os.umask(0o077)
    base=Path(__file__).resolve().parent
    if output.resolve().is_relative_to(base) and not output.resolve().is_relative_to(base/'local.nosync'):
        raise ValueError('private dashboard must stay outside tracked source')
    from verify_local import audit
    audit(run)
    read=lambda p:json.loads(p.read_text())
    metrics=read(run/'metrics.json')
    extra=read(run/'sensitivity.json')
    delay=read(run/'latency.json')
    key=HASH((run/'lock.json').read_bytes())
    if any(v['lock']!=key for v in (metrics,extra,delay)):raise ValueError('mixed results')
    if key!=(run/'lock.sha256').read_text().split()[0]:raise ValueError('lock mismatch')
    # No source IDs, absolute clocks, telemetry or persistent storage.
    records={};aliases={}
    for kind in ('transition','moaas'):
        entries=read(run/(kind+'-examples.json'))
        met=metrics[kind]
        expected=met['metrics'][met['selected']]
        if len(entries)!=expected['n']:raise ValueError('incomplete export')
        cm=[[0,0],[0,0]]
        for r in entries:
            r['alias']=aliases.setdefault(r['alias'],'R%02d'%(len(aliases)+1))
            r['t']=round(r['t']-r['start'],1)
            del r['start']
            if r['t']!=14:raise ValueError('time mismatch')
            if len(r['raw'])!=2 or any(len(x)!=1000 for x in r['raw']):raise ValueError('channel mismatch')
            if not 0<=r['score']<=1 or r['y'] not in (0,1):raise ValueError('malformed event')
            cm[r['y']][int(r['score']>=.5)]+=1
        if cm!=expected['cm']:raise ValueError('inconsistent outcomes')
        records[kind]=entries
    alpha=read(challenge)
    if alpha['source_sha256']!='a0a9131f04a66a89a0c5cbcee55ff40c3800abbc4f27ae3b6e6e34e0f67fc307':raise ValueError('figure mismatch')
    payload=json.dumps(dict(metrics=metrics,supplement=extra,latency=delay['directions'],examples=records,challenge=alpha),
                       separators=(',',':'),allow_nan=False).replace('<',r'\u003c')
    source=Path(__file__).with_name('viewer.html').read_text()
    if source.count('__PAYLOAD__')!=1:raise ValueError('template mismatch')
    output.parent.mkdir(exist_ok=True,parents=True)
    output.write_text(source.replace('__PAYLOAD__',payload))
    output.chmod(0o600)
    print('Restricted viewer written locally. Bytes',output.stat().st_size)

if __name__=='__main__':build(*(Path(x) for x in sys.argv[1:]))
