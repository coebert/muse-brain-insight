"""Non-human fixtures and release invariants. Tests never estimate human performance."""
import unittest
import numpy as np
from read08 import allocate,band,BANDS,previous,BASIC
from fit08 import clinical,scores_at,combine,calibrate_one
from response08 import transform,pair,timed,BLOCK,compatibility
from evaluate08 import series,weights,compare,task_counts
from reliability08 import discordant
from fit07 import history
from shift08 import split,fit,distance
from package07 import check


class Protocol(unittest.TestCase):
    def test_status(self):
        for value in ("unknown","expired",None,True,"confirmed","absent","conflicting",np.nan):
            d=clinical(blockade=value,signal=np.ones(500))
            self.assertEqual(d["action"],"abstain")
            for k in ("depth","awareness","confidence"):
                self.assertIsNone(d[k])

    def test_partition(self):
        keys=["tr03-0005"]+["X"+str(j) for j in range(993)]
        age={k:(20,55,74)[i%3] for i,k in enumerate(keys)}
        a,used=allocate(keys,age)
        self.assertFalse({r["id"] for r in a}&(used|{keys[0]}))
        self.assertEqual(a,allocate(keys[::-1],age)[0])
        for label in BANDS:
            self.assertEqual(sum(r["group"]==label and r["split"]=="calibration" for r in a),20)
            self.assertEqual(sum(r["group"]==label and r["split"]=="assessment" for r in a),40)
        with self.assertRaises(ValueError):
            allocate(keys[:-1]+keys[:1],age)

    def test_bands(self):
        self.assertEqual([band(v) for v in (17,18,39,40,64,65)],[None,*[BANDS[0]]*2,*[BANDS[1]]*2,BANDS[2]])
        with self.assertRaises(ValueError):
            band(-1)

    def test_bootstrap(self):
        w=weights([1,1,2,2,2])
        self.assertTrue((w[:,:2].sum(1)==2).all() and (w[:,2:].sum(1)==3).all())
        self.assertTrue(np.array_equal(w,weights([1,1,2,2,2])))

    def test_calibrate(self):
        y=(np.arange(100)%4==0).astype(int)
        d=calibrate_one(y+np.sin(np.arange(100)),y)
        self.assertLessEqual(d["sleep_false_fraction"],.05)
        self.assertGreater(scores_at(1.,d),scores_at(-1.,d))
        with self.assertRaises(ValueError):
            calibrate_one(np.zeros(2),np.zeros(2))

    def test_blend(self):
        v={k:np.ones(4)*j for j,k in enumerate(BASIC)}
        self.assertTrue(np.all(combine(v,{k:{"calibration":[2,1]} for k in v})==2.))
        with self.assertRaises(ValueError):
            combine({},{})

    def test_null_advantage(self):
        r=dict(y=np.arange(60)//30,ok=np.ones(60,bool),chin=np.arange(60),group=BANDS[0])
        a=[np.arange(60)*.01]*3
        b=[v>.2 for v in a]
        c=compare([r]*3,a,a,b,b)
        for key in ("partial","sleep","low"):
            self.assertEqual(c[key]["ci"],[0,0])
        self.assertFalse(c["passed"])

    def test_clock(self):
        a=[dict(type="2",latency=201),dict(type=5,latency=301)]
        b=[dict(value="2",sample="200",onset=".4",trial_type="go"),
           dict(value="5",sample="300",onset=".6",trial_type="button press")]
        self.assertEqual(timed(a,b,500),[(200,2),(300,5)])
        for changed in (dict(onset=".602"),dict(trial_type="go"),dict(sample="301",onset=".602")):
            with self.assertRaises(ValueError):
                timed(a,[b[0],b[1]|changed],500)

    def test_ambiguity(self):
        for seq in [[(0,2),(100,5),(300,5)],[(0,2),(74,5)],[(0,2),(751,5)],[(0,2),(100,1),(150,5)]]:
            self.assertEqual(pair(seq,BLOCK)[2]["paired"],0)
        self.assertEqual(pair([(0,2),(75,5),(1000,2),(1750,5)],BLOCK)[2]["paired"],2)

    def test_boundaries(self):
        c,s,t=pair([(14980,2),(15100,5),(15200,2),(15300,5),(18000,2),(18100,5),(30200,2),(30300,5)],3*BLOCK)
        self.assertEqual(list(c),[0,2,1])
        self.assertEqual(s,[150,15150])
        self.assertEqual(t["paired"],4)
        self.assertEqual(t["same_block"],3)

    def test_quality(self):
        x=np.random.default_rng(8).normal(size=(3,BLOCK))
        self.assertTrue(transform(x,[0])[1][0])
        for i in range(3):
            a=x.copy()
            a[i]=0
            self.assertFalse(transform(a,[0])[1][0])
        x[1]=x[0]
        self.assertFalse(transform(x,[0])[1][0])

    def test_resample_offset_and_future(self):
        x=np.random.default_rng(92).normal(size=(3,2*BLOCK))
        a=transform(x,[0])[0]
        x[:,BLOCK:]=np.nan
        x[0]+=1e5
        x[1]-=2e5
        b,ok=transform(x,[0])
        self.assertTrue(ok[0])
        np.testing.assert_allclose(a,b,atol=1e-9)
        self.assertFalse(transform(x,[0],"constant")[1][0])

    def test_no_history(self):
        r=dict(pre=np.full((3,24),1.),pok=np.ones(3,bool))
        sig,i=series(r,"before")
        h=history(sig["wide"],sig["ok"],{"centre":np.zeros(24),"scale":np.ones(24)})
        self.assertEqual(h[i,:4].sum(),0)
        self.assertEqual(h[i,-1,24].sum(),3)

    def test_no_denominator(self):
        a=task_counts([(3,0,0,0)])
        self.assertIsNone(a["person_rate"]["mean"])
        self.assertEqual(a["assessable"],0)

    def test_runs_respect_gaps(self):
        d=discordant(np.array([1,0,1,1],bool),np.full(4,.1),np.full(4,.7),np.array([0,0,1,0],bool),.4)
        self.assertEqual((d["corrected"],d["longest"],d["low_unflagged"]),(3,2,2))

    def test_warning_split(self):
        rng=np.random.default_rng(7)
        rows=[dict(group=g,id=g+"_"+str(i),wide=rng.normal(size=(20,24)),ok=np.ones(20,bool))
              for g in BANDS for i in range(20)]
        a,b=split(rows)
        self.assertFalse({r["id"] for r in a}&{r["id"] for r in b})
        spec=fit(rows)
        x=np.concatenate([r["wide"] for r in b])
        self.assertLessEqual((distance(x,spec)>spec["cut"]).mean(),.05)
        rows[-1]["id"]=rows[0]["id"]
        with self.assertRaises(ValueError):
            split(rows)

    def test_invalid_warning(self):
        with self.assertRaises(ValueError):
            distance(np.full((2,24),np.nan),{})

    def test_private(self):
        for key in ("id","trace","signal","waveform","records"):
            with self.assertRaises(ValueError):
                check({key:[1]})

    def test_compatibility(self):
        self.assertEqual(len(compatibility()),2)


if __name__=="__main__":
    unittest.main()
