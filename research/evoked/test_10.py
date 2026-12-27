"""Fixture tests only. No clinical accuracy or synthetic evidence."""
import unittest
from read10 import *
from fit10 import clinical,transform,design,Classifier,project,choose,within,operating
from context10 import context
from evaluate10 import rotate,grouping,paired
from match10 import match,concordance
from overlap10 import retain
from release10 import changed,OMIT
from audit10 import distance
from package07 import check


def event(u,kind,focus="auditory",cue=1):
    role="infrequent_stimulus" if kind in ACT else "frequent_stimulus"
    relevant=(kind in ("low_tone","high_tone"))==(focus=="auditory")
    return dict(onset=str(u/250),sample=str(u+1),event_type=kind,sub_block=str(cue),task_role=role,
          condition="shift_attention",attention_status="attended" if relevant else "unattended",
          focus_modality=focus,event_code="201" if kind=="button_press" else "_")


def auditory(rt=100,more=(),target="high_tone"):
    rows=[event(500,"hear_word"),event(750,"low_tone"),event(1000,target),
          event(1250,"low_tone"),event(1500,"low_tone")]
    if rt is not None:rows.append(event(1000+rt,"button_press"))
    return sorted(rows+list(more),key=lambda x:float(x["onset"]))


def trial(*a,**kw):
    return us_trials(auditory(*a,**kw),250,1700)[0]


def ex(u,k,v="n/a"):
    return dict(sample=u,onset=u/256,value=k,response_time=v)


class Protocol(unittest.TestCase):
    def test_scope(self):
        for k in ("absent","present","unknown","conflicting","stale",None):
            s=clinical(blockade=k)
            self.assertEqual(s["action"],"abstain")
            for v in ("score","depth","awareness","confidence"):self.assertIsNone(s[v])

    def test_groups(self):
        codes={"sub-%03d"%j:("younger" if j<=19 else "older") for j in range(1,50)}
        parts=split(codes)
        self.assertEqual(parts,split(dict(reversed(list(codes.items())))))
        self.assertEqual(Counter(parts.values()),dict(train=25,choice=6,cal=6,test=12))
        self.assertEqual(parts["sub-001"],"train")

    def test_repeated(self):
        r=dict(events="e",stream="s",digest="z",channels=["a"],windows=["b"],site="us",code="q",split="test")
        distinct([r])
        for k in ("channels","windows","stream","events"):
            s=r|dict(events="r",stream="t",digest="x",channels=["u"],windows=["m"])
            s[k]=r[k]
            with self.assertRaises(ValueError):distinct([r,s])

    def test_clock(self):
        self.assertEqual(clock([event(12,"low_tone")])[0],12)
        self.assertEqual(clock([ex(12,"response")],False,256)[0],12)
        with self.assertRaises(ValueError):clock([event(300000,"low_tone")],True,250.0293378)

    def test_rate(self):
        r=event(300000,"low_tone")
        r["onset"]=300000/250.0293378038558
        self.assertEqual(clock([r],True,250.0293378038558)[0],300000)

    def test_press(self):
        self.assertEqual([z[2] for z in trial() if z[1]=="press"],[1])
        self.assertEqual([z[2] for z in trial(None) if z[1]=="press"],[0])

    def test_ignored(self):
        self.assertFalse(any(r[1]=="press" for r in trial(target="light_bar")))
        self.assertFalse(any(r[1]=="press" for r in trial(target="low_tone")))

    def test_prior(self):
        self.assertFalse(trial(more=[event(805,"button_press")]))

    def test_competing(self):
        self.assertFalse(trial(more=[event(1150,"high_tone")]))

    def test_ambiguous(self):
        self.assertFalse(trial(more=[event(1150,"button_press")]))
        self.assertFalse(trial(64))
        self.assertTrue(trial(65))

    def test_gap(self):
        self.assertFalse(trial(more=[event(980,"pause_recording")]))

    def test_late(self):
        self.assertFalse(next(r for r in trial(99) if r[1]=="press")[-1])
        self.assertTrue(next(r for r in trial(100) if r[1]=="press")[-1])
        self.assertFalse(next(r for r in trial(108,more=[event(1060,"dark_bar")]) if r[1]=="press")[-1])

    def test_probe(self):
        self.assertTrue(any(r[1]=="focus" for r in trial()))
        self.assertFalse(any(r[1]=="focus" for r in trial(None)))
        self.assertFalse(any(r[0]==750 and r[1]=="focus" for r in trial(more=[event(620,"button_press")])))

    def test_mismatched(self):
        a=auditory()
        a[2]["attention_status"]="unattended"
        with self.assertRaises(ValueError):us_trials(a,250,1700)

    def test_external(self):
        for rt,m in ((391,1),(100,0)):
            e=[ex(600,"oddball_with_reponse",rt),ex(700,"response"),ex(850,"standard")]
            self.assertEqual(len(india_trials(e,1100)[0]),m)
        self.assertFalse(india_trials([ex(600,"oddball"),ex(700,"response"),ex(850,"standard")],1100)[0])

    def test_external_negative(self):
        self.assertFalse(india_trials([ex(600,"oddball")],1100)[0])
        self.assertFalse(india_trials([ex(600,"noise"),ex(850,"standard")],1100)[0])
        self.assertEqual(india_trials([ex(600,"oddball"),ex(850,"standard")],1100)[0][0][2],0)

    def test_release(self):
        d={f"sub-{j:03d}/eeg/sub-{j:03d}_task-P300_run-{r}_"+k:dict(size=1,checksum="a")
           for j in range(1,14) for r in (1,2,3) for k in ("events.tsv","channels.tsv","eeg.set","eeg.json")}
        fix=d|{OMIT+"eeg.set":dict(size=2,checksum="b")}
        self.assertEqual(changed(d,fix),1)
        fix[OMIT+"events.tsv"]=dict(size=2,checksum="c")
        with self.assertRaises(ValueError):changed(d,fix)

    def test_crop(self):
        x=np.random.default_rng(1).normal(size=(12,1600))
        v=trial()
        a=sample(x,v,"us")
        x[:,1040:]=1e8
        b=sample(x,v,"us")
        self.assertTrue(np.array_equal(a["base"][a["cue"]==1000],b["base"][b["cue"]==1000]))

    def test_prior_data(self):
        a=auditory(None)
        b=auditory(100)
        self.assertTrue(np.array_equal(context([1000],a,250),context([1000],b,250)))

    def test_qc(self):
        x=np.random.default_rng(4).normal(size=(4,8,200))
        x[0,1]=x[0,4]
        x[1,0]=0
        x[2,5,105]=np.nan
        a,ok=transform(x)
        self.assertEqual(ok.tolist(),[False,False,False,True])
        self.assertTrue(np.isfinite(a).all())

    def test_montage(self):
        with self.assertRaises(ValueError):transform(np.zeros((3,7,200)))
        self.assertEqual(len(compatibility("us")),8)
        self.assertEqual(len(compatibility("in")),8)

    def test_scale(self):
        x=np.random.default_rng(1).normal(size=(3,8,200))
        self.assertTrue(np.allclose(transform(x)[0],transform(10*x+32)[0]))

    def test_projections(self):
        for k in ("wave","history","prior","erp","spectrum","ocular"):
            x=np.ones((4,2 if k=="ocular" else 8,500 if k=="history" else 200),np.float32)
            z=project(Classifier(k),design(x,k))
            self.assertTrue(np.isfinite(z).all() and len(z)==4)

    def test_choice(self):
        self.assertEqual(choose(dict(erp=.6,wave=.605,history=.604,ocular=.99),"press"),"erp")

    def test_flat(self):
        self.assertEqual(operating(np.array([0,1]),np.array([.75,.75])),dict(fifth=.75,balanced=.75))

    def test_isolation(self):
        d=dict(y=np.array([0,1,0,1]),file=np.array([0,0,1,1]),person=np.array([0,0,1,1]))
        z=rotate(d,np.arange(4))
        self.assertEqual(list(z),[1,0,3,2])
        self.assertEqual(list(within(d,z).values()),[0.,0.])

    def test_cue_grouping(self):
        d=dict(y=np.tile([1,0],32),file=np.zeros(64),person=np.zeros(64),block=np.arange(64))
        self.assertEqual(grouping(d,d["y"])["16"]["groups"],4)

    def test_pair_no_reuse(self):
        d=dict(file=np.zeros(6),y=np.array([1,1,0,0,1,0]),block=np.array([1,1,2,3,4,4]))
        self.assertEqual(len(match(d,{1:[(j,np.array([.2,.3])) for j in range(4)]})),1)
        self.assertEqual(match(d,{1:[(4,np.array([.2,.3])),(5,np.array([.2,.3]))]}),[])

    def test_common_support(self):
        d=dict(person=np.array(["a","a"]))
        out=retain(d,[(0,1)],np.array([.4,.42]),np.array([.1,.2]))
        self.assertFalse(out["adequate"])
        self.assertIsNone(out["eeg"])

    def test_diag(self):
        with self.assertRaises(ValueError):distance(np.zeros((1,3)),np.zeros(3),np.array([1,1,0]))

    def test_privacy(self):
        for k in ("id","subject","signal","records","samples"):
            with self.assertRaises(ValueError):check({k:"x"})


if __name__=="__main__":
    unittest.main()
