"""Software controls. No fixture is used as evidence of performance."""
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from collections import Counter
import numpy as np
import torch
from sklearn.ensemble import HistGradientBoostingClassifier
from scipy.special import softmax
from cohorts import allocate,private,seizure_times,LEADS
from extract import header,channel,stages,ictal_labels,descriptors,metadata,ledgers,FEATURES
from scoring import metrics,interval,events,threshold
from learn import Network,Predict,disjoint,load,hashed,calibrate
from history_model import contextual,trees,raw
from transfer_check import align
from describe import analyse,render
from report import Projection


def hypno(entries):
    markers=b"+0\x14\x14\0"+b"".join(f"+{a}\x15{d}\x14Sleep stage {s}\x14\0".encode() for a,d,s in entries)
    if len(markers)%2:
        markers+=b"\0"
    def fixed(value,width):
        return str(value).ljust(width).encode()
    return (fixed(0,8)+b" "*160+b"01.01.8510.00.00"+fixed(512,8)+fixed("EDF+C",44)
            +fixed(1,8)+fixed(0,8)+fixed(1,4)+fixed("EDF Annotations",16)+b" "*80
            +b" "*8+fixed(0,8)+fixed(1,8)+fixed(-32768,8)+fixed(32767,8)+b" "*80
            +fixed(len(markers)//2,8)+b" "*32+markers)


class Provenance(unittest.TestCase):
    def test_partition(self):
        a=allocate(range(1,110),(65,12,12,20),"eyes")
        self.assertEqual(a,allocate(range(109,0,-1),(65,12,12,20),"eyes"))
        self.assertEqual(Counter(a.values()),dict(fit=65,selection=12,calibration=12,test=20))
        self.assertRaises(ValueError,allocate,[1,1],(2,0,0,0),"eyes")

    def test_duplicate_and_person(self):
        a=dict(row=dict(digest="A",person="x",split="fit"),signal="s")
        b=dict(row=dict(digest="B",person="x",split="test"),signal="r")
        self.assertRaises(ValueError,disjoint,[a,b])
        b["row"]["person"]="y"
        disjoint([a,b])
        self.assertRaises(ValueError,disjoint,[a,{**b,"signal":"s"}])
        self.assertRaises(ValueError,disjoint,[a,a])

    def test_no_cache_in_project(self):
        self.assertRaises(ValueError,private,Path(__file__).parent/"cache")

    def test_gate(self):
        a=metadata("F3-C3",256,"")
        self.assertIsNone(a["highHz"])
        self.assertEqual(a["reference"],"unknown")
        self.assertRaises(ValueError,metadata,"F3-C3",256,"HP:1Hz LP:16Hz")
        self.assertTrue(ledgers([{"sources":{"a":a}}])["a"]["totalGainDb"]==0)

    def test_matching_seizure_channels(self):
        start=b'\x00X\x17\xfc## time resolution: 256\x00\x00\xec\xff\xff\xff\xff\x01\x00'
        b=start+b'\x00\xec\x00\x00\x00\x0a\x00\x80\x00\xec\x00\x00\x00\x14\x00\x84\x00\x00'
        summary="File Name: x.edf\nSeizure Start Time: 10 seconds\nSeizure End Time: 30 seconds"
        self.assertEqual(seizure_times(b,summary,"x.edf"),[(10,30)])
        self.assertRaises(ValueError,seizure_times,b,summary.replace("30","33"),"x.edf")
        self.assertRaises(ValueError,seizure_times,b[:-1],summary,"x.edf")

    def test_boundaries(self):
        y,m=ictal_labels(4,[(2,9)])
        np.testing.assert_array_equal(y,[1,1,0,0])
        np.testing.assert_array_equal(m,[True,False,True,False])
        self.assertRaises(ValueError,ictal_labels,4,[(1,10),(8,12)])

    def test_hypnogram(self):
        a=hypno([(0,30,"W"),(30,30,"4"),(60,30,"R"),(90,30,"?")])
        clock=a[168:184]
        np.testing.assert_array_equal(stages(a,clock,4),[0,3,4,-1])
        self.assertRaises(ValueError,stages,a,b"other",4)
        self.assertRaises(ValueError,header,a[:-1],True)
        self.assertRaises(ValueError,stages,hypno([(0,60,"1"),(30,30,"2")]),clock,2)
        self.assertRaises(ValueError,stages,hypno([(0,30,"A")]),clock,1)

    def test_telemetry_gaps(self):
        a=hypno([(30,30,"1"),(90,30,"3")])
        np.testing.assert_array_equal(align(a,a[168:184],180),[-1,1,-1,3,-1,-1])
        self.assertRaises(ValueError,stages,a,a[168:184],6)
        self.assertRaises(ValueError,align,hypno([(1,30,"1")]),a[168:184],90)


class Safety(unittest.TestCase):
    def setUp(self):
        t=np.arange(800)/100
        self.x=np.array([10*np.sin(2*np.pi*f*t) for f in (10,3)])
        self.opts=dict(units="uV",reference="native bipolar",continuous=True,calibrated=True)

    def check(self,**change):
        out=analyse(self.x,["F7-T7","F8-T8"],100,.5,30,**{**self.opts,**change})
        self.assertIsNone(out["consciousness_inference"])
        self.assertEqual(out["status"],"abstain")
        self.assertFalse({"score","dose","probability","diagnosis"}&out.keys())
        return out

    def test_blockade_always_abstain(self):
        for label in ("confirmed","unknown","stale","conflicting","documented-absent",None):
            out=self.check(blockade=label)
            self.assertEqual(out["observations"][0]["peak_hz"],10.)
            self.assertEqual(out["observations"][1]["peak_hz"],3.)

    def test_invalid(self):
        for v in [dict(units="mV"),dict(reference="unknown"),dict(continuous=False),dict(calibrated=False)]:
            self.assertFalse(self.check(**v)["observations"])
        for x in (self.x[:1],self.x[:,:-1],self.x*np.nan,np.tile(self.x[0],(2,1))):
            self.assertFalse(analyse(x,["A","B"],100,.5,30,**self.opts)["observations"])

    def test_interference(self):
        self.x[0]=0
        out=self.check()
        self.assertNotIn("rms_uv",out["observations"][0])
        self.assertIn("reason",out["observations"][0])

    def test_html(self):
        result=self.check()
        result["observations"][0]["channel"]="<script>alert(1)</script>"
        markup=render(result,self.x,100)
        self.assertNotIn("<script",markup)
        self.assertIn("default-src 'none'",markup)

    def test_rails(self):
        x=np.stack([self.x,self.x,self.x])
        x[2,0]=x[2,1]
        f,ok=descriptors(x,100,np.array([False,True,False]))
        np.testing.assert_array_equal(ok,[True,False,False])
        self.assertTrue(np.isnan(f[1:]).all())
        self.assertGreater(f[0,0,2],.9)
        self.assertAlmostEqual(float(f[0,0,:5].sum()),1,places=5)


class Temporal(unittest.TestCase):
    def test_past_only(self):
        x=np.arange(120,dtype=np.float32).reshape(4,2,15)
        for t in ("sleep","ictal"):
            ok=np.array([True,True,False,True])
            a=contextual(x,ok,t)
            np.testing.assert_array_equal(a[-1],contextual(x[3:],ok[3:],t)[0])
            np.testing.assert_array_equal(a[:2],contextual(x[:2],ok[:2],t))

    def test_events(self):
        t=np.arange(7)*4
        r=events([(t,np.array([.8,.9,np.nan,.8,.9,.1,.1]),[(8,18)])],.5)
        self.assertEqual((r["hits"],r["false_starts"],r["median_delay_detected_s"]),(1,1,0))
        self.assertEqual(events([(t,np.full(7,.9),[(12,20)])],.5)["hits"],0)
        self.assertEqual(events([(t,np.array([.8,.8,0,0,0,0,0]),[(0,8)])],.5)["hits"],0)
        self.assertRaises(ValueError,events,[(np.array([0,8]),[1,1],[])],.5)
        self.assertIsNone(threshold([(t,np.zeros(len(t)),[(4,24)])]))

    def test_event_resets(self):
        x=np.arange(3)*4
        self.assertEqual(events([(x,np.array([0,0,.9]),[]),(x,np.array([.9,0,0]),[])],.5)["false_starts"],0)

    def test_tree_roundtrip(self):
        x=np.random.default_rng(23).normal(size=(150,4))
        m=HistGradientBoostingClassifier(max_iter=3).fit(x,(x[:,2]>0).astype(int))
        np.testing.assert_allclose(m.predict_proba(x),softmax(raw(trees(m),x),axis=1))

    def test_group_interval(self):
        y=np.tile([0,1],8)
        p=np.tile([[.7,.3],[.2,.8]],(8,1))
        self.assertEqual(interval(y,p,np.repeat(np.arange(8),2))["auroc"],[1,1])
        self.assertIsNone(metrics(y*0,p)["auroc"])
        self.assertRaises(ValueError,metrics,y,p*.9)

    def test_model_contract(self):
        net=Network()
        for name,labels in LEADS.items():
            shape=len(labels),len(FEATURES)
            x=torch.ones(4,*shape)
            model=Predict(name,np.zeros(shape),np.ones(shape),net).eval()
            layer=Projection(model,name=="eyes")
            p=layer(x[None] if name=="eyes" else x)
            np.testing.assert_allclose(p.sum(1).detach().numpy(),1,atol=1e-6)
            with tempfile.TemporaryDirectory() as t:
                f=Path(t)/(name+"-joint.pt")
                torch.save(model.state_dict(),f)
                digest=hashed(f)
                self.assertTrue(torch.equal(load(Path(t),name,"joint",digest)(x),model(x)))
                f.write_bytes(b"corrupt")
                self.assertRaises(ValueError,load,Path(t),name,"joint",digest)


if __name__=="__main__":
    unittest.main()
