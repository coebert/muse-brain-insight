"""Software tests only. None of these generated inputs provide clinical evidence."""
import unittest
import numpy as np
from acquire05 import check_unique,conservative,LEADS
from features05 import build,mask,spatial,pooled,NAMES,LABELS
from external05 import block,motor_starts
from transfer05 import gain
from fit05 import balanced,scaled,usable,quantile,marked
from stress05 import matched,frontal,ci
from results05 import within
from cases05 import clinical,explanation
from export05 import Project
import torch


def row(start,end,tag,comment="sharp wave",first=False):
    return {"File Start":"00:00:00" if first else "","Start time":"00:00:"+start,"End time":"00:00:"+end,
            "Comment":comment,"Channel names":tag}


def sample():
    return np.random.default_rng(5027).normal(size=(32,19,400)).astype("float32")


class Sources(unittest.TestCase):
    def test_duplicate_id(self):
        with self.assertRaises(ValueError):
            check_unique([dict(row=dict(id=i)) for i in [1,2,1]])

    def test_duplicate_signal(self):
        with self.assertRaises(ValueError):
            check_unique([dict(row=dict(id=i),signal="repeated") for i in [1,2]])

    def test_movement(self):
        plan=[("experiment_start",1),("task_start",61)]+[("task_performing_beep",i) for i in range(64,124,3)]
        plan+=[("task_end",124),("experiment_end",184)]
        ev=[dict(trial_type=k,onset=i,sample=i*256) for k,i in plan]
        self.assertEqual(motor_starts(ev,256,184)[19:21],[58,64])
        ev[8]["sample"]+=1
        with self.assertRaises(ValueError):
            motor_starts(ev,256,184)

    def test_eye_clock(self):
        for rate in (1000,2500):
            events=[dict(sample=2*i*rate,onset=2*i,trial_type="Stimulus/S210") for i in range(26)]
            self.assertEqual(block(events,"210",rate),8*rate)
            events[8]["onset"]+=.25
            with self.assertRaises(ValueError):
                block(events,"210",rate)

    def test_block_switch(self):
        events=[dict(sample=i*2000,onset=i*2,trial_type="Stimulus/S210") for i in range(28)]
        events[15]["trial_type"]="Stimulus/S200"
        with self.assertRaises(ValueError):
            block(events,"210",1000)

    def test_never_guess_gain(self):
        headers={f"Ch{i+1}":f"{name},,0.1,µV" for i,name in enumerate(["O1","O2","P3","P4"]+["other"]*58)}
        self.assertEqual(len(gain(headers,["O1","O2","P3","P4"])),4)
        headers["Ch1"]="O1,,0.1,"
        with self.assertRaises(ValueError):
            gain(headers,["O1","O2","P3","P4"])

    def test_matching(self):
        ok=np.ones(60,bool)
        ok[47]=False
        self.assertEqual(np.flatnonzero(~matched(ok)).tolist(),[7,27,47])
        with self.assertRaises(ValueError):
            matched(ok[:-1])


class Markings(unittest.TestCase):
    def test_masks(self):
        self.assertEqual(mask("Fp1 C4"),1+(1<<5))
        self.assertEqual(mask(" ".join(LEADS)),2**19-1)
        for tag in ["","FP1 FP1","Fp1-A1","Add_lead1","Bad"]:
            self.assertEqual(mask(tag),0)
        self.assertEqual(marked(np.array([mask("FP1 FP2")])).sum(),2)

    def test_overlap(self):
        rows=[row("00:250","00:750","FP1",first=True),row("02:200","02:699","C3")]
        y=conservative(rows,3)
        self.assertEqual(y.tolist(),[1,-1,0])
        self.assertEqual(spatial(rows,y)[0].tolist(),[1,0,0])

    def test_conflict(self):
        rows=[row("00","01","FP1",first=True),row("01","01:010","FP2")]
        y=conservative(rows,2)
        self.assertEqual(y[0],1)
        self.assertEqual(spatial(rows,y)[0][0],0)

    def test_mixed(self):
        rows=[row("00","01","FP1",first=True),row("01","02","C4","delta waves")]
        self.assertEqual(conservative(rows,2).tolist(),[-1,0])

    def test_ambiguous_fraction(self):
        rows=[row("00:9","01:000","FP1",first=True)]
        self.assertEqual(conservative(rows,2).tolist(),[-1,0])

    def test_unknown_never_negative(self):
        r=dict(y=np.array([-1,0,1,2]),clean=np.array([True,True,True,False]))
        keep,y=usable(r,"sharp")
        self.assertEqual(keep.tolist(),[False,True,True,False])
        self.assertEqual(y[keep].tolist(),[0,1])
        self.assertFalse((conservative([],10)==0).any())


class Signal(unittest.TestCase):
    def test_scale_invariant(self):
        x=sample().astype(float)
        rail=np.zeros((32,19),bool)
        a=build(x,rail)
        b=build(x*np.arange(1,20)[None,:,None]+10,rail)
        np.testing.assert_allclose(a["X"],b["X"],atol=1e-4)
        self.assertEqual(a["X"].shape,(32,len(LABELS)))

    def test_fail_closed(self):
        for x in [sample()[:,:18],sample()[:,:,:399],sample()[:29]]:
            with self.assertRaises(ValueError):
                build(x,np.zeros(x.shape[:2],bool))

    def test_duplicate_channel(self):
        x=sample()
        x[:,0]=x[:,1]
        with self.assertRaises(ValueError):
            build(x,np.zeros((32,19),bool))

    def test_clipping_and_missing(self):
        x=sample()
        x[1,1]=0
        mask=np.zeros((32,19),bool)
        mask[0,8]=True
        self.assertEqual(build(x,mask)["clean"].sum(),30)
        x[0,3,7]=np.nan
        with self.assertRaises(ValueError):
            build(x,mask)

    def test_movement_not_montage(self):
        with self.assertRaises(ValueError):
            frontal(sample(),np.zeros((32,19),bool))

    def test_weighting(self):
        g=np.array([1,1,1,2,2])
        w=balanced(np.array([0,0,1,0,1]),g)
        self.assertAlmostEqual(w[:3].sum(),w[3:].sum())
        self.assertEqual(w[2],2*w[1])
        self.assertEqual(quantile(np.r_[np.zeros(99),1.],np.r_[np.ones(99),2]),1.)

    def test_scores(self):
        y=np.array([0,1,0,0,1])
        a=within(y,np.array([0.,1.,1.,0.,.6]),np.array([1,1,2,2,3]))
        self.assertEqual(a.shape,(1,5))
        self.assertEqual(a[0,0],1)
        self.assertIsNone(ci([1.])["ci"])
        with self.assertRaises(ValueError):
            scaled(np.array([[np.nan]]),dict(centre=[1.],scale=[1.]))

    def test_projection_and_explanation(self):
        d=len(LABELS)
        m=dict(weights=dict(coef=[1.]+[0.]*(d-1),bias=0.),scale=dict(centre=[0.]*d,scale=[1.]*d),calibration=[1.,0.])
        x=np.ones((2,d))
        self.assertTrue(explanation(m,x)[0][0].startswith("delta +"))
        p=Project(m)(torch.from_numpy(x)).numpy()
        np.testing.assert_allclose(p[:,1],1/(1+np.exp(-1)))

    def test_research_only(self):
        for flag in (None,"present","unknown","conflicting","stale","absent"):
            r=clinical(prediction=.999,blockade=flag)
            self.assertEqual(r["action"],"abstain")
            self.assertTrue(all(r[k] is None for k in ("state","confidence","depth","awareness","amplitude")))


if __name__=="__main__":
    unittest.main()
