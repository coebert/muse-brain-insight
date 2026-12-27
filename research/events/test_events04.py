"""Software checks only. No synthetic signal is counted as clinical evidence."""
import unittest
from types import SimpleNamespace
import numpy as np
import torch
from records04 import HERE
from sequence04 import before_and_now,design,boost_x,choose,Causal,qualify
from routine04 import clock,labels,ratios,assignments,Blocks
from nmt04 import conservative,bounds,comparable,validate,models
from diagnostics04 import miss_audit,TreeProjection
from scoring import events
from history_model import raw


def annotation(a="09:00:00:500",b="09:00:01:500",kind="spike and wave",start="09:00:00"):
    return {"Start time":a,"End time":b,"Comment":kind,"File Start":start}


class Sequences(unittest.TestCase):
    def setUp(self):
        self.x=np.random.default_rng(7).normal(size=(11,10,15)).astype("f")
        self.good=np.ones(11,bool)
    def test_no_future(self):
        v,i=before_and_now(self.x,self.good)
        self.x[6:]=500
        w,j=before_and_now(self.x,self.good)
        np.testing.assert_array_equal(v[:6],w[:6])
        np.testing.assert_array_equal(i,j)
    def test_gap(self):
        self.good[5]=False
        self.x[5]=np.nan
        v,i=before_and_now(self.x,self.good)
        u,j=before_and_now(self.x[6:],self.good[6:])
        np.testing.assert_array_equal(i[6],[0,0,0,0,7])
        np.testing.assert_allclose(v[6:],u)
    def test_omitted_window_still_part_of_history(self):
        selected=self.good.copy()
        selected[3]=False
        f=dict(X=self.x,selected=selected,clean=self.good)
        d=design(SimpleNamespace(files=[({},f),({},f)]),np.zeros((10,15),"f"),np.ones((10,15),"f"))
        self.assertEqual(d[1][3,-2],4)
        self.assertEqual(len(d[3]),22)
        np.testing.assert_array_equal(d[1][10],[0,0,0,0,12])
        self.assertEqual(boost_x(d).shape,(20,211))
    def test_missing_channel(self):
        with self.assertRaises(ValueError):
            before_and_now(self.x[:,:9],self.good)
    def test_selection_prefers_simple(self):
        self.assertEqual(choose(dict(boost=.243,temporal=.25,pretrained=.248,blend=.249)),"boost")
        self.assertEqual(choose(dict(boost=.2,temporal=.22,pretrained=.28,blend=.281)),"pretrained")
    def test_neural_temporal_input(self):
        m=Causal().eval()
        z=torch.randn((4,5,121))
        z[:,:3,-1]=0
        p=m(z)
        z[:,:3,:-1]=100
        torch.testing.assert_close(m(z),p)
    def test_no_cut(self):
        self.assertIsNone(qualify([(np.arange(0,24,4),np.zeros(6),[(5,15)])],.5))
    def test_miss_reasons(self):
        t=np.arange(0,24,4)
        spans=[(6,17)]
        for scores,key in [([0,1,1,0,0,0],"detected"),([0,1,0,0,0,0],"isolated"),
                           ([0,0,0,0,0,0],"never_above"),([np.nan]*6,"no_pair")]:
            self.assertEqual(miss_audit([(t,np.asarray(scores),spans)],.5),{key:1})
    def test_ongoing_not_hit(self):
        tr=[(np.arange(0,32,4),np.ones(8),[(11,25)])]
        self.assertEqual(miss_audit(tr,.5),{"ongoing_without_start":1})
        self.assertEqual(events(tr,.5)["hits"],0)
    def test_half_open_offset(self):
        self.assertEqual(events([(np.arange(0,24,4),np.ones(6),[(1,8)])],.5)["hits"],0)
    def test_tree_equality(self):
        t=dict(feature_idx=[0,0,0],num_threshold=[.5,0,0],left=[1,0,0],right=[2,0,0],
               value=[0.,-1.,1.],is_leaf=[0,1,1])
        h=dict(bias=[0.],estimators=[[t]])
        x=torch.tensor([[.5],[.51]])
        y=TreeProjection(h,[1.,0.])(x)
        np.testing.assert_allclose(y.numpy(),torch.tensor(raw(h,x.numpy())).softmax(1).numpy())


class Routine(unittest.TestCase):
    def test_clock(self):
        self.assertEqual(clock("01:00:01:090"),3601090)
        with self.assertRaises(ValueError):
            clock("01:00:01:90")
        with self.assertRaises(ValueError):
            clock("01:60:00")
    def test_short_time_bounds(self):
        self.assertEqual(bounds("00:00:01:5"),(1005,1500))
        self.assertEqual(bounds("00:00:01:15"),(1015,1150))
    def test_partial_does_not_become_negative(self):
        r=annotation("09:00:01:7","09:00:02:100")
        self.assertTrue((labels([r],3)[0]==-1).all())
        np.testing.assert_array_equal(conservative([r],3),[-1,-1,0])
    def test_enough_overlap_under_both_conventions(self):
        r=annotation("09:00:00:2","09:00:01:2")
        np.testing.assert_array_equal(conservative([r],3),[1,0,0])
    def test_conflicting_types(self):
        r=[annotation(),annotation(kind="delta waves",start="")]
        for y in (conservative(r,3),labels(r,3)[0]):
            np.testing.assert_array_equal(y,[-1,0,0])
    def test_no_duration_repair(self):
        self.assertTrue((conservative([annotation("10:00:01","10:00:03")],30)==-1).all())
    def test_compound_unclassified(self):
        self.assertEqual(conservative([annotation(kind="sharp and slow waves")],3)[0],-1)
    def test_dual_origin(self):
        self.assertTrue((conservative([annotation(),annotation()],3)==-1).all())
    def test_one_key_one_split(self):
        fs={k:SimpleNamespace(CRC=k,file_size=12,filename=("/Abnormal EDF Files/" if k<113 else "/Normal EDF Files/")) for k in range(1075)}
        q=assignments(fs,set(range(113)))
        self.assertEqual(len(q),226)
        self.assertTrue(all(q[k]["split"]=="fit" for k in range(4)))
        self.assertEqual(sum(v["split"]=="test" for v in q.values()),48)
    def test_duplicate_voltages(self):
        with self.assertRaises(ValueError):
            validate([dict(digest="a",signal="x"),dict(digest="b",signal="x")])
    def test_weak_support(self):
        self.assertFalse(comparable((None,np.array([1,1,0,0]),np.array([1,1,3,4]))))
    def test_missing_fetch(self):
        with self.assertRaises(ValueError):
            Blocks(b"end").read(12)
    def test_scale_invariance(self):
        w=np.random.default_rng(72).normal(size=(4,19,400))
        s=np.zeros(4,bool)
        f,q=ratios(w,s)
        h,r=ratios(w*np.arange(1,20)[None,:,None]+8,s)
        self.assertTrue(q.all() and r.all())
        np.testing.assert_allclose(f,h,atol=1e-6)
    def test_bad_inputs(self):
        w=np.random.default_rng(12).normal(size=(3,19,400))
        w[0,2]=0
        w[1,3]=w[1,6]
        f,q=ratios(w,np.array([False,False,True]))
        self.assertFalse(q.any())
        self.assertTrue(np.isnan(f).all())
    def test_fit_without_waveforms(self):
        rng=np.random.default_rng(55)
        d=(rng.normal(size=(85,4)),rng.integers(2,size=85),np.arange(85))
        w,s=models(d,d,d)
        self.assertIn(s["chosen"],w["weights"])


if __name__=="__main__":
    unittest.main()
