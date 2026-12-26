"""No patient data. These checks do not estimate sensitivity or clinical accuracy."""
import unittest, tempfile, json, hashlib
from pathlib import Path
from collections import Counter
from dataclasses import asdict
import numpy as np
import torch
from cohort import assign,HASH
from safety import Config,CFG,convert,features,inspect_recording,verdict
from analysis_data import check_disjoint,register,load_dose,coebis,legacy,write,ROOT
from adjudication import primary,covers,stable_transition
from dose import window,classify,process
from models import fit,estimate,explain,calibrate,save_model,restore
from train import choose
from statistics_nmb import exact,summary,paired_ci,detection_delay
from export_onnx import export_one,verify
from supplement import check_sources
from evaluate import perturbed

def fixture(i=0,hz=125):
    t=np.arange(8*hz)/hz
    return (np.array([14*np.sin(2*np.pi*(2+i%2)*t),9*np.cos(2*np.pi*10*t)])
            +np.random.default_rng(i).normal(size=(2,len(t))))

class Guard(unittest.TestCase):
    def setUp(self):
        self.context=dict(recording_sha256='a'*64,source='verified-study-log',blockade='documented-absent',
               conflict=False,bolus=False,reversal_uncertain=False,gap=False,mixed=False,observed_s=0,from_s=1,to_s=10)
    def gate(self,c,**kw):
        r=inspect_recording(fixture(),CFG.channels,125,c,calibrated=True,recording_sha256='a'*64,
               reference='verified-bipolar',passband=[.1,45],offset=2,**kw)
        self.assertEqual(r['status'],'abstain')
        self.assertIsNone(r['consciousness_inference'])
        self.assertFalse({'score','depth','probability','dose','recommendation'}&r.keys())
        return r
    def test_hold_even_if_unblocked(self):
        self.assertIsNone(verdict(self.context,'a'*64,2,10))
        self.gate(self.context)
    def test_blockade(self):
        for v in [None,'unknown','documented','suspected','confirmed','mixed','absent',False]:
            c={**self.context,'blockade':v}
            self.assertIn('blockade unresolved or present',self.gate(c)['warnings'])
            self.assertIn('blockade unresolved or present',self.gate(self.context,embedded=c)['warnings'])
    def test_missing_or_stale(self):
        for change in [{'from_s':3},{'observed_s':-100},{'observed_s':5},{'observed_s':float('nan')},
                       {'to_s':9},{'recording_sha256':'b'*64},{'source':'inferred'}]+[
                       {k:True} for k in ('mixed','conflict','gap','bolus','reversal_uncertain')]:
            self.assertIsNotNone(verdict({**self.context,**change},'a'*64,2,10))
            self.gate({**self.context,**change})
        for k in self.context:
            c=self.context.copy();del c[k]
            self.assertIsNotNone(verdict(c,'a'*64,2,10))
        self.gate(None)
    def test_ood(self):
        self.assertEqual(self.gate(None,ood={'mean':[50]*6,'scale':[1]*6})['ood'],'outside')
    def test_invalid_signal(self):
        for x in [None,[],fixture()[:1],fixture()[:,:-1],np.full((2,1000),np.nan)]:
            r=inspect_recording(x,CFG.channels,125,calibrated=True)
            self.assertEqual(r['coverage'],0); self.assertEqual(r['status'],'abstain')
    def test_no_calibration(self):
        r=inspect_recording(fixture(),CFG.channels,125)
        self.assertIsNone(r['suppression']);self.assertIn('unverified amplitude',r['warnings'])

class Signals(unittest.TestCase):
    def test_montage(self):
        a=fixture(hz=250)
        b=convert(a[::-1],list(reversed(CFG.channels)),250)
        self.assertEqual(b.shape,(2,1000));self.assertGreater(np.corrcoef(a[0,::2],b[0])[0,1],.98)
        for names in [('a','b'),('FP1-F7','FP1-F7'),('FP2-F8',)]:
            self.assertRaises(ValueError,convert,a,names,250)
        self.assertRaises(ValueError,convert,a,CFG.channels,80)
    def test_quality(self):
        a=fixture()
        for x in [np.zeros_like(a),np.tile(a[0],(2,1)),a+100*np.sin(2*np.pi*50*np.arange(1000)/125)]:
            self.assertIsNotNone(features(x)['quality'])
            self.assertIsNone(features(x)['suppression'])
        for v in ['motion','flat']:self.assertIsNotNone(perturbed({'raw':a},v)['quality'])
    def test_frequency(self):
        a=fixture();f=features(a)
        self.assertEqual(f['spec'].shape,(2,29,12))
        b=perturbed({'raw':a},'muscle')
        self.assertGreater(b['emg_proxy_db']-f['emg_proxy_db'],10)
        self.assertLess(np.mean(abs(f['wave']-b['wave'])),.02)
    def test_suppression(self):
        a=fixture()*.25
        a[:,200:340]*=5;a[:,660:800]*=6
        v=features(a)
        # At 0.25 scale the slow channel spans ~7 microvolts, above the 5 µV cutoff.
        self.assertFalse(v['suppression']['burst_suppression_candidate'])
        self.assertEqual(v['suppression']['low_voltage_fraction'],0)
    def test_bilateral_low_excursion(self):
        a=fixture()*.1
        for i in [200,660]:a[:,i:i+140]=fixture()[:,i:i+140]
        v=features(a)
        self.assertTrue(v['suppression']['burst_suppression_candidate'])
        self.assertGreater(v['suppression']['low_voltage_fraction'],0)
        self.assertLess(v['suppression']['low_voltage_fraction'],1)
    def test_window_mask_and_gap(self):
        t=np.arange(1000)/125;x=fixture()[0]
        z=np.zeros((0,2))
        self.assertIsNone(window([(t,x)]*2,0,8,z)[1])
        self.assertEqual(window([(t,x)]*2,0,8,np.array([[7.9,8.2]]))[1],'published mask')
        self.assertEqual(window([(np.delete(t,[100,101]),x[:-2])]*2,0,8,z)[1],'gap')
        x[2]=187.5
        self.assertEqual(window([(t,x)]*2,0,8,z)[1],'saturation')

class Design(unittest.TestCase):
    def test_ids(self):
        ids=list(map(str,range(171)))
        self.assertEqual(assign(ids),assign(ids[::-1]))
        self.assertEqual(Counter(assign(ids).values()),dict(train=80,choose=18,calibrate=18,test=30,reserve=25))
        self.assertRaises(ValueError,assign,ids[1:]+[ids[-1]])
        self.assertRaises(ValueError,check_disjoint,[{'id':1}],[{'id':1}])
        self.assertRaises(ValueError,register,{'digest':'a'},'digest','b')
    def test_reserve(self):
        self.assertRaises(ValueError,load_dose,None,['reserve'],[])
        self.assertRaises(ValueError,process,None,None,['reserve'])
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'partition.json').write_text('{}')
            self.assertRaises(ValueError,load_dose,Path(d),['train'],[])
    def test_truth(self):
        self.assertEqual(classify(0,'LOC'),1);self.assertEqual(classify(1,'ROC'),0)
        for v in [(0,'ROC'),(1,'LOC'),(45,'BIS'),(0,'PARA')]:self.assertRaises(ValueError,classify,*v)
    def test_model_choice(self):
        self.assertEqual(choose(dict(ratio=.704,linear=.705,wave=.709,spec=.71,legacy=.99)),'ratio')
    def test_metrics(self):
        y=[0,1,1,0];p=[.2,.8,.3,.3];m=summary(y,p)
        self.assertEqual(m['cm'],[[2,0],[1,1]])
        self.assertAlmostEqual(m['auc'],.875);self.assertAlmostEqual(m['ap'],(1+2/3)/2)
        self.assertEqual(paired_ci(y,p,[1,1,2,2],iters=50)['participants'],2)
        self.assertIsNone(summary([],[])['auc'])
        self.assertIsNone(exact(0,0));self.assertGreater(exact(0,6)[1],.4)
    def test_original(self):
        check_sources()
        self.assertTrue(np.isfinite(coebis([fixture()],['FP2-FP1','FZ-F7'])).all())
        self.assertEqual(legacy(fixture()).shape,(13,))

def evidence(i=0):
    return dict(subject='X',recording='A',recording_sha256='a'*64,linked_sha256='a'*64,
        start=10+8*i,stop=18+8*i,evidence_start=8+8*i,evidence_end=20+8*i,
        block_from=0,block_to=70,clock_uncertainty_s=.1,command_s=12+8*i,positive_response_s=13+8*i,
        evidence_checked_s=0,expires_s=65,adjudicated=True,aligned=True,motor_assessable=True,
        timing_verified=True,blinded=True,reference_checked=True,native=True,independent=True,
        synchronised=True,command_link_verified=True,block_verified=True,reviewers_agree=True,
        conflict=False,clock_gap=False,mixed=False,reversal_uncertain=False,stale=False,
        blockade='confirmed',method='isolated-forearm',response='positive-command',score=.7,usable=True)

class Blockade(unittest.TestCase):
    def test_ineligible(self):
        r=evidence();self.assertTrue(covers(r))
        for k in ['motor_assessable','aligned','blinded','independent','adjudicated','timing_verified','native',
                  'reviewers_agree','command_link_verified','block_verified','synchronised','reference_checked']:
            self.assertFalse(covers({**r,k:False}))
        for k,v in [('response','no-movement'),('blockade','unknown'),('method','ordinary-grip'),
                    ('stale',True),('conflict',True),('mixed',True),('clock_gap',True),('block_to',18),
                    ('clock_uncertainty_s',4),('positive_response_s',9),('linked_sha256','b'*64),('expires_s',15)]:
            self.assertIsNone(primary([{**r,k:v}],.5,1)['rate'])
    def test_coverage(self):
        s=primary([{**evidence(),'score':None}],.5,1)
        self.assertEqual(s['abstention'],1);self.assertIsNone(s['rate']);self.assertEqual(s['eligible'],1)
    def test_episodes(self):
        s=primary([evidence(0),evidence(1),evidence(3),evidence(4)],.5,2)
        self.assertEqual(s['events'],1);self.assertEqual(s['episodes_s'],[16,16])
        self.assertEqual(primary([evidence(0),{**evidence(1),'usable':False},evidence(2)],.5,2)['events'],0)
        self.assertRaises(ValueError,primary,[evidence(),evidence()],.5,1)
        self.assertRaises(ValueError,primary,[evidence(),{**evidence(1),'subject':'Y'}],.5,1)
    def test_delay(self):
        rows=[(300,308,.6),(308,316,.75)]
        e=dict(motor_assessable=True,loss_confirmed=True,timing_verified=True,constant_block=True,
               blinded=True,independent=True,recording_matched=True,adjudicated=True,bolus=False,reversal=False,
               infusion_change=False,gap=False,conflict=False,method='isolated-forearm',blockade='confirmed',
               verified_from=0,verified_until=400)
        self.assertEqual(stable_transition(e,rows,300,360,.5,2)['delay_s'],16)
        self.assertIsNone(stable_transition({**e,'verified_from':1},rows,300,360,.5,2))
        self.assertIsNone(stable_transition({**e,'bolus':True},rows,300,360,.5,2))
        self.assertTrue(detection_delay([rows[0],(309,317,.8)],300,360,.5,2)['censored'])

class Engine(unittest.TestCase):
    def test_fits_and_onnx(self):
        torch.set_num_threads(1)
        rows=[dict(y=i%2,**features(fixture(i)),legacy=legacy(fixture(i))) for i in range(32)]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            lock=dict(version='fixture',protocol=HASH((ROOT/'protocol.json').read_bytes()),
              code={'safety.py':HASH((ROOT/'safety.py').read_bytes())},config=asdict(CFG),
              outcomes={'transition':dict(selected='wave',models={})})
            for k in ['delta','ratio','linear','legacy','wave','spec']:
                model,history=fit(k,rows[:16],rows[16:22],'cpu',77,2)
                calibrate(model,rows[22:26])
                path=out/('transition-'+k+'.pt')
                save_model(path,model)
                lock['outcomes']['transition']['models'][k]={'weights_sha256':HASH(path.read_bytes())}
                np.testing.assert_allclose(estimate(model,rows[26:]),estimate(restore(path),rows[26:]))
                if k in ('wave','spec'):
                    self.assertEqual(len(history),2)
                    self.assertEqual(explain(model,rows[26:])[1].shape,(6,4))
                    write(out/'lock.json',lock)
                    self.assertLess(export_one(out,'transition',k,rows[26:],lock)['maximum_absolute_error'],1e-5)
            (out/'lock.sha256').write_text(HASH((out/'lock.json').read_bytes()))
            self.assertEqual(verify(out)['version'],'fixture')
            path.write_bytes(b'changed')
            self.assertRaises(ValueError,verify,out)

if __name__=='__main__':unittest.main()
