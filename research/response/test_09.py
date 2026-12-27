"""Software tests use fixtures only. None supplies clinical evidence."""
from collections import Counter
import unittest
import numpy as np
import torch
from read09 import align,trials,process,crop,partition,quarantine,stem,unique,montage,gate
from fit09 import clinical,within,choose,ORDER,project,Head,combine
from drowsy09 import adjacent
from delay09 import split
from transfer09 import targets
from audit09 import influence
from package07 import check


def example(kind="hit",rt=500):
    times=[0,400,800,1200]
    rows=[dict(value=a,stimulus="nontarget",response_type="n/a",response_time="n/a") for a in "ABAC"]
    rows[2].update(stimulus="target",response_type=kind)
    if kind=="hit":
        rows[2].update(response_time=str(rt))
        rows.insert(3,dict(value="rt",stimulus="n/a",response_type="hit",response_time=str(rt)))
        times.insert(3,800+rt*256/1000)
    return rows,np.array(times)


class Protocol(unittest.TestCase):
    def test_scope(self):
        for v in (None,"stale","unknown","confirmed","conflicting","none",False):
            d=clinical(blockade=v)
            self.assertEqual(d["action"],"abstain")
            for k in ("responsiveness","score","awareness","depth","confidence"):
                self.assertIsNone(d[k])

    def test_grouping(self):
        keys=[f"sub-{i:03d}" for i in range(1,25)]
        p=partition(keys)
        self.assertEqual(p,partition(keys[::-1]))
        self.assertEqual(Counter(p.values()),dict(train=12,choice=3,cal=3,test=6))
        with self.assertRaises(ValueError):
            partition(keys[1:])

    def test_duplicates(self):
        doc=dict(parts={"x":"test","y":"train"},entries={})
        for k in doc["parts"]:
            for v in ("pre","post"):
                for t in (2,3):
                    id=stem(k,v,t)+"events.tsv"
                    doc["entries"][id]={"checksum":"common" if (t,v)==(3,"pre") else id}
        self.assertEqual(quarantine(doc),{"x","y"})

    def test_stream_repeat(self):
        for f,v in (("signal","x"),("leads",["l"]),("unit",["u"]),("alias","repeat")):
            rows=[dict(id=k,name=k,alias=k)|{f:v} for k in "ab"]
            with self.assertRaises(ValueError):
                unique(rows)

    def test_alignment(self):
        rows=[dict(sample=k,value="A",onset=k/256) for k in range(100)]
        events=[dict(type="A",latency=k+1) for k in range(100)]
        self.assertEqual(align(events,rows,256)[1],1)
        events[5]["latency"]+=1
        with self.assertRaises(ValueError):
            align(events,rows,256)

    def test_hit(self):
        a,t=example()
        self.assertEqual(trials(a,t,2)[0],[(800,1,500,2)])
        a[3]["response_time"]="505"
        self.assertFalse(trials(a,t,2)[0])

    def test_nontarget(self):
        a,t=example("miss")
        a[2]["stimulus"]="nontarget"
        self.assertFalse(trials(a,t,2)[0])

    def test_miss(self):
        a,t=example("miss")
        self.assertEqual(trials(a,t,2)[0],[(800,0,0.,2)])
        t[-1]=1183
        self.assertFalse(trials(a,t,2)[0])

    def test_false_target(self):
        a,t=example()
        a[2]["value"]="D"
        self.assertEqual(trials(a,t,2)[1]["sequence"],1)

    def test_overlap(self):
        a,t=example()
        a.insert(2,dict(value="rt"))
        t=np.insert(t,2,550)
        self.assertEqual(trials(a,t,2)[1]["previous_press"],1)

    def test_double(self):
        a,t=example()
        a.insert(4,dict(value="rt"))
        self.assertFalse(trials(a,np.insert(t,4,975),2)[0])

    def test_near_boundary(self):
        for rt in (100.,149.,1501.):
            self.assertFalse(trials(*example("hit",rt),2)[0])

    def test_causal_crop(self):
        a=np.random.default_rng(9).normal(size=(10,2000))
        for mode,end in (("pre",784),("early",864)):
            u=crop(a,np.array([800]),mode)
            b=a.copy()
            b[:,end:]=np.nan
            np.testing.assert_array_equal(u,crop(b,np.array([800]),mode))

    def test_bad_leads(self):
        x=np.random.default_rng(9).normal(size=(4,10,256))
        x[1,0]=x[1,5]
        x[2,3]=np.nan
        x[3,6]=0
        self.assertEqual(process(x)[1].tolist(),[True,False,False,False])
        with self.assertRaises(ValueError):
            process(x[:,:7])

    def test_invariant(self):
        x=np.random.default_rng(8).normal(size=(3,10,256))
        np.testing.assert_allclose(process(x)[0],process(3*x+100.)[0],atol=1e-5)
        h=x.copy()
        h[:,8:]=0
        v,ok,proxy=process(h)
        self.assertTrue(ok.all() and np.isnan(proxy).all())
        np.testing.assert_array_equal(process(x)[0],v)

    def test_montage(self):
        self.assertEqual(len(montage()),8)
        import subprocess
        with self.assertRaises(subprocess.CalledProcessError):
            gate(dict(reference="unknown",sampleRateHz=256,lowHz=10,highHz=20,note="test"),["Pz"])

    def test_model_input(self):
        x=np.random.default_rng(10).normal(size=(8,8,128))
        for k in ORDER:
            net=Head(k).eval()
            p=project(net,x,k)
            self.assertEqual(p.shape,(8,))
            self.assertTrue(np.all((p>=0)&(p<=1)))
            self.assertEqual(influence(x,net,k).shape,(8,8))

    def test_load_only(self):
        d=dict(person=np.repeat([0,1],4),file=np.repeat([0,1,2,3],2),y=np.tile([0,1],4))
        self.assertEqual(within(d,d["file"]),{0:.5,1:.5})

    def test_simplicity(self):
        self.assertEqual(choose(dict(spectral=.601,time=.602,wave=.61,tiles=.609)),"spectral")

    def test_transfer(self):
        self.assertEqual(list(targets([(1000,2),(1120,5)],1600)),[1000])
        for seq in [[(1000,2),(1050,5)],[(1000,2),(1120,5),(1200,5)],[(600,5),(1000,2),(1120,5)]]:
            self.assertEqual(len(targets(seq,1600)),0)

    def test_gaps(self):
        a={(1,1):(1.,1),(1,3):(2.,1),(2,4):(3.,0),(2,5):(4.,1)}
        v=adjacent(a)
        self.assertEqual(len(v),1)
        self.assertEqual(v[0][0].tolist(),[3.,4.])

    def test_folds(self):
        self.assertEqual(Counter(split([str(j) for j in range(15)]).values()),{0:5,1:5,2:5})

    def test_share(self):
        for k in ("subject","id","signal","samples","patient"):
            with self.assertRaises(ValueError):
                check({k:1})


if __name__=="__main__":
    torch.set_num_threads(2)
    unittest.main()
