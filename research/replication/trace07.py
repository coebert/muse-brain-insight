"""Private, optional example viewer. This script's output never enters the release package."""
from pathlib import Path
import os
import sys
import json
import numpy as np
import torch
from read07 import get,assets,channel,header,psg06,fields_us,require,private,hashed
from fit07 import load,project,prob,binary,logits,frozen
from evaluate07 import masks


def pair(rows,m,net,cut):
    # Deterministic case search solely for error inspection. Not a performance sample.
    for r in rows:
        idx=masks(r,"W")
        if idx is None:
            continue
        low,_=idx
        x,z=project("causal",m,net,r)
        p=np.full(len(r["y"]),np.nan)
        p[r["ok"]]=prob(binary(z),m["calibration"])[:,1]
        missed=low[p[low]<=cut]
        found=low[p[low]>cut]
        if len(missed) and len(found):
            return r,x,p,[missed[0],found[0]]
    raise ValueError("no qualifying paired example")


def waveform(root,r):
    key=r["id"]
    job=next(x for x in json.loads((root/"allocation.json").read_text()) if x["id"]==key)
    files=assets(job)
    raw=get(r["site"],files[0],job["hashes"][0])
    if r["site"]=="nl":
        psg06.mask(raw,key)
        f,c,n,dt,h=header(raw)
        frame=np.frombuffer(raw,dtype="<i2",offset=h).reshape(n,int(c.sum()))
        return 256,[channel(f,c,frame,dt,name.upper(),256)[0] for name in psg06.CHANNELS[:2]]
    n,leads=fields_us(get("us",files[1],job["hashes"][1]),key)
    frame=np.frombuffer(raw,dtype="<i2",offset=24).reshape(n,13)
    return 200,[frame[:,k].astype(np.float32) for k,_,_ in leads[:2]]


def panel(v,fs,label):
    require(len(v)==fs*30 and np.isfinite(v).all() and v.std()>0,"trace eligibility")
    z=(v.astype(float)-v.mean())/v.std()
    points=" ".join(f"{60+900*j/(len(z)-1):.2f},{79-11*np.clip(q,-5,5):.2f}" for j,q in enumerate(z))
    windows=np.lib.stride_tricks.sliding_window_view(z,2*fs)[::fs//4]
    band=abs(np.fft.rfft((windows-windows.mean(1,keepdims=True))*np.hanning(2*fs),axis=1)[:,1:61])**2
    relative=band/np.maximum(band.sum(1,keepdims=True),1e-15)
    shade=np.clip((10*np.log10(np.maximum(relative,1e-7))+42)/40,0,1)
    palette=np.array([[9,30,52],[12,77,108],[16,148,139],[150,206,155],[250,215,110]])
    index=np.minimum(4,(shade*5).astype(int))
    # Render grouped horizontal spans at their true centre times.
    blocks=[]
    for j in range(index.shape[1]):
        i=0
        while i<len(index):
            end=i+1
            while end<len(index) and index[end,j]==index[i,j]:
                end+=1
            colour="#%02x%02x%02x"%tuple(palette[index[i,j]])
            blocks.append(f'<rect x="{86.25+7.5*i}" y="{153+2*(59-j)}" width="{7.5*(end-i)+.1}" height="2.1" fill="{colour}"/>')
            i=end
    ticks="".join(f'<text x="{60+t*30}" y="293" text-anchor="middle">{t}s</text>' for t in range(0,31,5))
    return f"""<h3>{label}</h3><svg viewBox="0 0 990 300" role="img" aria-label="{label} standardised trace and relative spectrum">
    <path d="M60 79H960 M60 46H960 M60 112H960" stroke="#dae2e6" fill="none"/>
    <text x="10" y="51">+3</text><text x="10" y="116">−3</text>
    <polyline stroke="#164b69" stroke-width=".85" points="{points}" fill="none"/>
    <text x="4" y="163">30 Hz</text><text x="6" y="219">15 Hz</text><text x="7" y="274">0.5</text>
    {''.join(blocks)}{ticks}</svg>"""


def influence(x,m,net):
    """Local feature replacement in standardised space, without changing the masks."""
    groups={"Delta":[0,5],"Theta":[1,6],"Alpha":[2,7],"Sigma":[3,8],"Beta":[4,9],
            "Entropy":[10],"Spectral edge":[11]}
    blocks=[x]
    for ii in groups.values():
        z=x.copy()
        z[:,ii+[v+12 for v in ii]]=0
        blocks.append(z)
    w=x.copy()
    w[:4]=0
    blocks.append(w)
    p=prob(binary(logits(net,np.stack(blocks))),m["calibration"])[:,1]
    return dict(zip([*groups,"Past EEG"],(p[0]-p[1:]).tolist(),strict=True))


def generate(root,stage):
    require(stage in ("internal","external"),"assessment only")
    doc,models,net=frozen(root)
    require(doc["chosen"]=="causal","different choice")
    m=models["causal"]
    cut=doc["cuts"]["causal"]
    r,x,p,indices=pair(load(root,stage),m,net,cut)
    fs,waves=waveform(root,r)
    cards=[]
    for i,label in zip(indices,("Missed W","Detected W"),strict=True):
        j=int(r["ok"][:i].sum())
        effects=influence(x[j],m,net)
        items="".join(f"<li>{name} &nbsp; {change:+.3f}</li>" for name,change in
                      sorted(effects.items(),key=lambda q:abs(q[1]),reverse=True))
        panels="".join(panel(v[fs*30*i:fs*30*(i+1)],fs,k) for v,k in zip(waves,("F4-M1","O2-M1"),strict=True))
        cards.append(f"""<section><h2>{label}</h2><p>Manual stage W · Low within-night chin activity · EEG score {p[i]:.3f} · Cut above {cut:.3f}.</p>
        {panels}<details><summary>Local model sensitivity</summary><p>Original W score minus score after replacing that family
        with its fitting centre across both leads. Past EEG removes four prior epochs. Values overlap and cannot be added or
        interpreted causally.</p><ul>{items}</ul></details></section>""")
    source="HMC · CC BY 4.0 · Alvarez-Estevez and Rijsman · 10.13026/t79q-fr32" if fs==256 else (
            "MGH · Ghassemi et al. · 10.22489/CinC.2018.049 · Contains information from the PhysioNet Computing in Cardiology Challenge 2018 database, made available under the Open Data Commons Attribution License.")
    html=f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'"><title>Private error review</title>
    <style>body{{font:16px/1.55 system-ui;color:#15374a;background:#eef4f5;margin:24px auto;max-width:1080px;padding:12px}}section{{background:white;border-radius:12px;margin:20px 0;padding:20px}}
    h2,h3{{margin:6px 0}} svg{{width:100%}}summary{{cursor:pointer;color:#067768}}li{{display:inline-block;margin:7px 15px}}</style>
    <main><strong>PRIVATE · STUDY 07 · CLINICAL OUTPUT WITHHELD</strong><h1>Reviewing two EEG intervals</h1>
    <p>{source}</p><p>First eligible pair within one recording, chosen for teaching. Each 30-second trace uses native {fs} Hz samples,
    centred and displayed in within-window standard deviations clipped at ±5. Absolute voltage unavailable. Two-second spectra use
    250 ms steps and five colour bands from dark blue to yellow between −42 and −2 dB relative to 0.5–30 Hz power.</p>
    <p>Scored wake cannot verify awareness or response to a command. No paralysis labels. Keep this local file private.</p>
    {''.join(cards)}</main></html>"""
    out=private(root/"private-review")/(stage+".html")
    out.write_text(html)
    print(stage,"paired examples",out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    torch.set_num_threads(2)
    generate(private(sys.argv[2]),sys.argv[1])
