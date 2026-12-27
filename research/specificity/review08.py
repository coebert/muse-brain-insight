"""Static, aggregate-only study viewer. Never reads patient files."""
import os,sys,json
from read08 import private,hashed,require
from package07 import check

PAGE=r'''<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>MindGuard · Wake detection | Study 08</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f3f6f5;color:#18323a;font:16px/1.55 system-ui,-apple-system,sans-serif;font-variant-numeric:tabular-nums}header{background:#10363b;color:#fff;padding:26px 0 38px}main,.wrap{width:min(1070px,92%);margin:auto}
.brand,nav,.controls,.spread{display:flex;align-items:center;gap:14px;flex-wrap:wrap}.brand,.spread{justify-content:space-between}.brand{font-size:17px}.tag,small,label{font-size:12px;font-weight:700;letter-spacing:.07em;text-transform:uppercase}.tag{padding:5px 11px;color:#fff2d1;border:1px solid #e0b666;border-radius:30px}
h1,h2,h3,p{margin:0 0 .58em;line-height:1.3}h1{font-size:clamp(30px,4.2vw,52px);letter-spacing:-.04em;margin:32px 0 12px}p{max-width:82ch;line-height:1.56}header p{color:#d5ece7;font-size:17px}h2{font-size:clamp(23px,3vw,30px);letter-spacing:-.03em}h3{font-size:18px;margin:18px 0 8px}nav{margin-top:24px;gap:21px}a{color:#116961}header a{font-size:14px;color:#cdfff4;text-underline-offset:5px}
section{background:white;border:1px solid #d9e3e1;border-radius:17px;padding:clamp(16px,3vw,30px);margin:20px 0;scroll-margin-top:12px}small{display:block;color:#126d68;margin-bottom:7px}.warn{background:#fff1d7;border-left:4px solid #d68c2a;padding:14px 18px;margin:20px 0;color:#653f09;border-radius:4px;font-size:15px}.muted,details,footer{font-size:14px;color:#48626b}.controls{margin:20px 0;align-items:end}label{color:#45616a;flex:1;min-width:min(205px,100%)}select{display:block;margin-top:6px;width:100%;border-radius:7px;background:#f7fbfb;border:1px solid #adbfbe;min-height:43px;color:#17323a;padding:8px 5px;font:500 15px system-ui;text-transform:none;letter-spacing:0}select:focus-visible,summary:focus-visible,a:focus-visible{outline:3px solid #db8822}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:17px 0}.card{background:#eef6f4;border-radius:11px;padding:17px;color:#234c50;font-size:14px}.card strong{display:block;line-height:1.15;font-weight:650;font-size:clamp(24px,3vw,32px);letter-spacing:-.03em;color:#075d58;margin:5px 0 8px}.card:first-child{background:#fbf1e3}.card:first-child strong{color:#874a10}
.scroll{overflow:auto;max-width:100%;margin:14px 0}table{border-collapse:collapse;width:100%;font-size:14px}th,td{text-align:right;padding:10px 8px;border-bottom:1px solid #e0e8e6;white-space:nowrap}td:first-child,th:first-child{text-align:left}th{color:#46606a;background:#f3f7f6;font-size:13px}tr.em{background:#e4f3ef;font-weight:650}.labelbar{display:grid;grid-template-columns:minmax(75px,1fr) 4fr 70px;align-items:center;gap:10px;font-size:14px;margin:12px 0}.rail{background:#ecf1f0;height:14px;border-radius:3px;overflow:hidden}.rail i{display:block;height:100%;background:#208174}.labelbar b{text-align:right}.two{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px}.stamp{font-weight:600;color:#8c480b}.meta{color:#526569;font-size:14px}details{padding:14px 0 0;border-top:1px solid #dce6e4;margin-top:18px}summary{cursor:pointer;font-weight:700;color:#125e59}details p{margin-top:12px}footer{padding:8px 0 30px}code{font-size:14px}
@media(max-width:690px){.grid,.two{grid-template-columns:1fr;gap:8px}.card{padding:13px}.card strong{margin:1px 0;font-size:26px}nav{gap:14px}h1{margin-top:20px}.brand{gap:10px}.controls{gap:9px}th,td{padding:8px}section{margin:14px 0}.tag{font-size:10px}}
@media print{body{background:white;font-size:10pt}nav{display:none}section{padding:12px}.scroll{overflow:visible}td,th{font-size:9pt;padding:4px}.card,table{break-inside:avoid}}
</style></head><body>
<header><div class="wrap"><div class="brand"><b>MindGuard &nbsp; / &nbsp; EEG research</b><span class="tag">Study 08 · Offline only</span></div>
<h1>When does the model miss wakefulness?</h1><p>Two tests ask different questions. In Coimbra, did the model call sleep when someone responded to a sound? In Boston, could it recognise scored wake when chin activity was low?</p>
<nav><a href="#response">Keypresses</a><a href="#match">Low chin activity</a><a href="#boston">Sleep scoring</a><a href="#audit">Reproducibility</a></nav></div></header>
<main>
<div class="warn"><b>Awake paralysis remains untested in this study.</b> No new verified blockade recordings. All clinical requests return abstention. These research scores cannot establish unconsciousness, exclude awareness or guide treatment.</div>
<section id="response"><small>01 &nbsp; / &nbsp; Coimbra · auditory task</small>
<h2>Sleep calls around documented responses</h2>
<p id="intro"></p>
<div class="controls"><label>Window<select id="window"><option value="during">Target and keypress</option><option value="multiple">At least two pairs</option><option value="before">Before the next target</option></select></label>
<label>Participants<select id="people"><option value="all">All participants</option><option>Young</option><option>Older</option></select></label>
<label>Calibration and cut<select id="setting"><option value="new">Boston</option><option value="prior">Dutch baseline</option></select></label></div>
<div id="behavior" aria-live="polite"></div>
<h3>Could signal warnings have caught these calls?</h3><p id="shift"></p><details><summary>Signal quality, padding correction and history</summary><div id="diagnostics"></div></details></section>
<section id="match"><small>02 &nbsp; / &nbsp; Boston · planned comparison</small>
<h2>Can the model detect quiet wake at similar specificity?</h2>
<p>The temporal CNN needed a gain in both ranking and low-chin wake sensitivity, with the lower confidence bound for the change in sleep specificity above −1 percentage point under both timing rules. It fell short. The combined model was a secondary comparison.</p>
<div id="paired"></div>
<p class="muted">Values are changes from logistic regression in percentage points. Intervals resample whole recordings within each age group. Ranking integrates sensitivity over a sleep false-positive rate of 0–10%. Neither chin activity nor a sleep stage documents paralysis.</p>
</section>
<section id="boston"><small>03 &nbsp; / &nbsp; Boston · 120 new nights at a previously studied hospital</small>
<h2>What changes with the decision threshold?</h2>
<p>The Dutch weights were held fixed. We fitted new calibration maps and thresholds using 60 separate Boston nights. Each threshold targeted a false wake rate of at most 5% during sleep in the calibration data.</p>
<div class="controls"><label>Stage boundaries<select id="edge"><option value="strict">All samples agree</option><option value="edge">Allow one edge sample</option></select></label>
<label>Research model<select id="model"><option value="causal">Temporal CNN</option><option value="reference">Logistic regression</option><option value="ordinary">Unweighted CNN</option><option value="blend">Combined model</option></select></label>
<label>Calibration and cut<select id="cut"><option value="new">Boston</option><option value="prior">Dutch baseline</option></select></label></div>
<div id="sleep" aria-live="polite"></div></section>
<section id="audit"><small>04 &nbsp; / &nbsp; Audit</small><h2>Numerical reproducibility</h2>
<p>Each ONNX projection was compared with the native and PyTorch calculations on the same quality-passing inputs. No recording, clinical checks or raw data loader is embedded in a graph.</p><div id="graphs"></div>
<details><summary>Data, sources and limits</summary>
<p>Boston uses the PhysioNet 2018 Challenge annotated partition from Massachusetts General Hospital, Ghassemi et al., under ODC Attribution 1.0. The 80 earlier assessment keys and the format example were excluded. The challenge test partition remained sealed. The previously fitted models used Haaglanden Medisch Centrum v1.1, Alvarez-Estevez and Rijsman, CC BY 4.0.</p>
<p>Coimbra uses NEMAR on003690 v1.0.0, a copy of OpenNeuro ds003690, CC0. Ribeiro MJ and Castelo-Branco M, Neurobiology of Aging 73, 177–189 (2019), DOI 10.1016/j.neurobiolaging.2018.09.028. Their age groups differ from the Boston bands. No independent medication or blockade labels were available.</p>
<p>Annotations reflect human scoring and may use muscle activity. Response-positive periods have no adjudicated sleep stages. No drug-response classifier, dosing model, diagnosis, awareness estimate or clinical comparison is supplied. See the accompanying model card and source register for the complete analysis.</p></details>
</section><footer>MindGuard · Research study 08 &nbsp; / &nbsp; 27 December 2026 &nbsp; / &nbsp; Aggregates only · No uploads or network access</footer></main>
<script>
const data=__STUDY__, $=id=>document.getElementById(id), n=v=>v.toLocaleString("en-GB"), f=v=>v==null?'—':v.toFixed(3), pc=v=>v==null?'—':(v*100).toFixed(1)+'%', diff=v=>(v>0?'+':'')+(v*100).toFixed(2), intr=v=>v?v.map(pc).join(' to '):'unavailable', pair=x=>x?diff(x.mean)+' ('+x.ci.map(diff).join(' to ')+')':'unavailable'
const table=(heads,rows)=>'<div class="scroll"><table><thead><tr>'+heads.map(h=>'<th scope="col">'+h+'</th>').join('')+'</tr></thead><tbody>'+rows.map(a=>'<tr'+(a[0]==='Temporal CNN'?' class="em"':'')+'>'+a.map(v=>'<td>'+v+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'
const grid=cards=>'<div class="grid">'+cards.map(([name,value,caption])=>'<div class="card">'+name+'<strong>'+value+'</strong>'+caption+'</div>').join('')+'</div>'
const labels={causal:'Temporal CNN',reference:'Logistic regression',ordinary:'Unweighted CNN',blend:'Combined model'}
const all=Object.keys(labels),bands=['18-39','40-64','65+'], task=data.task, sleep=data.sleep, probe=data.diagnostics.task, pad=probe.padding
const bar=(name,x)=>'<div class="labelbar"><span>'+name+'</span><div class="rail"><i style="width:'+pc(x)+'"></i></div><b>'+pc(x)+'</b></div>'
$('intro').textContent=n(task.paired)+' of '+n(task.targets)+' targets had a single qualifying keypress 150–1,500 ms later. This is a different device, task and population from the sleep data. The entire task is outside the model’s intended setting.'
function behavior(){
 const w=$('window').value,g=$('people').value,k=$('setting').value,chosen=task[w],d=chosen.causal[k][g]
 const notes={during:'Both the target and its keypress fall in the same complete 30 s interval.',multiple:'At least two qualifying target–keypress pairs fall in each interval.',before:'These non-overlapping intervals end 100 ms before a target followed by a keypress. They may contain earlier trials. History is reset. A later response cannot establish the state throughout the window.'}
 $('behavior').innerHTML='<p class="muted">'+notes[w]+'</p>'+grid([
 ['Temporal CNN · sleep calls',n(d.sleep)+' / '+n(d.usable),pc(d.sleep/d.usable)+' of usable intervals'],
 ['People with ≥1 sleep call',d.any_sleep+' / '+d.assessable,pc(d.person_any.mean)+' of assessable people'],
 ['Mean participant rate',pc(d.person_rate.mean),'95% interval '+intr(d.person_rate.ci)]])+
 table(['Model','Sleep calls','People affected','Mean rate','95% interval'],all.filter(i=>chosen[i][k]).map(i=>{let x=chosen[i][k][g];return [labels[i],x.sleep+' / '+x.usable,x.any_sleep+' / '+x.assessable,pc(x.person_rate.mean),intr(x.person_rate.ci)]}))+
 '<p class="muted">EEG passed in '+n(d.usable)+' of '+n(d.intervals)+' selected intervals. '+d.warnings+' had extreme feature values. The combined model has only a Boston setting. Age ranges were '+task.ages.Young.join('–')+' and '+task.ages.Older.join('–')+' years.</p>'+
 '<p class="warn">A sleep call here is a mismatch with behavioural evidence. No chin EMG, sleep adjudication or verified paralysis is available. Unanswered targets supply no negative labels.</p>'
}
const sh=data.shift
$('shift').textContent='Across all response-positive blocks, the existing feature rule flagged none of the '+sh.missed+' mismatches at the Boston CNN setting. An exploratory check using the combined feature distribution flagged '+sh.missed_warn+' of them, alongside '+sh.positive_hits_warn+' blocks called wake. It left '+sh.low_unflagged+' strong sleep calls unflagged (W score ≤ 0.10). Neither check establishes that a recording is suitable.'
$('diagnostics').innerHTML='<p>Across all participants, the first run passed only '+pad.original_positive+' response-positive block. An offset discontinuity at the window edges triggered the rejection rule. Removing the within-block mean before resampling and using reflected edges restored '+pad.reflect_positive+' eligible blocks. A linear extension changed '+pad.switched+' of '+pad.paired+' paired decisions. The corrected analysis is exploratory.</p><p>For the temporal CNN at the Boston setting, '+probe.unflagged.count+' sleep calls passed without an extreme-feature warning. '+probe.low.count+' blocks in '+probe.low.people+' people had sleep calls with W scores at or below 0.10. The longest consecutive sequence of discordant blocks was '+probe.longest_blocks+'. Removing history changed the mean rate by '+pair(probe.masked_minus_normal_sleep)+' percentage points. This changes the input distribution.</p>'
const comparisons=[]
for(const key of ['strict','edge']) for(const i of ['causal','ordinary','blend']){
 const c=sleep[key].results[i].change
 comparisons.push([labels[i],key==='strict'?'Strict':'Edge',c.n,pair(c.partial),pair(c.low),pair(c.sleep)])
}
$('paired').innerHTML=table(['Model','Rule','Nights','Ranking Δ (95% CI)','Low-chin Δ (95% CI)','Specificity Δ (95% CI)'],comparisons)
function score(){
 const model=$('model').value,rule=$('edge').value,study=sleep[rule],c=study.counts,m=study.results[model]
 $('cut').options[1].disabled=!m.prior
 if(!m.prior)$('cut').value='new'
 const x=m[$('cut').value],e=x.equal_night,z=x.discrimination,t=x.timing,h=x.contrasts.W,cm=x.cm
 const times=t.episodes?('Of '+n(t.episodes)+' eligible runs, '+n(t.by_30s)+' were detected by 30 s, '+n(t.by_60s)+' by 60 s and '+n(t.missed)+' were missed. Median delay in detected runs was '+t.detected_median_seconds+' s.'):'No adjacent scored sleep-to-wake transition met the strict definition. Latency is unavailable.'
 $('sleep').innerHTML='<p class="muted">'+labels[model]+' · W requires a score strictly above '+x.cut.toFixed(5)+' · '+n(c.usable)+' labelled, clean blocks · '+c.usable_hours.toFixed(1)+' h</p>'+
 grid([['Wake sensitivity',pc(x.sensitivity),'95% interval '+intr(x.ci.sensitivity)],['Sleep specificity',pc(x.specificity),'95% interval '+intr(x.ci.specificity)],['Wake precision',pc(x.precision),'95% interval '+intr(x.ci.precision)]])+
 '<div class="two"><div><h3>Reference vs model</h3>'+table(['Reference','Called sleep','Called W'],[['Sleep',n(cm[0][0]),n(cm[0][1])],['Wake',n(cm[1][0]),n(cm[1][1])]])+
 '<p class="muted">Including withheld W blocks as misses gives '+pc(x.unconditional_W_recall)+' wake sensitivity.</p></div><div><h3>Mean wake sensitivity by chin activity</h3>'+bar('Low',h.low_recall.mean)+bar('High',h.high_recall.mean)+'<p class="muted">'+h.n+' nights. Within each night, compare the lowest and highest quartiles of chin activity during W.</p></div></div>'+
 '<h3>Wake sensitivity by age</h3>'+bands.map(g=>bar(g.replace('-','–'),e.wake[g].mean)).join('')+
 '<p class="muted">Mean across nights with at least 20 eligible wake epochs. Oldest minus youngest, '+pair(e.wake.older_minus_younger)+' percentage points. Differences are observational.</p>'+
 '<details><summary>Age comparisons and quality</summary>'+table(['Age band','W nights','Wake','Sustained W','Low chin','High chin','QC loss'],bands.map(g=>[g,e.wake[g].n,...['wake','sustained','low','high','qc_loss'].map(k=>pc(e[k][g].mean))]))+
 '<p>Among '+n(c.epochs)+' blocks, '+n(c.unknown)+' had an uncertain reference, '+n(c.failed_all)+' failed EEG checks, including '+n(c.failed_with_label)+' with a reference, and '+n(c.extreme)+' passed quality with a feature warning. These groups can overlap.</p></details>'+
 '<h3>Wake transitions</h3><p>'+times+' Runs require at least two W blocks immediately after scored sleep. Times are measured to the end of the first detected epoch.</p>'+
 '<h3>Discrimination and calibration</h3>'+table(['AUROC','Average precision','Brier score','Calibration error','W prevalence'],[[f(z.auroc),f(z.ap),f(z.brier),f(z.ece),pc(z.positive_fraction)]])+
 '<details><summary>Calibration by predicted W score</summary>'+table(['Score bin','Blocks','Mean score','W observed'],x.calibration.map(v=>[(v.bin*10)+'–'+(v.bin*10+10)+'%',n(v.n),pc(v.mean),pc(v.W)]))+'</details>'
}
$('graphs').innerHTML=table(['Projection','Inputs','Max absolute error','Threshold differences'],all.map(k=>{const m=data.graphs[k];return [labels[k],n(m.input_rows),Math.max(m.torch_onnx,m.torch_native,m.onnx_native).toExponential(2),m.decision_differences]}))
for(const id of ['people','window','setting']) $(id).addEventListener('change',behavior)
for(const id of ['model','edge','cut']) $(id).addEventListener('change',score)
behavior();score()
</script></body></html>'''


def run(root):
    def read(k):
        return json.loads((root/(k+".json")).read_text())
    d,r,g,s=read("results"),read("reliability"),read("graphs/spec"),read("shift")
    require(all(a["lock"]==hashed(root/"model/lock.json") and a["inputs"]==d["inputs"]
            and not a["clinical_use"] and a["clinical_output"]=="abstain" for a in (d,r,g,s)),"incompatible results")
    require(not d["sleep"]["criteria_met"] and all("partial" in d["sleep"][t]["results"][k]["change"]
        for t in ("strict","edge") for k in ("causal","ordinary","blend")),"different outcome, review wording")
    data=dict(shift=s["task"],sleep=d["sleep"],task=d["task"],diagnostics=r,graphs=g["graphs"])
    check(data)
    payload=json.dumps(data,ensure_ascii=True,allow_nan=False,separators=(",",":")).replace("<",r"\u003c")
    (root/"MindGuard-EEG-Review-08.html").write_text(PAGE.replace("__STUDY__",payload))


if __name__=="__main__":
    os.umask(0o077)
    run(private(sys.argv[1]))
