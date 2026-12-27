"""Synthetic software tests only. Never used in any performance assessment."""
import unittest,tempfile
from unittest.mock import patch
from read11 import *
from fit11 import (group,choose,design,Classifier,clinical,project,locked,within,ALL)
from evaluate11 import applied,describe,ci,samecue
from transfer11 import parse
from match11 import pairs,summary
from package07 import check

def fixture(n=8):
    rng=np.random.default_rng(19)
    x,ok=preprocess(rng.normal(size=(n,len(LEADS),1024)),512)
    return dict(x=x,pre=x.copy(),y=np.arange(n)%2,base=ok.copy(),task=ok.copy(),flag=np.zeros(n,bool),
        emg=ok.copy(),ratio=np.ones((n,4)),person=np.arange(n)//4,file=np.arange(n)//4,
        mode=np.ones(n,int),arm=np.full(n,-1))

class Clinical(unittest.TestCase):
    def test_no_action(self):
        for n in ("present","absent","unknown","conflicting","stale","missing",None):
            r=clinical(blockade=n,confidence=.999,EEG=np.ones(256))
            self.assertEqual(r["action"],"abstain")
            self.assertTrue(all(r[k] is None for k in ("score","depth","confidence","awareness","responsiveness")))

    def test_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp)/".git").mkdir()
            with self.assertRaises(ValueError):
                private(Path(tmp)/"clips")

    def test_no_identifiers(self):
        check({"auc":.5})
        for v in ({"results":{"subject":"p"}},{"data":["sub-001"]},{"ids":[]},{"raw":[1]}):
            with self.assertRaises(ValueError):
                check(v)

    def test_unlocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                locked(private(tmp))

    def test_harmonise(self):
        for fs in (160,512):
            v=compat(fs)
            self.assertEqual(len(v),18)
            self.assertTrue(all(e["totalGainDb"]==0 and not e["referenceMatchesTarget"] for e in v))

class Signals(unittest.TestCase):
    def test_split(self):
        p=partition()
        self.assertEqual(p[1],"train")
        self.assertEqual(list(p.values()).count("test"),14)
        self.assertEqual(set(p),set(range(1,53)))
        self.assertEqual([sum(t==q for t in p.values()) for q in ROLES],[26,6,6,14])

    def test_hashpin(self):
        with self.assertRaises(ValueError):
            fetch(BASE,"other",dict(bytes_url="invalid",path="other",size=10))

    def test_no_clock_substitution(self):
        for rate,n,c in ((128,256,18),(512,1024,17),(160,280,18)):
            with self.assertRaises(ValueError):
                preprocess(np.ones((4,c,n)),rate)

    def test_invalid_samples(self):
        x=np.random.default_rng(1).normal(size=(5,18,1024))
        x[0,0]=3
        x[1,1]=np.nan
        x[2,3]=x[2,4]
        x[3,8,100]=1e6
        a,ok=preprocess(x,512)
        np.testing.assert_array_equal(ok,[False]*4+[True])
        self.assertTrue((a[:4]==0).all())

    def test_scale_and_boundaries(self):
        for hz,n in ((512,1024),(512,1023),(160,320)):
            a=np.random.default_rng(11).normal(size=(2,18,n))
            x,ok=preprocess(a,hz)
            self.assertTrue(ok.all())
            self.assertEqual(x.shape,(2,18,256))
            np.testing.assert_allclose(x[0],preprocess(19*a[:1]+5,hz)[0][0],atol=1e-5)

    def test_emg_ratio(self):
        signal=np.sin(np.arange(3584)*2*np.pi*80/512)
        x=np.tile(signal,(2,4,1))
        x[0,0,1536:2559]*=3
        x[1,2,1536:2559]*=4
        a,ok=muscle(x)
        self.assertTrue(ok.all())
        np.testing.assert_array_equal(direction(a),[0,1])
        np.testing.assert_allclose(a,muscle(4*x)[0],atol=1e-8)
        self.assertFalse(muscle(np.zeros_like(x))[1].any())

    def test_bilateral_ambiguous(self):
        np.testing.assert_array_equal(direction(np.array([[2,1,2,1],[1,1.99,1,1],[3,2,2,1]])),[-1,-1,0])

    def test_flags(self):
        f=dict(bad_trial_idx_mi=[[1],[]],bad_trial_idx_voltage=[[],[5]])
        b=bad_indices(dict(bad_trial_indices=f),5)
        self.assertTrue(b[0,0] and b[1,4] and b.sum()==2)
        f["bad_trial_idx_mi"]=[[0],[]]
        with self.assertRaises(ValueError):
            bad_indices(dict(bad_trial_indices=f),5)

    def test_wrong_run(self):
        for r in (1,2,5,6,9,10,13,14):
            with self.assertRaisesRegex(ValueError,"unilateral"):
                parse(b"",1,r)

    def test_eligibility(self):
        d=fixture()
        d["emg"][0]=False
        d["flag"][1]=True
        d["ratio"][2,1]=1.26
        d["task"][3]=False
        d["base"][4]=False
        d["mode"][5:7]=0
        d["arm"][5:7]=1
        np.testing.assert_array_equal(np.where(group(d,"imagery"))[0],[7])
        np.testing.assert_array_equal(np.where(group(d,"overt"))[0],[5])
        np.testing.assert_array_equal(np.where(group(d,"opposite"))[0],[6])

class Models(unittest.TestCase):
    def test_no_shortcuts(self):
        d=fixture()
        for k in ("ratio","spatial","cnn","prior"):
            v=design(d,k)
            e=d|dict(y=1-d["y"],ratio=20*d["ratio"],person=100+d["person"],mode=1-d["mode"])
            np.testing.assert_array_equal(v,design(e,k))

    def test_time_isolation(self):
        d=fixture()
        for k in ("ratio","spatial","cnn"):
            np.testing.assert_array_equal(design(d,k),design(d|dict(pre=3*d["pre"]),k))
        np.testing.assert_array_equal(design(d,"prior"),design(d|dict(x=2*d["x"]),"prior"))

    def test_no_spectrum_only(self):
        d=fixture()
        d.pop("x")
        d["spectrum"]=np.ones((8,18,30))
        with self.assertRaises(ValueError):
            design(d,"cnn")

    def test_shapes(self):
        d=fixture()
        for k in ALL:
            x=design(d,k)
            p=project(Classifier(k),x)
            self.assertEqual(p.shape,(8,))
            self.assertTrue(np.all((p>=0)&(p<=1)))

    def test_selection(self):
        self.assertEqual(choose(dict(ratio=.61,spatial=.606,cnn=.619,muscle=1.)),"ratio")
        self.assertEqual(choose(dict(ratio=.53,spatial=.66,cnn=.68,prior=1.)),"cnn")

    def test_no_pooling(self):
        d=dict(file=np.array([1,1,2,2,3,3]),y=np.tile([0,1],3),person=np.array([1,1,1,1,2,2]))
        self.assertEqual(within(d,np.array([0,1,1,0,1,0])),{1:.5,2:0.})

    def test_threshold(self):
        d=fixture(4)
        p=np.array([.1,.9,.5,.4])
        self.assertEqual(applied(d,p,.5)["confusion"],[1,1,1,1])
        self.assertEqual(applied(d,p,.70)["abstained"],2)
        self.assertEqual(applied(d,p,.70)["confusion"],[1,0,0,1])
        self.assertIsNone(applied(d,p,.99)["accuracy"]["mean"])

    def test_undefined(self):
        self.assertIsNone(ci([0],[0])["mean"])
        d=fixture()
        self.assertEqual(samecue(d,np.zeros(8))["active_vs_ambiguous"]["n"],0)

    def test_matching(self):
        d=fixture()
        d["ratio"][3,0]=1.15
        rows=pairs(d,1.05)
        self.assertEqual(sum(len(a) for _,a,b in rows),3)
        for k,a,b in rows:
            self.assertEqual(len(a),len(set(a)))
            self.assertEqual(len(b),len(set(b)))
            self.assertTrue((d["person"][a]==d["person"][b]).all())
            self.assertTrue((d["y"][a]!=d["y"][b]).all())
        s=summary(d,{"imagery":d["y"],"muscle":np.ones(8)},1.05)
        self.assertEqual(s["scores"]["muscle"]["mean"],.5)
        self.assertEqual(s["scores"]["imagery"]["mean"],1)
        self.assertFalse(s["sufficient"])

    def test_no_cross_person_match(self):
        d=fixture()
        d["person"]=d["y"].copy()
        self.assertFalse(pairs(d,1.2))

if __name__=="__main__":
    unittest.main()
