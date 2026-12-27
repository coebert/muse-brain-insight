"""Generate an entirely private waveform review for a single verified NMT research file."""
import argparse
import json
import os
from pathlib import Path
import numpy as np
from acquire05 import private,hashed,restore,LEADS
from features05 import load,records,NAMES,LABELS
from fit05 import frozen,score,scaled,usable
from results05 import predictions


def clinical(*args,**kwargs):
    """Unconditional. The research scores have no authorised clinical interface."""
    return dict(action="abstain",state=None,confidence=None,depth=None,awareness=None,
                amplitude=None,reason="Research only. No clinical validation or verified amplitude.")


def explanation(m,x):
    # Signed change in study score when an entire family is fixed at its fitting centre.
    cols=np.arange(len(LABELS))%len(NAMES)
    centre=np.asarray(m["scale"]["centre"])
    base=score(m,x)
    values=[]
    for i in range(len(NAMES)):
        q=x.copy()
        q[:,cols==i]=centre[cols==i]
        values.append(base-score(m,q))
    result=[]
    for v in np.array(values).T:
        result.append([f"{NAMES[j]} {v[j]:+.3f}" for j in np.argsort(-abs(v))[:3]])
    return result


def detail(data,t,choice,root):
    models=frozen(root)
    m=models[t]
    rows=[r for r in load(root,"assessment") if r["split"]=="test" and (r["y"]>0).any()]
    if not 1<=choice<=len(rows):
        raise ValueError("outside eligible recording ordinals")
    r=rows[choice-1]
    src=next(item for item in records(root,"assessment") if item["row"]["id"]==r["id"])
    p=root/"waves"/(str(r["id"])+".npz")
    if hashed(p)!=src["hash"]:
        raise ValueError("waveforms changed")
    predictions([r],models)
    mask,y=usable(r,t)
    if not mask.any():
        raise ValueError("no usable contrast")
    with np.load(p) as q:
        x=restore(q).astype("float64")
    z=(x-x.mean(2,keepdims=True))/np.maximum(x.std(2,keepdims=True),1.e-10)
    why=explanation(m,r["X"][mask])
    warnings=scaled(r["X"][mask],m["scale"])[1]>.1
    for n,i in enumerate(np.flatnonzero(mask)):
        p=float(r["scores"][t][i])
        j=np.flatnonzero((int(r["tags"][i])>>np.arange(19))&1)
        status=("Hit" if y[i] else "Unmarked flag") if p>=m["cut"] else ("Miss" if y[i] else "Unmarked")
        data.append(dict(sec=int(2*i),label=["Unmarked","Spike or sharp","Delta"][int(r["y"][i])],
              status=status,score=p,compare=float(r["scores"]["old"][i]),cut=m["cut"],explain=why[n],
              tags=[LEADS[k] for k in j],warn=bool(warnings[n] or abs(p-m["cut"])<.05),
              waves=np.rint(z[i]*100).astype("int16").tolist()))
    return dict(data=data,leads=LEADS,record=choice,task=t,all=len(mask),bad=int((~r["clean"]).sum()))


PAGE="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard · Private EEG review</title><style>
body{margin:2% auto;padding:0 14px;background:#f2f6f8;color:#14364b;max-width:1100px;font:16px/1.55 system-ui}b{color:#993d21}
select,button{padding:.55rem;margin:4px 2px;border:1px solid #8ba7b4;border-radius:5px;background:white;color:inherit}
canvas{width:100%;display:block;background:#09273a}#text,p{margin:12px 0}h1{font-size:1.55rem;margin-bottom:0}#line{overflow:auto}#line canvas{min-width:700px}
</style><header>MindGuard / 05 · Private waveform review · <b>Clinical output withheld</b></header>
<h1 id="head"></h1><p id="coverage"></p>
<label>Filter <select id="filter"><option>All</option><option>Miss</option><option>Unmarked flag</option><option>Hit</option><option>Unmarked</option></select></label>
<button id="prev">Earlier</button><select id="time" aria-label="Window"></select><button id="next">Later</button>
<div id="text" role="status"></div><div id="line"><canvas id="wave" width="1100" height="630"></canvas></div>
<p>Two seconds from the public recording. Each lead is centred in its own standard deviations, displayed within ±4. Amber denotes a CSV channel tag. Timing uses the CSV origin hypothesis.</p>
<label>Local spectrum for <select id="lead"></select></label>
<canvas id="spec" width="1100" height="155"></canvas>
<p>Sliding 500 ms Hann spectrum. Relative log power from 2 to 30 Hz, 2 Hz bins, 40 ms steps. Correlated descriptors make the effects of replacing one feature family with fitting means non-additive. Warnings are exploratory. Unmarked intervals can contain unannotated events. No clinical meaning, seizure exclusion or consciousness inference. Keep this file private.</p>
<script>
const S=__PAYLOAD__, by=id=>document.getElementById(id), T=by('time'), L=by('lead');
by('head').textContent='Recording '+S.record+' · '+S.task+' against unmarked time';
by('coverage').textContent=S.data.length+' of '+S.all+' windows eligible · '+S.bad+' failed signal checks · other or uncertain annotations omitted.';
for(const k of S.leads)L.add(new Option(k,k));
function plot(){
 let e=S.data[+T.value], w=by('wave'),c=w.getContext('2d'),ctx=by('spec').getContext('2d');
 c.clearRect(0,0,w.width,w.height);ctx.clearRect(0,0,1100,155);
 if(T.selectedIndex<0){by('text').textContent='No windows in this category.';return}
 by('text').textContent=e.status+' · '+e.label+' · study score '+e.score.toFixed(3)+' / cut '+e.cut.toFixed(3)+' · previous any-mark score '+e.compare.toFixed(3)+(e.warn?' · warning':'')+' · largest effects  '+e.explain.join(' / ');
 c.fillStyle='#26495d';for(let j=0;j<=10;j++)c.fillRect(64+100*j,0,1,609);
 c.font='15px system-ui';c.fillStyle='#a6cbd3';for(let j=0;j<=4;j++)c.fillText((j*.5).toFixed(1)+' s',54+250*j,625);
 e.waves.forEach((a,i)=>{let y=i*32+18;c.strokeStyle=c.fillStyle=e.tags.includes(S.leads[i])?'#ffbd66':'#7cddd5';
 c.fillText(S.leads[i],10,y+5);c.beginPath();a.forEach((v,j)=>c.lineTo(64+1000*j/399,y-Math.max(-400,Math.min(400,v))*.037));c.stroke()});
 let a=e.waves[L.selectedIndex],grid=[],m=-Infinity;
 for(let i=0;i<=300;i+=8){let col=[];for(let f=1;f<=15;f++){let x=0,y=0;for(let j=0;j<100;j++){
 let t=j*2*Math.PI*f/100,h=a[i+j]*(.5-.5*Math.cos(2*Math.PI*j/99));x+=Math.cos(t)*h;y+=Math.sin(t)*h}
 let v=10*Math.log10(.00001+x*x+y*y);m=Math.max(m,v);col.push(v)}grid.push(col)}
 grid.forEach((col,i)=>col.forEach((v,j)=>{let b=Math.max(0,1+(v-m)/42);ctx.fillStyle='hsl('+(220-b*168)+',72%,'+(10+b*56)+'%)';ctx.fillRect(64+i*26.5,145-j*10,27,10)}));
 ctx.fillStyle='white';ctx.font='15px system-ui';ctx.fillText('30 Hz',5,17);ctx.fillText('2 Hz',5,149)
}
function list(){T.length=0;S.data.forEach((e,i)=>{if(by('filter').value==='All'||e.status===by('filter').value)T.add(new Option(e.sec+' s · '+e.status,i))});plot()}
by('filter').onchange=list;T.onchange=L.onchange=plot;
by('prev').onclick=()=>{if(T.selectedIndex>0)T.selectedIndex--;plot()};by('next').onclick=()=>{if(T.selectedIndex+1<T.length)T.selectedIndex++;plot()};list()
</script></html>"""


def create(root,task,number):
    out=private(root/"private_review")
    data=detail([],task,number,root)
    (out/f"{task}_{number}.html").write_text(PAGE.replace("__PAYLOAD__",json.dumps(data,allow_nan=False,separators=(",",":"))))


if __name__=="__main__":
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root")
    ap.add_argument("--number",type=int,default=1)
    ap.add_argument("--task",choices=("any","sharp","delta"),default="any")
    args=ap.parse_args()
    create(private(args.root),args.task,args.number)
