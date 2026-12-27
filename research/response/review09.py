"""Static, aggregate-only study viewer. Never reads patient files."""
import os,sys,json
from read09 import private,hashed,require
from package07 import check

PAGE=r'''<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard · Behavioural responses | Study 09</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f5;color:#18323a;font:16px/1.55 system-ui,-apple-system,sans-serif;font-variant-numeric:tabular-nums}header{background:#10363b;color:#fff;padding:26px 0 38px}main,.wrap{width:min(1070px,92%);margin:auto}
.brand,nav,.controls,.spread{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.brand,.spread{justify-content:space-between}.brand{font-size:17px}.tag,small,label{font-size:12px;font-weight:700;letter-spacing:.07em;text-transform:uppercase}.tag{padding:5px 11px;color:#fff2d1;border:1px solid #e0b666;border-radius:30px}
h1,h2,h3,p{margin:0 0 .58em;line-height:1.3}h1{font-size:clamp(30px,4.2vw,52px);letter-spacing:-.04em;margin:32px 0 12px}p{max-width:82ch;line-height:1.56}header p{color:#d5ece7;font-size:17px}h2{font-size:clamp(23px,3vw,30px);letter-spacing:-.03em}h3{font-size:18px;margin:18px 0 8px}nav{margin-top:24px;gap:21px}a{color:#116961}header a{font-size:14px;color:#cdfff4;text-underline-offset:5px}
section{background:white;border:1px solid #d9e3e1;border-radius:17px;padding:clamp(16px,3vw,30px);margin:20px 0;scroll-margin-top:12px}small{display:block;color:#126d68;margin-bottom:7px}.warn{background:#fff1d7;border-left:4px solid #d68c2a;padding:14px 18px;margin:20px 0;color:#653f09;border-radius:4px;font-size:15px}.muted,details,footer{font-size:14px;color:#48626b}.controls{margin:20px 0;align-items:end}label{color:#45616a;flex:1;min-width:min(205px,100%)}select{display:block;margin-top:6px;width:100%;border-radius:7px;background:#f7fbfb;border:1px solid #adbfbe;min-height:43px;color:#17323a;padding:8px 5px;font:500 15px system-ui;text-transform:none;letter-spacing:0}select:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #db8822}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:17px 0}.card{background:#eef6f4;border-radius:11px;padding:17px;color:#234c50;font-size:14px}.card strong{display:block;line-height:1.15;font-weight:650;font-size:clamp(24px,3vw,32px);letter-spacing:-.03em;color:#075d58;margin:5px 0 8px}.card:first-child{background:#fbf1e3}.card:first-child strong{color:#874a10}
.scroll{overflow:auto;max-width:100%;margin:14px 0}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:right;padding:10px 8px;border-bottom:1px solid #e0e8e6;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{color:#46606a;background:#f3f7f6;font-size:13px}tr.em{background:#e4f3ef;font-weight:650}.labelbar{display:grid;grid-template-columns:minmax(75px,1fr) 4fr 70px;align-items:center;gap:10px;font-size:14px;margin:12px 0}.rail{background:#ecf1f0;height:14px;border-radius:3px;overflow:hidden}.rail i{display:block;height:100%;background:#208174}.labelbar b{text-align:right}.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}.stamp{font-weight:600;color:#8c480b}.meta{color:#526569;font-size:14px}details{padding:14px 0 0;border-top:1px solid #dce6e4;margin-top:18px}summary{cursor:pointer;font-weight:700;color:#125e59}details p{margin-top:12px}footer{padding:8px 0 30px}code{font-size:14px}
@media(max-width:690px){.grid,.two{grid-template-columns:1fr;gap:8px}.card{padding:13px}.card strong{margin:1px 0;font-size:26px}nav{gap:14px}h1{margin-top:20px}.brand{gap:10px}.controls{gap:9px}th,td{padding:8px}section{margin:14px 0}.tag{font-size:10px}}
@media print{body{background:white;font-size:10pt}nav{display:none}section{padding:12px}.scroll{overflow:visible}td,th{font-size:9pt;padding:4px}.card,table{break-inside:avoid}}

:root{--o:#a65119;--g:#086556;--p:#253f70}
.card{text-wrap:balance}.card b{font-variant-numeric:tabular-nums}
.chart{width:100%;height:auto;display:block;border:1px solid #dde8e3;border-radius:12px;background:#f9fbfa;margin:14px 0}
.legend{display:flex;gap:14px;flex-wrap:wrap;align-items:center;margin:12px 0;font-size:14px}
.legend b{color:var(--g)}.legend em{color:var(--o);font-style:normal;font-weight:600}
.chip{background:#edf5f4;color:#12423f;border:1px solid #d0e5df;padding:6px 11px;border-radius:7px;font-size:14px}
#settings .controls{margin-bottom:8px}.spot{padding:12px 16px;border-radius:8px;background:#edf5f4;font-size:15px}
.cardsm{display:grid;grid-template-columns:1fr 1fr;gap:3px;margin:8px 0}
.cardsm div{padding:10px;font-size:14px;border-radius:4px;background:#e6f4ee}
.cardsm strong{display:block;font-size:25px}.cardsm div.bad{background:#f9e9d9;color:#76350e}
.card strong{letter-spacing:-.035em}.grid .card:first-child{background:#edf1f9;color:#334666}.grid .card:first-child strong{color:var(--p)}
@media(max-width:560px){.labelbar{grid-template-columns:75px 3fr 59px}.wrap{width:90%}.card{font-size:14px}main{width:94%}nav{gap:10px;line-height:1.8}body{font-size:15px}footer{padding:0 10px 24px}summary{padding:6px 0}}
</style></head><body>
<header><div class="wrap"><div class="brand"><b>MindGuard &nbsp; / &nbsp; EEG research</b><span class="tag">Study 09 · Offline only</span></div>
<h1>Can EEG predict a button response?</h1>
<p>We compared models using two time windows on EEG recorded during a memory task. Neither reliably separated hits from missed targets in new participants. A second study of drowsiness showed why high sensitivity alone can mislead.</p>
<nav><a href="#settings">Target responses</a><a href="#signals">EEG patterns</a><a href="#transfer">Transfer</a><a href="#granada">Drowsiness</a><a href="#audit">Checks</a></nav></div></header>
<main>
<div class="warn"><b>Clinical output withheld.</b> A button press is evidence of a response at that moment. A missed press cannot establish loss of consciousness. No verified awake-paralysis cases were available for this study.</div>
<section id="settings"><small>01 &nbsp; / &nbsp; Toulouse &nbsp; · &nbsp; 5 held-out people &nbsp; · &nbsp; 20 recordings</small>
<h2>What happens when the threshold changes?</h2>
<p>Participants pressed a key when the letter on screen matched the one shown two or three places earlier. Only confirmed targets were eligible. Both visits stayed together for each person.</p>
<div class="controls">
<label>EEG interval<select id="timing"><option value="pre">Before target</option><option value="early">Through +250 ms</option></select></label>
<label>Decision rule<select id="cut"><option value="fixed">Default · 0.50</option><option value="lower">Calibration · fifth percentile</option></select></label>
</div><div id="outcome" aria-live="polite"></div>
<details><summary>Compare models, groups and calibration</summary><div id="extras"></div></details>
<details><summary>Who was excluded?</summary><p>Two pairs of study codes shared complete event tables, including one across calibration and assessment. One development pair had exactly the same EEG on all eight model leads. We excluded all four codes across visits before fitting. We also excluded an author-flagged conversion. The public codes cannot rule out other undisclosed overlap.</p><div id="support"></div></details></section>
<section id="signals"><small>02 &nbsp; / &nbsp; Signal inspection</small><h2>Do the two groups look different?</h2>
<p>These curves average filtered, scale-normalised EEG within each participant and then across participants. They hide individual variation. The model receives all eight leads.</p>
<div class="controls"><label>Lead<select id="lead"></select></label><label>Interval<select id="epoch"><option value="pre">Before target</option><option value="early">Through +250 ms</option></select></label></div>
<div id="curves"></div>
<details><summary>Feature sensitivity and high-frequency activity</summary><div id="explain"></div></details>
<details><summary>Exploratory extension to 500 ms</summary><div id="delayed"></div></details>
</section>
<section id="transfer"><small>03 &nbsp; / &nbsp; Coimbra &nbsp; · &nbsp; 75 people &nbsp; · &nbsp; Run 2</small>
<h2>Would it miss an actual response on a different task?</h2>
<p>In this auditory experiment every analysed target had a verified keypress. The pre-target CNN was frozen before this check. This group can reveal missed responses. Specificity and general accuracy are unavailable.</p><div id="cross"></div>
</section>
<section id="granada"><small>04 &nbsp; / &nbsp; Granada &nbsp; · &nbsp; Prior test group of 8 people</small>
<h2>What changes as people become drowsy?</h2>
<p>The participant pressed the left or right key to locate a sound. Either press counts. The data contain published theta and alpha powers from the task. We compared using the current trial alone with including the previous trial.</p><div id="drowsy"></div>
<div class="warn">The published features used information from the wider recording, including neighbouring trials. The same participants were assessed in study 02. This is a retrospective comparison with no real-time or independent validation claim.</div>
</section>
<section id="audit"><small>05 &nbsp; / &nbsp; Reproducibility</small><h2>Training and export checks</h2><p>Selection used separate participants. A model with comparable results within 0.01 AUROC was preferred in order of simplicity. Calibration used another group. No final assessment data were used for fitting.</p>
<div id="learn"></div><details><summary>Check numerical agreement</summary><div id="graphs"></div></details>
<details><summary>Sources, interpretation and governance</summary>
<p>Delorme and Brandmeyer, NEMAR on004350 v1.0.0, OpenNeuro ds004350 v2.0.0, CC0. The source provides continuous EEG with prior resampling and filtering. All model windows were cropped before our transforms. The extent of time smearing from earlier processing is uncertain.</p>
<p>Ribeiro and Castelo-Branco, NEMAR on003690 v1.0.0, OpenNeuro ds003690, CC0. Neurobiology of Aging 73, 177–189 (2019), DOI 10.1016/j.neurobiolaging.2018.09.028. These participants also took part in the earlier transfer analysis on a different run.</p>
<p>Alameda, Sanabria, Bekinschtein and Ciria. Granada EEG spatial localisation. DOI 10.5281/zenodo.21620509, CC BY 4.0. OSF 3kgjw, CC0. We matched events and derived consecutive pairs for a separate analysis. No endorsement is implied.</p>
<p>No on-screen probability certifies wakefulness, unresponsiveness or awareness. No recommendation for patient care. The model card details the sources, eligibility rules, amendments, limitations and bootstrap methods.</p>
</details></section>
<footer>MindGuard · 27 December 2026 · Aggregate study data · Offline · No uploads or patient input</footer></main>
<script>
const D=__STUDY__, $=s=>document.getElementById(s), n=x=>x.toLocaleString('en-GB'), pc=x=>x==null?'—':(100*x).toFixed(1)+'%', f=x=>x==null?'—':x.toFixed(3), pp=x=>(x>=0?'+':'')+(x*100).toFixed(1), ci=(v,fmt=f)=>v?v.map(fmt).join(' to '):'Unavailable'
const table=(head,rows)=>'<div class="scroll"><table><thead><tr>'+head.map(x=>'<th scope="col">'+x+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr'+(r[0]==='1D CNN'?' class="em"':'')+'>'+r.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const grid=vs=>'<div class="grid">'+vs.map(a=>'<div class="card">'+a[0]+'<strong>'+a[1]+'</strong>'+a[2]+'</div>').join('')+'</div>'
const bar=(g,v)=>'<div class="labelbar"><span>'+g+'</span><div class="rail"><i style="width:'+pc(v)+'"></i></div><b>'+pc(v)+'</b></div>'
const keys={constant:'Constant',load:'Task difficulty only',spectral:'Spectral regression',time:'Time course regression',wave:'1D CNN',tiles:'Spectrogram CNN',current:'Current trial',both:'Two trials',temporal:'Temporal CNN'}
const groups={'2':'Two-back','3':'Three-back',pre:'First visit',post:'Second visit'}
const tab=v=>table(['Candidate','Within person','Pooled AUROC','Avg. precision','Brier','Cal. error'],Object.entries(v).map(([k,p])=>[keys[k],f(p.within),f(p.auroc),f(p.ap),f(p.brier),f(p.ece)]))
const bins=v=>table(['Model score','Observations','Mean estimate','Response rate'],v.map(x=>[10*x.bin+'–'+(10*x.bin+10)+'%',n(x.n),pc(x.p),pc(x.rate)]))
const matrix=m=>'<div class="cardsm">'+[[m[1][1],'Responses detected'],[m[1][0],'Responses missed'],[m[0][0],'Omissions detected'],[m[0][1],'Omissions missed']].map(([x,l],i)=>'<div class="'+(i%2?'bad':'')+'"><strong>'+n(x)+'</strong>'+l+'</div>').join('')+'</div>'
function path(a,w,h,low,high){return a.map((x,i)=>(i?'L':'M')+(48+i*w/(a.length-1)).toFixed(1)+' '+(18+h*(high-x)/(high-low)).toFixed(1)).join(' ')}
function chart(a,b,from,to,marker,title){
 const lo=Math.min(...a,...b,0),hi=Math.max(...a,...b,.00001),w=642,h=150,x=48+w*(marker-from)/(to-from)
 const red='#a65119',green='#086556'
 return '<svg class="chart" role="img" aria-label="'+title+'" viewBox="0 0 712 207"><g fill="#42606b" font-size="15">'+[0,.5,1].map(j=>'<line x1="48" y1="'+(18+150*j)+'" x2="690" y2="'+(18+150*j)+'" stroke="#c4d8d5"/><text x="43" text-anchor="end" y="'+(23+150*j)+'">'+(hi-j*(hi-lo)).toFixed(2)+'</text>').join('')+
 (x>=48&&x<=690?'<line x1="'+x+'" y1="14" x2="'+x+'" y2="171" stroke="#10363b" stroke-dasharray="5 4"/>':'')+
 '<text x="48" y="192">'+from+'</text><text x="365" y="192" text-anchor="middle">'+title+'</text><text x="690" text-anchor="end" y="192">'+to+'</text></g><path fill="none" stroke="'+green+'" stroke-width="2.5" d="'+path(a,w,h,lo,hi)+'"/><path fill="none" stroke="'+red+'" stroke-width="2.5" d="'+path(b,w,h,lo,hi)+'"/></svg>'
}
const r=D.results,a=D.audit,g=D.granada,c=D.coimbra.models.wave,s=D['graphs/spec'],m=D['model/lock'].modes
function update(){
 const mode=$('timing').value, lower=$('cut').value==='lower', data=r.models[mode], t=data.models[data.chosen], stats=lower?t.at_cut:t, pre=lower?'lower_':''
 $('outcome').innerHTML=grid([['Within-person AUROC',f(t.within),'95% interval '+ci(t.within_summary.ci)],['Responses detected',pc(stats.sensitivity),ci(t.intervals[pre+'sensitivity'],pc)],['Omissions detected',pc(stats.specificity),ci(t.intervals[pre+'specificity'],pc)]])+
 '<div class="two"><div><h3>'+n(t.n)+' eligible targets · cut-off '+f(lower?t.cut:.5)+'</h3>'+matrix(stats.cm)+'</div><div><h3>How informative were the scores?</h3><p>'+n(data.weak)+' scores were within 0.05 of 0.50. Expected calibration error was '+pc(t.ece)+'.</p><p>The task difficulty alone had a pooled AUROC of '+f(data.models.load.auroc)+', compared with '+f(t.auroc)+' for the CNN. Pooling can exaggerate discrimination.</p></div></div>'+
 '<p class="spot">'+(lower?'The lower threshold catches more button presses by predicting a response on almost every trial.':'The model missed '+n(stats.cm[1][0])+' of '+n(t.hits)+' documented responses. Select the lower threshold to see the trade-off.')+' Neither model met all three criteria in the analysis plan.</p>'+
 '<p class="muted">AUROC measures ranking across thresholds. We compared hits and misses within each task and visit, then gave each participant equal weight. Intervals come from resampling five people and are fragile. The remaining rates count trials. A chance ranking has AUROC 0.50.</p>'+
 (mode==='early'?'<div class="warn">The early model excludes three additional rapid responses. This depends on future information. Compared with the same pre-target trials, AUROC changed by '+f(r.paired.change.mean)+' (95% interval '+ci(r.paired.change.ci)+').</div>':'')
 $('extras').innerHTML=tab(data.models)+'<p>The table shows calibrated scores. Some calibration fits became constant. Average precision summarises the precision–recall curve. Smaller Brier and calibration errors are better.</p>'+
 '<h3>Results by group at the fixed 0.50 threshold</h3>'+table(['Group','Targets','Recorded responses','Within person','Sensitivity','Specificity'],Object.entries(data.subgroups).map(([k,v])=>[groups[k],n(v.n),n(v.hits),f(v.within),pc(v.sensitivity),pc(v.specificity)]))+
 '<p>Shifting predictions by half a recording while keeping the same task and person gave a within-person AUROC of '+f(data.circular.within)+'. Correct alignment changed the result by '+data.shift_change.mean.toFixed(4)+' ('+ci(data.shift_change.ci)+').</p><h3>Calibration of the 1D CNN</h3>'+bins(data.calibration)
}
$('support').innerHTML=table(['Split','People','Runs','Targets','Confirmed','Before','Through +250 ms'],Object.entries({train:'Fit',choice:'Choose',cal:'Calibrate',test:'Assess'}).map(([k,v])=>{const x=r.counts[k];return [v,x.people,x.recordings,n(x.targets),n(x.confirmed),n(x.pre.usable),n(x.early.usable)]}))+
 '<p>The final group lost 258 targets with a previous press, 6 ambiguous or late responses, 7 irregular or truncated intervals and 8 timing mismatches. One further interval failed signal checks.</p>'
for(const id of ['timing','cut'])$(id).onchange=update
update()
const leads=s.leads
$('lead').innerHTML=leads.map(x=>'<option>'+x+'</option>').join('')
$('lead').value='Pz'
function trace(){
 const index=$('lead').selectedIndex, mode=$('epoch').value, b=a.models[mode], v=r.models[mode], left=mode==='pre'?-1062.5:-750
 $('curves').innerHTML='<div class="legend"><b>━ &nbsp; Recorded response</b><em>━ &nbsp; Target omission</em><span class="chip">'+leads[index]+' · standardised units</span></div>'+
 chart(b.curves['1'].mean[index],b.curves['0'].mean[index],left,+(left+127000/128).toFixed(1),0,'ms relative to target')+'<p class="muted">The dashed line marks the target when it falls inside the window. These traces cannot measure absolute voltage or indicate awareness.</p>'
 $('explain').innerHTML='<p>We repeated prediction after zeroing a single processed lead or removing one frequency band. Changes at 0.50 show sensitivity to the inputs. These interventions do not establish physiological causes or test a clinically usable missing-lead mode.</p>'+
 table(['Removed input','Mean absolute score change','Decisions changed','Within-person AUROC'],[...Object.entries(b.influence).map(([k,y])=>[k,f(y.mean_abs),y.switches,f(y.within)]),...Object.entries(v.ablation).map(([k,y])=>[k,f(y.mean_abs_change),y.flips,f(y.within)])])+
 '<p>C3 and C4 high-frequency power was excluded from the model. This proxy can contain muscle, brain activity or noise. It cannot confirm paralysis or the absence of muscle activity.</p>'+
 table(['Proxy quartile at 0.50','Targets','Sensitivity','Specificity','Within-person AUROC'],Object.entries(v.proxy).map(([k,y])=>[k,n(y.n),pc(y.sensitivity),pc(y.specificity),f(y.within)]))
}
for(const id of ['lead','epoch'])$(id).onchange=trace
trace()
const d=D.delay
$('delayed').innerHTML='<p>After the primary test we checked a linear model in three folds across 15 development participants. We kept '+n(d.hits)+' responses with at least 650 ms from target to press, and '+n(d.n-d.hits)+' omissions. This comparison uses future reaction time. It cannot be applied prospectively.</p>'+
 table(['Window end','Within-person AUROC','95% interval'],Object.entries({pre:'−62.5 ms',early:'+250 ms',late:'+500 ms',posterior:'+500 ms posterior only'}).map(([k,l])=>[l,f(d.scores[k].within.mean),ci(d.scores[k].within.ci)]))+
 '<p>Moving from +250 to +500 ms changed the estimate by '+f(d.late_minus_early.mean)+' ('+ci(d.late_minus_early.ci)+'). This interval includes no difference. The development folds share training data.</p>'
const diff=a.older_minus_younger
$('cross').innerHTML=grid([['Missed at 0.50',n(c.all.below)+' / '+n(c.all.n),c.all.affected+' of 75 people affected'],['Missed at lower cut-off',n(c.all.below_lower),c.all.affected_lower+' of 75 people affected'],['Miss rate gap at 0.50',pp(diff.mean[0])+' points','95% interval '+ci(diff.ci[0],pp)+' points']])+
 '<h3>Average percentage of presses missed per person</h3><div class="two">'+['standard','lower'].map((k,i)=>'<div><b>'+(i?'Lower threshold':'Threshold 0.50')+'</b>'+bar('Younger',c.Young[k].mean)+bar('Older',c.Older[k].mean)+'</div>').join('')+'</div>'+
 table(['Age group','People','Confirmed presses','Missed at 0.50','Missed at lower cut-off'],[['Young','19–30'],['Older','52–70']].map(([k,l])=>[l,c[k].people,n(c[k].n),n(c[k].below),n(c[k].below_lower)]))+
 '<p class="muted">Each person counts once in the age difference. It was explored after evaluation and does not identify an effect caused by age. All 75 people contributed to an earlier study. The EEG recording, task, montage and setting differ from Toulouse.</p>'
const h=g.models[g.chosen]
$('drowsy').innerHTML=grid([['Within-person AUROC',f(h.within),ci(h.within_summary.ci)],['Responses detected',pc(h.sensitivity),'At 0.50'],['Omissions detected',pc(h.specificity),'At 0.50']])+
 '<div class="two"><div>'+matrix(h.cm)+'</div><div><h3>Limited value from trial history</h3><p>We retained '+n(h.n)+' of '+n(g.eligible)+' eligible trials with a valid previous trial. The current-trial regression won selection and missed '+n(h.cm[0][1])+' of '+n(h.n-h.hits)+' omissions.</p></div></div>'+
 '<details><summary>Compare the three fitted models</summary>'+tab(g.models)+bins(g.calibration)+'</details>'
$('learn').innerHTML=['pre','early'].map(k=>{const z=m[k].specs;return '<details><summary>'+(k==='pre'?'Before target':'Through +250 ms')+' · training and model choice</summary>'+
 table(['Model','Selection AUROC','Calibration slope','Threshold','Flat map'],Object.entries(z).map(([n,x])=>[keys[n],f(x.selection),f(x.mapping[0]),f(x.cut),x.flat?'Yes':'No']))+
 '<div class="legend"><b>━ &nbsp; 1D CNN</b><em>━ &nbsp; Spectrogram CNN</em></div>'+chart(z.wave.training_loss,z.tiles.training_loss,1,z.wave.training_loss.length,-1,'Epoch · training loss')+'</details>'}).join('')
const graphs=Object.entries(s.graphs)
$('graphs').innerHTML='<p>'+graphs.length+' exports · '+n(graphs.reduce((p,[k,v])=>p+v.input_rows,0))+' model–input comparisons. The same trials are used for several models. Numerical agreement only checks implementation.</p>'+
 table(['ONNX graph','Rows','Max absolute difference','Decision differences'],graphs.map(([k,v])=>[v.file,n(v.input_rows),v.torch_onnx.toExponential(2),v.decision_differences]))
</script></body></html>'''


def run(root):
    names=('results','coimbra','audit','delay','granada','graphs/spec','model/lock')
    data={k:json.loads((root/(k+".json")).read_text()) for k in names}
    check(data)
    require(all(d["clinical_output"]=="abstain" and not d["clinical_use"] for d in data.values()),"unsafe scope")
    require(data['graphs/spec']['locks']['model']==hashed(root/'model/lock.json'),"model digest")
    for k,digest in data['graphs/spec']['sources'].items():
        require(hashed(root/(k+".json"))==digest,"aggregate digest")
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    out=root/'MindGuard-EEG-Review-09.html'
    out.write_text(PAGE.replace('__STUDY__',payload))
    print(out.stat().st_size,hashed(out))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
