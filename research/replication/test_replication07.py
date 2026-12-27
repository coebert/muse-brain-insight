"""Small deterministic regression tests. Fixtures are never validation data."""
import unittest
import tempfile
from pathlib import Path
import numpy as np
import torch
from read07 import (divide,features,fields_us,epoch_labels,psg06,descriptors,private,predecessor)
from collect07 import distinct
from fit07 import clinical,history,weights,quartiles,low_wake,sleep_cut,choose,Causal,project
from evaluate07 import estimate,masks,contrast,runs,timing,action,rates,pooled_intervals,per_group,comparisons
from sparse07 import prioritise
from boundary07 import edges,partial,tradeoff
from trace07 import influence,panel

SCALE=dict(centre=[0.]*24,scale=[1.]*24)


def fake(n=40):
    return dict(wide=np.ones((n,24)),ok=np.ones(n,bool),chin=np.arange(n,dtype=float),
                y=np.zeros(n,int),age=None)


class Acquisition(unittest.TestCase):
    def setUp(self):
        self.nl=[f"SN{i:03}" for i in range(1,155) if i not in (14,64,135)]
        self.us=[f"tr03-{i:04}" for i in range(994)]

    def test_allocation(self):
        a=divide(self.nl,self.us)
        self.assertEqual(a,divide(self.nl[::-1],self.us[::-1]))
        self.assertEqual([sum(r["split"]==k for r in a) for k in
            ["fit","selection","calibration","internal","external"]],[70,20,20,41,80])
        self.assertEqual(len({r["id"] for r in a}),231)
        self.assertNotIn("tr03-0005",{r["id"] for r in a})

    def test_no_withdrawn(self):
        with self.assertRaises(ValueError):
            divide(self.nl[:-1]+["SN014"],self.us)

    def test_no_repeated_key(self):
        with self.assertRaises(ValueError):
            distinct([dict(row=dict(id=1)),dict(row=dict(id=1))])

    def test_no_duplicate_eeg(self):
        with self.assertRaises(ValueError):
            distinct([dict(row=dict(id=i),lead_hashes=["same",i]) for i in (1,2)])

    def test_previous_must_be_exact(self):
        with tempfile.TemporaryDirectory() as t:
            (Path(t)/"study06.zip").write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                predecessor(Path(t))

    def test_annotations(self):
        a=np.zeros((6,6000*6+12),np.uint8)
        for i in range(6):
            a[i,i*6000:(i+1)*6000]=1
        a[0,8000]=1
        a[2,17999]=0
        self.assertEqual(epoch_labels(a).tolist(),[0,-1,-1,3,4,-1])

    def test_no_rounding(self):
        a=np.zeros((6,12000),np.uint8)
        a[0,:5999]=1
        a[1,5999:]=1
        self.assertEqual(epoch_labels(a).tolist(),[-1,1])

    def test_unknown_mask(self):
        with self.assertRaises(ValueError):
            epoch_labels(np.full((6,6000),2))

    def test_bad_header(self):
        with self.assertRaises(ValueError):
            fields_us(b"tr03-0000 13 128 2000000","tr03-0000")

    def test_extra_identifiers(self):
        with self.assertRaises(ValueError):
            psg06.mask(b" "*8+b"unexpected metadata".ljust(80),"SN001")

    def test_native_band_alignment(self):
        x=[]
        for fs in (200,256):
            t=np.arange(fs*2)/fs
            v=np.tile(np.sin(2*np.pi*9*t)+.3*np.sin(2*np.pi*22*t),(3,15,1))
            x.append(features(v,fs,30))
            self.assertEqual(features(v,fs,16).shape,(3,10))
        np.testing.assert_allclose(x[0],x[1],atol=.001)
        self.assertTrue(np.all(x[0][:,2]>.90))

    def test_muscle_signal_independent(self):
        rng=np.random.default_rng(7)
        parts=[(rng.normal(size=6000),np.zeros(6000,bool),"") for _ in range(3)]
        a,_=descriptors(iter(parts),200,np.array([0]))
        b,_=descriptors(iter(parts[:2]+[(np.zeros(6000),parts[-1][1],"")]),200,np.array([0]))
        np.testing.assert_array_equal(a["wide"],b["wide"])
        self.assertTrue(b["ok"][0] and np.isnan(b["chin"][0]))
        c,_=descriptors(iter([parts[0],parts[0],parts[2]]),200,np.array([0]))
        self.assertFalse(c["ok"][0])


class Learning(unittest.TestCase):
    def test_no_clinical_output(self):
        for n in ("recent","stale",None,"contradictory","block","unknown","no_block"):
            r=clinical(blockade=n,confidence=1)
            self.assertEqual(r["action"],"abstain")
            self.assertIsNone(r["depth"])
            self.assertIsNone(r["awareness"])
            self.assertIsNone(r["confidence"])

    def test_no_future_or_bridging(self):
        r=fake(9)
        r["ok"][3]=False
        h=history(r["wide"],r["ok"],SCALE)
        self.assertEqual(h[4,:,24].tolist(),[0,0,0,0,1])
        self.assertEqual(h[5,:,24].tolist(),[0,0,0,1,1])
        self.assertFalse(h[3].any())
        r["wide"][7:]*=4
        np.testing.assert_array_equal(h[:7],history(r["wide"],r["ok"],SCALE)[:7])

    def test_no_reference_or_emg_inference(self):
        net=Causal().eval()
        r=fake()
        _,a=project("causal",dict(scale=SCALE),net,r)
        r["y"][:]=-1
        r["chin"][:]=np.nan
        _,b=project("causal",dict(scale=SCALE),net,r)
        np.testing.assert_array_equal(a,b)

    def test_bad_signal(self):
        with self.assertRaises(ValueError):
            history(np.full((3,24),np.nan),np.ones(3,bool),SCALE)

    def test_training_weights(self):
        y=np.array([0,1,1,0,0,1])
        w=weights(y,np.array([0,0,0,1,1,1]),np.arange(6)==1)
        self.assertAlmostEqual(w[1],3*w[2])
        self.assertAlmostEqual(w[:3].sum(),w[3:].sum())
        self.assertAlmostEqual(w[0],w[1]+w[2])

    def test_constant_chin(self):
        self.assertIsNone(quartiles(np.ones(45)))
        self.assertFalse(low_wake(fake(19)).any())

    def test_calibration_ties(self):
        self.assertEqual(sleep_cut(np.r_[np.ones(10)*.2,.9],np.r_[np.zeros(10),1]),.2)

    def test_selection(self):
        self.assertEqual(choose({"weighted":{"low_recall":.79},"causal":{"low_recall":.80}}),"weighted")
        self.assertEqual(choose({"weighted":{"low_recall":.78},"causal":{"low_recall":.80}}),"causal")


class Evaluation(unittest.TestCase):
    def test_cluster_equal_weight(self):
        a,b=fake(20),fake(200)
        p=[np.r_[np.zeros(5),np.ones(15)],np.ones(200)]
        z,low=contrast([a,b],p,[x>.5 for x in p],"W")
        self.assertAlmostEqual(z["miss_difference"]["mean"],.5)
        self.assertAlmostEqual(z["low_miss_rate"],5/55)
        self.assertEqual(low.tolist(),[0,1])

    def test_gaps(self):
        r=fake(50)
        r["y"][20]=2
        a,b=masks(r,"stable")
        self.assertTrue(min(a)>=2 and max(b)<48)
        self.assertTrue(set(range(18,23)).isdisjoint(np.r_[a,b]))

    def test_missing_data(self):
        self.assertEqual(estimate([])["n"],0)
        self.assertIsNone(estimate([1])["ci"])
        self.assertIsNone(rates(np.array([0]),np.array([False]))["sensitivity"])

    def test_timing(self):
        r=fake(9)
        r["y"][:]=[1,0,0,3,0,0,-1,0,0]
        r["ok"][1]=False
        d=np.array([0,1,1,0,0,0,0,1,1],bool)
        s=timing([r],[d])
        self.assertEqual((s["episodes"],s["missed"],s["by_30s"],s["detected_median_seconds"]),(2,1,0,60))

    def test_strict_and_unconditional(self):
        r=fake()
        r["ok"][1]=False
        p=np.full(40,.5)
        p[1]=np.nan
        self.assertEqual(action([r],[p],.5,True)[0]["sensitivity"],0)
        self.assertEqual(action([r],[p],.5,False)[0]["unconditional_W_recall"],39/40)

    def test_age_small_group(self):
        r=fake()
        r["age"]=65
        self.assertFalse(per_group([r],[r["ok"]]))

    def test_intervals(self):
        y=np.array([0,1]*10)
        self.assertEqual(pooled_intervals(y,y.astype(bool),np.arange(20)//2)["specificity"],[1,1])

    def test_insufficient_replication(self):
        m=dict(sensitivity=.9,specificity=.8)
        z={k:dict(matched=m,fixed=dict(contrasts=dict(W=dict(n=0)))) for k in ("old_wide","reference","causal","weighted")}
        result=comparisons(z,{k:np.ones(10) for k in z},"weighted")
        self.assertFalse(result["replication_criterion"] or result["candidate_criterion"])

    def test_review_budget(self):
        values=np.arange(300).reshape(100,3)
        for method in ("any","combined","spaced"):
            selected=prioritise(values,np.arange(100),method,5)
            self.assertEqual(selected.sum(),5)
            if method=="spaced":
                self.assertGreaterEqual(np.diff(np.where(selected)[0]).min(),3)

    def test_review_rejects_malformed(self):
        with self.assertRaises(ValueError):
            prioritise(np.ones((3,3)),np.array([0,1,1]),"any",5)


class Audit(unittest.TestCase):
    def test_edge_versus_interior(self):
        a=np.zeros((6,18000),np.uint8)
        a[0,:]=1
        for i in (0,7000,17999):
            a[0,i]=0
            a[1,i]=1
        before,after=edges(a)
        self.assertEqual(before.tolist(),[-1,-1,-1])
        self.assertEqual(after.tolist(),[0,-1,0])

    def test_no_conflicting_channel(self):
        a=np.zeros((6,6000),np.uint8)
        a[2,:]=1
        a[1,0]=1
        self.assertEqual(edges(a)[1].tolist(),[-1])

    def test_no_undefined_rescue(self):
        a=np.zeros((6,6000),np.uint8)
        a[5,:]=1
        self.assertEqual(edges(a)[1].tolist(),[-1])

    def test_normalised_area(self):
        y=np.array([1,0,1,0])
        self.assertAlmostEqual(partial(y,y),1.)
        self.assertAlmostEqual(partial(y,1-y),0.)
        self.assertAlmostEqual(partial(y,np.ones(4)),.05)

    def test_zero_tradeoff(self):
        r=fake(100)
        r["y"][50:]=3
        p=np.linspace(.8,.1,100)
        v=tradeoff([r,r],[p,p],[p,p],{"causal":.5,"reference":.5})
        self.assertEqual(v["counts"]["lost_W"],0)
        self.assertEqual(v["W_change_ci"],[0,0])

    def test_invalid_display(self):
        with self.assertRaises(ValueError):
            panel(np.zeros(6000),200,"EEG")

    def test_interpretation_finite(self):
        a=np.ones((5,25),dtype="float32")
        v=influence(a,{"calibration":[1.,0.]},Causal().eval())
        self.assertEqual(len(v),8)
        self.assertTrue(np.isfinite(list(v.values())).all())
        self.assertTrue(np.all(a==1))


if __name__=="__main__":
    unittest.main()
