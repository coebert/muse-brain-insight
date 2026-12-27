"""Optional, private one-trial review from a completed run. Never publish the output."""
import argparse,os,sys,json,io
import numpy as np
from scipy.signal import spectrogram
from scipy.io import loadmat
from read11 import private,hashed,require,load,partition,roster,fetch,sha,BASE,preprocess,muscle
from fit11 import TASKS,locked,group,subset,split,digest
from evaluate11 import score

def select(root,task,error,ordinal):
    lock=locked(root)
    result=json.loads((root/"results.json").read_text())
    require(result["lock"]==hashed(root/"model/lock.json") and result["assessment"]==digest(root,True),"wrong assessment")
    d=split(root,"test")
    idx=np.flatnonzero(group(d,task))
    best=lock["tasks"][task]["chosen"]
    e=subset(d,idx)
    p=score(root,lock,task,best,e)[0]
    use=np.flatnonzero(((p>=.5)!=e["y"])==error)
    require(1<=ordinal<=len(use),"ordinal outside available decisions")
    j=use[ordinal-1]
    row=idx[j]
    person=int(d["person"][row])
    side=int(d["y"][row])
    mode=int(d["mode"][row])
    same=(d["person"]==person)&(d["mode"]==mode)&(d["y"]==side)
    offset=int(same[:row].sum())
    one=subset(d,np.array([row]))
    k=TASKS[1-TASKS.index(task)]
    refs={family:float(score(root,lock,family,lock["tasks"][family]["chosen"],one)[0][0]) for family in (task,k)}
    refs["fixation control"]=float(score(root,lock,task,"prior",one)[0][0])
    refs["muscle control"]=float(score(root,lock,task,"muscle",one)[0][0])
    require(abs(refs[task]-p[j])<1e-5 and partition()[person]=="test","replay mismatch")
    return person,side,mode,offset,one,refs,len(use)

def signals(person,side,mode,offset,one):
    items,leads=roster()
    entry=items[person]
    b=fetch(BASE,entry["path"],entry)
    e=loadmat(io.BytesIO(b),simplify_cells=True,variable_names=["eeg"])["eeg"]
    name=("movement","imagery")[mode]+"_"+("left","right")[side]
    raw=e[name][leads+[64,65,66,67],offset*3584:(offset+1)*3584]
    require(sha(raw[:2].astype("<f4").tobytes())==one["digest"][0],"original segment mismatch")
    for k,a in [("x",raw[None,:-4,1535:2559]),("pre",raw[None,:-4,:1023])]:
        x,ok=preprocess(a,512)
        require(ok.all() and np.allclose(x,one[k],atol=1e-6),"crop mismatch")
    r,ok=muscle(raw[None,-4:])
    require(ok.all() and np.allclose(r,one["ratio"]),"EMG replay")
    # Plot the original samples, expressed only in channel-relative units.
    x=raw[[0,1,-4,-3,-2,-1]].astype(float)
    x-=x.mean(-1,keepdims=True)
    require(x.std(-1).min()>0,"flat review")
    x/=x.std(-1,keepdims=True)
    f,t,p=spectrogram(x[:2],512,window="hann",nperseg=256,noverlap=240,nfft=512,axis=-1)
    p=p[:,1:41]
    p/=np.maximum(p.sum(1,keepdims=True),1e-18)
    return dict(lines=x.round(5).tolist(),power=p.round(6).tolist(),t=t.tolist(),ratio=r[0].round(4).tolist())

PAGE="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard 11 · Private trial review</title>
<style>body{background:#f0f6f6;color:#14373b;font:16px/1.5 system-ui;max-width:1050px;margin:2em auto;padding:0 4%}
section{padding:1em;background:white;border-radius:12px;margin:1em 0}canvas{width:100%;display:block}b{color:#8a4213}
h1,h2{line-height:1.15}small{font-size:14px}select{padding:.5em}</style>
<b>PRIVATE RESEARCH · DO NOT DISTRIBUTE · NO CLINICAL INTERPRETATION</b><h1 id="headline"></h1>
<p id="summary"></p><section><h2>Right-cue probabilities</h2><p id="models"></p><p id="emg"></p></section>
<section><h2>Unfiltered EEG and forearm channels</h2><p>Seven seconds of source samples. Each line is centred and scaled by its own standard deviation. The vertical line marks cue onset and shading shows the two-second model input.</p>
<canvas width="1040" height="570" id="wave"></canvas><label>Relative spectrogram of <select id="lead"><option>C3</option><option>C4</option></select></label>
<canvas width="1040" height="270" id="spec"></canvas>
<small>Time from cue in seconds. Brighter colours show greater power as a fraction of the 1–40 Hz range in each half-second window. No voltage calibration or suppression measure. The original file groups trials by instruction. This is a single trial with no cross-trial time axis.</small></section>
<p>Low forearm activity does not prove immobility. The observed label is the displayed instruction. A predicted side is never evidence of awareness or its absence.</p>
<script>
const d=__EVIDENCE__, $=s=>document.getElementById(s), name=['Left','Right'],percent=x=>(x*100).toFixed(1)+'%'
$('headline').innerText=d.task+' · '+name[d.side]+' cue · '+name[+(d.refs[d.task]>=.5)]+' decision'
$('summary').innerText=d.kind+' '+d.ordinal+' of '+d.total+' at 0.50. '+(d.task==='overt'?'Directional forearm activity supported the instructed side.':'EMG met the low-ratio screen. Imagery performance is unknown.')
$('models').innerText=Object.entries(d.refs).map(([k,p])=>k+' '+percent(p)).join('  ·  ')
$('emg').innerText='Forearm task-to-fixation ratios in channel order  '+d.ratio.join('  /  ')
const x=t=>80+(t+1023/512)*134
function frame(c,h){
 c.fillStyle='#156f6320';c.fillRect(x(1),0,268,h-35)
 c.strokeStyle='#d78127';c.beginPath();c.moveTo(x(0),0);c.lineTo(x(0),h-35);c.stroke()
 c.fillStyle='#123b42';c.font='16px system-ui'
 for(let t=-2;t<=5;t++)c.fillText(t+'s',x(t)-12,h-10)
}
const c=$('wave').getContext('2d')
frame(c,570)
d.lines.forEach((r,j)=>{
 const y=42+j*89,m=Math.max(3,...r.map(Math.abs))
 c.fillText(['C3','C4','EMG 1','EMG 2','EMG 3','EMG 4'][j],2,y)
 c.beginPath();c.strokeStyle=j<2?'#006858':'#5e477b'
 r.forEach((v,i)=>c.lineTo(x((i-1023)/512),y-39*v/m));c.stroke()
})
function plot(){
 const q=$('spec').getContext('2d');q.clearRect(0,0,1040,270)
 d.power[$('lead').selectedIndex].forEach((r,j)=>r.forEach((v,i)=>{
  const a=Math.min(1,Math.log1p(200*v)/Math.log(101))
  q.fillStyle='hsl('+(228-181*a)+' 72% '+(10+70*a)+'%)'
  q.fillRect(x(d.t[i]-1023/512)-2,(39-j)*5.8,5,6)
 }))
 frame(q,270);q.fillText('40 Hz',4,18);q.fillText('1 Hz',4,228)
}
$('lead').onchange=plot;plot()
</script></html>"""

def run(root,task,error,ordinal):
    person,side,mode,offset,one,refs,n=select(root,task,error,ordinal)
    p=private(root/"private-review")
    require(not p.stat().st_mode&0o077 and p.parent==root,"unsafe output directory")
    out=p/f"{task}-{'error' if error else 'correct'}-{ordinal}.html"
    doc=signals(person,side,mode,offset,one)|dict(side=side,task=task,refs=refs,ordinal=ordinal,total=n,
        kind="Error" if error else "Correct call")
    with out.open("x") as f:
        f.write(PAGE.replace("__EVIDENCE__",json.dumps(doc,allow_nan=False,separators=(",",":"))))
    print("Private trial view created under private-review. Do not distribute.")

if __name__=="__main__":
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root")
    cli.add_argument("task",choices=TASKS)
    cli.add_argument("ordinal",type=int)
    cli.add_argument("--correct",action="store_true")
    args=cli.parse_args()
    run(private(args.root),args.task,not args.correct,args.ordinal)
