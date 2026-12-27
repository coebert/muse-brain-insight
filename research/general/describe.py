"""Local description of explicitly selected, continuous scalp EEG. No model lookup or treatment output."""
import argparse
import html
import os
from pathlib import Path
import numpy as np
from scipy.signal import welch
from cohorts import private
from extract import header, channel, metadata, BANDS, ledgers

PAGE="""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline';img-src data:">
<title>MindGuard · Research review</title><style>
*{box-sizing:border-box}body{font:16px/1.55 system-ui,sans-serif;color:#102e3d;background:#f2f7fa;margin:0}
main{margin:auto;max-width:1080px;padding:4vw 3vw}header{font-weight:700;letter-spacing:.13em;font-size:13px;color:#12685d}
h1{font-size:clamp(1.7em,4vw,2.6em);line-height:1.12;margin:.35em 0 .7em}h2{line-height:1.25}
section{margin:1.4em 0;padding:1.3em;background:white;border:1px solid #cedce4;border-radius:12px}
aside{padding:.9em 1.2em;background:#fff4d7;border-left:5px solid #c37b16}
.scroll{overflow:auto}table{width:100%;font-size:.94em;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{padding:.45em .6em;text-align:right;border-bottom:1px solid #d9e5eb;white-space:nowrap}
th:first-child,td:first-child{text-align:left}th{color:#265466}p,small{color:#365464}
small{display:block}svg{width:100%;height:auto}summary{cursor:pointer;font-weight:650;padding:.5em 0}
@media print{section{break-inside:avoid}main{max-width:none;padding:0}}
</style><main><header>MINDGUARD &nbsp; / &nbsp; OFFLINE EEG RESEARCH &nbsp; 03</header>"""


def analyse(x,names,hz,low,high,*,calibrated=False,units=None,reference=None,
            continuous=False,blockade="unknown",seconds=8):
    """Explicit sample and metadata contract. A result never contains a class or probability."""
    out=dict(status="abstain",consciousness_inference=None,clinical_use=False,observations=[],
             warning="No awareness or clinical state estimate. Blockade cannot be assessed from this signal.")
    if blockade!="documented-absent":
        out["context"]="Blockade unresolved or present"
    def stop(msg):
        return {**out,"reason":msg}
    if not (calibrated is True and units=="uV" and continuous is True and isinstance(reference,str)
            and reference.strip() and reference.lower().strip() not in ("unknown","n/a","ref")):
        return stop("Require calibrated microvolts, a known reference or derivation and verified continuity.")
    if not all(type(n) in (float,int) and np.isfinite(n) for n in (hz,low,high,seconds)):
        return stop("Missing rate or passband")
    if not (hz==int(hz) and 100<=hz<=4096 and 0<=low<=.5 and 30<=high and 4<=seconds<=60
            and seconds==int(seconds)):
        return stop("Unsupported rate, window or bandwidth")
    if (not isinstance(names,(tuple,list)) or not 1<=len(names)<=256 or
            not all(isinstance(n,str) and n.strip() and len(n)<=32 for n in names) or
            len(set(n.strip().upper() for n in names))!=len(names)):
        return stop("Missing, ambiguous or duplicate channels")
    try:
        x=np.asarray(x,dtype=float)
    except (TypeError,ValueError):
        return stop("Invalid raw samples")
    if x.shape!=(len(names),int(seconds*hz)):
        return stop("Require raw channel by time samples at the native rate")
    if not np.isfinite(x).all():
        return stop("Non-finite signal or gap")
    if len({row.tobytes() for row in x})<len(x):
        return stop("Duplicate channel signal")
    f,s=welch(x,fs=hz,nperseg=int(2*hz),detrend="constant")
    keep=(f>=.5)&(f<30)
    for n,v,spec in zip(names,x,s,strict=True):
        reason=None
        if np.ptp(v)<=1 or np.min(v.reshape(-1,int(hz)).std(1))<.1:
            reason="Flat or interrupted"
        elif np.ptp(v)>=1500 or (np.diff(v)==0).mean()>.35:
            reason="Excursion or sample holds"
        elif spec[(abs(f-50)<1)|(abs(f-60)<1)].sum()>.25*spec.sum():
            reason="Possible mains interference"
        if reason or spec[keep].sum()<=0:
            out["observations"].append(dict(channel=n,reason=reason or "No supported energy"))
            continue
        denom=spec[keep].sum()
        p=spec[keep]/denom
        bands=[float(spec[(f>=a)&(f<b)].sum()/denom) for a,b in BANDS]
        out["observations"].append(dict(channel=n,relative=bands,
            peak_hz=float(f[keep][p.argmax()]),edge95_hz=float(f[keep][np.argmax(p.cumsum()>=.95)]),
            rms_uv=float(np.std(v)),entropy=float(-(p*np.log(np.maximum(1e-12,p))).sum()/np.log(len(p)))))
    out["reason"]="Description only. No automatic clinical or research task assignment."
    return out


def table(head,rows):
    h="".join("<th>"+html.escape(str(x))+"</th>" for x in head)
    r="".join("<tr>"+"".join("<td>"+html.escape(str(x))+"</td>" for x in row)+"</tr>" for row in rows)
    return '<div class="scroll"><table><thead><tr>'+h+'</tr></thead><tbody>'+r+'</tbody></table></div>'


def render(result,x,hz):
    body=PAGE+"<h1>Scalp EEG excerpt</h1><aside>"+html.escape(result["warning"])+"</aside>"
    body+="<p>"+html.escape(result["reason"])+"</p>"
    rows=[]
    for item,trace in zip(result["observations"],x):
        if "reason" in item:
            rows.append([item["channel"],item["reason"]]+["—"]*8)
            continue
        rows.append([item["channel"]]+[f"{a:.1%}" for a in item["relative"]]+
                    [f"{item[key]:.2f}" for key in ("peak_hz","edge95_hz","entropy","rms_uv")])
    if rows:
        body+="<section><h2>Relative power and signal checks</h2>"+table(
            ["Lead","0.5–4","4–8","8–13","13–16","16–30 Hz","Peak Hz","SEF95 Hz","Entropy","RMS µV"],rows)
        body+="<p>Band fractions use total 0.5–30 Hz power. A missing result requires signal review.</p></section>"
    for item,trace in zip(result["observations"],x):
        if "reason" in item:
            continue
        # Preserve extrema within each display bin. Same physical time span, explicit per-lead scale.
        v=trace-np.mean(trace)
        amp=max(1,float(np.max(abs(v))))
        bins=np.array_split(v,min(920,len(v)))
        d="M0 74"+"".join(f'L{i} {74-69*b.min()/amp:.1f}V{74-69*b.max()/amp:.1f}' for i,b in enumerate(bins))
        body+=f'<section><h2>{html.escape(item["channel"])}</h2><small>{len(trace)/hz:g} s · native {hz} Hz · vertical range ±{amp:.1f} µV from the mean</small>'
        body+=f'<svg viewBox="0 0 {len(bins)} 148" role="img" aria-label="Waveform amplitude envelope"><path d="M0 74H{len(bins)}" stroke="#cbd9e2"/><path d="{d}" stroke="#075e60"/></svg></section>'
    return body+"</main></html>"


def from_edf(path,leads,start,low,high,reference):
    if not 1<=len(leads)<=32:
        raise ValueError("select 1–32 verified scalp EEG leads")
    raw=Path(path).read_bytes()
    f,count,n,d,h=header(raw)
    if raw[192:197].strip():
        raise ValueError("plain continuous EDF only for the local preview")
    frame=np.frombuffer(raw,offset=h,dtype="<i2").reshape(n,int(count.sum()))
    names=[s.upper().strip(".") for s in f[0]]
    rate=count[names.index(leads[0])]/d
    if rate!=int(rate) or start<0 or start+8>n*d:
        raise ValueError("invalid time or rate")
    hz=int(rate)
    traces=[]
    for lead in leads:
        if any(a in lead for a in ("ECG","RESP","EKG","EMG","EOG","MARKER","ANNOT")):
            raise ValueError("non-scalp channel")
        x,rail,fil=channel(f,count,frame,d,lead,hz)
        metadata(lead,hz,fil)
        selection=slice(hz*start,hz*(start+8))
        if rail[selection].any():
            raise ValueError("clipping in excerpt")
        traces.append(x[selection])
    result=analyse(traces,leads,hz,low,high,calibrated=True,units="uV",reference=reference,continuous=True)
    return render(result,traces,hz)


if __name__=="__main__":
    os.umask(0o077)
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("edf")
    a.add_argument("directory")
    a.add_argument("--channels",nargs="+",required=True,help="Explicit native scalp lead labels")
    a.add_argument("--reference",required=True,help="Verified acquisition reference or native bipolar montage")
    a.add_argument("--low",type=float,required=True)
    a.add_argument("--high",type=float,required=True)
    a.add_argument("--start",type=int,required=True,help="Seconds from verified continuous acquisition start")
    a.add_argument("--verified-continuous",required=True,action="store_true")
    arg=a.parse_args()
    folder=private(arg.directory)
    page=from_edf(arg.edf,[v.upper().strip(".") for v in arg.channels],arg.start,arg.low,arg.high,arg.reference)
    with (folder/"excerpt.html").open("x",encoding="utf-8") as stream:
        stream.write(page)
