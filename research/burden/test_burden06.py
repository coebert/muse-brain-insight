"""Regression fixtures only. None of these inputs are performance evidence."""
import unittest
from types import SimpleNamespace
import numpy as np
import torch
from ingest06 import assign,check_unique
from fit06 import (choose,rank_cut,review,clinical,summary,METHODS,BASE)
from evaluate06 import ratio,exact,workload,targets,mark_capture
from psg06 import consensus,bands,mask
from sleep06 import contrast
from dependence06 import quartiles,estimate
from movement06 import weights
from context06 import D,Context,windows,valid,loss_weights


class Separation(unittest.TestCase):
    def test_inherited_split_and_reserve(self):
        old={i:dict(id=i,abnormal=int(i<113),split="fit" if i<65 else "selection" if i<77 else "calibration" if i<89 else "test") for i in range(274)}
        fs={i:SimpleNamespace(filename="/Normal EDF Files/a",CRC=i,file_size=i*10) for i in range(1075)}
        plan=assign(old,fs)
        self.assertEqual(plan,assign(old,dict(reversed(list(fs.items())))))
        self.assertEqual(sum(x["split"]=="sealed" for x in plan),531)
        self.assertEqual(sum(x["split"]=="test" and not x["abnormal"] for x in plan),100)
        self.assertFalse(set(x["id"] for x in plan).intersection(range(113,274)))

    def test_missing_candidate(self):
        with self.assertRaises(ValueError):
            assign({},{})

    def test_repeated_waveform(self):
        with self.assertRaises(ValueError):
            check_unique([dict(row=dict(id=i),signal="duplicate") for i in [1,2]])

    def test_metadata_guard(self):
        key="SN1_SleepStages"
        mask(b" "*8+(key+" X X X").encode().ljust(80),key)
        with self.assertRaises(ValueError):
            mask(b" "*8+b"unrecognised",key)

    def test_research_boundary(self):
        for state in [None,"stale","conflicting","unknown","present","absent"]:
            r=clinical(blockade=state,score=1)
            self.assertEqual(r["action"],"abstain")
            self.assertTrue(all(r[k] is None for k in ["awareness","depth","confidence"]))


class Record(unittest.TestCase):
    def test_finite_order_statistic(self):
        self.assertEqual(rank_cut(np.arange(55)),50)
        self.assertEqual(rank_cut(np.arange(60)),54)
        self.assertEqual(rank_cut(np.ones(50)),1)

    def test_threshold_rejected(self):
        for x in (np.array([1]),[np.nan]*60,np.ones((60,1))):
            with self.assertRaises(ValueError):
                rank_cut(x)

    def test_separate_comparisons(self):
        a=np.array([.2,.4,.8])
        self.assertFalse(review(.1,.1,a,.4).any())
        self.assertEqual(review(.2,.1,a,.4).tolist(),[False,True,True])

    def test_missing(self):
        for a in [np.array([np.nan]),np.array([2.])]:
            with self.assertRaises(ValueError):
                review(.5,.4,a,.4)

    def test_selector(self):
        self.assertEqual(choose(dict(zip(METHODS,[.81,.1,.811,.818]))),"tail")
        self.assertEqual(choose(dict(zip(METHODS,[.2,.1,.7,.74]))),"boost")
        with self.assertRaises(ValueError):
            choose(dict(tail=.7))

    def test_summary(self):
        x=np.arange(31*BASE*2).reshape(31,-1).astype(float)
        self.assertEqual(summary(x).shape,(4*BASE,))
        np.testing.assert_array_equal(summary(x),summary(x[::-1]))
        with self.assertRaises(ValueError):
            summary(x[:29])

    def test_paired_people(self):
        v=ratio([3,0,0],[10,1,0])
        self.assertAlmostEqual(v["rate"],3/11)
        self.assertIsNone(ratio([0,0],[0,0])["ci"])
        with self.assertRaises(ValueError):
            ratio([1,2],[2,1])

    def test_exact(self):
        self.assertGreater(exact(0,5)["ci"][1],.2)
        self.assertIsNone(exact(0,0)["rate"])

    def test_bad_gap_breaks_review(self):
        rows=[dict(abnormal=int(i),clean=np.array([1,0,1],bool)) for i in range(2)]
        counts=workload(rows,[np.ones(2,bool)]*2)
        self.assertEqual(counts["normal_burden"]["sequences"],2)

    def test_eligible_and_planned(self):
        r=dict(abnormal=1,y=np.array([1,1,2,0,-1]),clean=np.array([1,0,1,1,1],bool),hits=[[1,[0]],[2,[2]]])
        a=np.array([1,0,0,0],bool)
        q=mark_capture([r],[a],[a],0)
        self.assertEqual(q["pre_quality_capture"]["n"],3)
        self.assertEqual(q["clean_capture"]["n"],2)
        self.assertEqual(q["record_capture"]["count"],1)
        self.assertEqual(q["unmarked_flags"]["n"],1)
        self.assertEqual(q["retained_people"]["n"],1)

    def test_thresholds_need_recall(self):
        r=dict(files=dict(normal=exact(0,100),abnormal=exact(1,24)),
            time=dict(any=dict(retained=dict(rate=.35),retained_people=dict(rate=.8))))
        self.assertFalse(all(targets(r,55).values()))


class Physiology(unittest.TestCase):
    def test_no_replicated_votes(self):
        v=np.array([[0,1,3],[0,1,4]])
        with self.assertRaises(ValueError):
            consensus(v,False)
        with self.assertRaises(ValueError):
            consensus(v,True)

    def test_exact_stage_agreement(self):
        a=np.zeros((12,2),int)
        a[:3,0]=3
        a[:4,1]=1
        self.assertEqual(consensus(a,True).tolist(),[0,-1])

    def test_adequate_emg(self):
        self.assertIsNone(contrast(np.ones(16),np.arange(16)))
        self.assertIsNone(quartiles(np.ones(40)))
        self.assertEqual(contrast(np.linspace(0,1,20),np.arange(20))["high_W"],5)

    def test_band_invariance(self):
        x=np.random.default_rng(2).normal(size=(7,15,512))
        for high in [16,30]:
            np.testing.assert_allclose(bands(x,high),bands(x*73,high),atol=1e-7)

    def test_penalty(self):
        x=np.arange(-10,10)[:,None].astype(float)
        y=(x[:,0]>=0).astype(int)
        def slope(c):
            return estimate(x,y,np.ones(len(y)),np.array([[1.]]),c)["coef"][0]
        self.assertLess(slope(1.),slope(0.))

    def test_device_mass(self):
        w=weights(np.array([0,0,1,1,1]),np.repeat(1,5),np.array([1,2,1,1,2]))
        self.assertAlmostEqual(w[2]+w[3],w[4])
        self.assertAlmostEqual(w[0]+w[1],sum(w[2:]))


class Temporal(unittest.TestCase):
    def test_padding(self):
        z=np.ones((5,D))
        x=windows(z,np.array([1,1,0,1,1],bool))
        self.assertEqual(x.shape,(4,5,D+1))
        self.assertEqual(x[1,:,-1].tolist(),[0,1,1,0,0])
        self.assertEqual(x[2,:,-1].tolist(),[0,0,1,1,0])
        self.assertEqual(Context()(torch.from_numpy(x)).shape,(4,3))

    def test_unknown_not_negative(self):
        y=np.array([-1,0,1,2])
        self.assertEqual(valid(y,1).tolist(),[False,True,True,False])
        w=loss_weights(y,np.ones(4)).numpy()
        self.assertFalse(w[0].any())
        self.assertEqual(w[2,2],0)

    def test_invalid_signal(self):
        with self.assertRaises(ValueError):
            windows(np.full((5,D),np.nan),np.ones(5,bool))


if __name__=="__main__":
    unittest.main()
