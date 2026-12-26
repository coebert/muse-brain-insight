"""Temporary software rehearsal. No participant records, downloads, real model weights or retained results."""
import io,json,tempfile,unittest,contextlib
from pathlib import Path
from unittest.mock import patch
import numpy as np
import torch
import cohort,analysis_data,train,evaluate,supplement,dashboard,verify_local,challenge
from test_nmb import fixture

class Pipeline(unittest.TestCase):
    def test_disposable_pipeline(self):
        # Everything here lives under a temporary directory and dies at the end of this test.
        # The importer and production protocol are never changed.
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/'fixture';folder.mkdir()
            plan=cohort.assign(['fixture-'+str(i) for i in range(171)])
            analysis_data.write(folder/'partition.json',plan)
            h=cohort.HASH((folder/'partition.json').read_bytes())
            self.assertNotEqual(h,analysis_data.PROTO['partition_sha256'])
            def create(part):
                for i,(key,p) in enumerate(plan.items()):
                    if p!=part:continue
                    events=[];signals=[]
                    for j,task in enumerate(['transition','moaas','immediate']):
                        for y in (0,1):
                            t=50+50*y+120*(task=='moaas')
                            events.append(dict(y=y,kind=task,near_moaas=None,propofol_before=True,
                                  t=t,start=t-(8 if task=='immediate' else 14),index=len(signals),reason=None))
                            signals.append(fixture(5000+6*i+2*j+y))
                    x=np.asarray(signals,dtype='<f4')
                    m=dict(wave_sha256=cohort.HASH(x.tobytes()),events=events,
                        record=dict(age=30+i%50,id=key,split=part,hand='right',nmb='unknown',
                                    sha256=cohort.HASH(key.encode())))
                    np.savez_compressed(folder/(key+'.npz'),wave=x,meta=json.dumps(m))
            def other(*_):
                return [dict(**analysis_data.features(fixture(9000+i*6+j)),id='fixture-other-'+str(i),
                             montage=montage,y=stage) for i in range(3)
                       for montage in ('frontal','posterior') for stage in (-1,0,1) for j in range(3)]
            run=root/'fixture-run'
            for fold in ['train','choose','calibrate']:create(fold)
            self.assertEqual(len(list(folder.glob('*.npz'))),116)
            with patch.dict(analysis_data.PROTO,partition_sha256=h,epochs=2),contextlib.redirect_stdout(io.StringIO()):
                train.run(folder,run,'cpu')
                self.assertTrue((run/'lock.sha256').is_file())
                create('test')
                self.assertEqual(len(list(folder.glob('*.npz'))),146)
                with patch.object(evaluate,'oslo',other):evaluate.review(folder,run,None)
                supplement.audit(folder,run)
                key=cohort.HASH((run/'lock.json').read_bytes())
                analysis_data.write(run/'latency.json',dict(lock=key,directions={}))
                analysis_data.write(root/'fixture-figure.json',dict(source_sha256=challenge.SOURCE,alpha=[],fits={}))
                self.assertEqual(verify_local.audit(run),key)
                self.assertRaises(ValueError,verify_local.audit,run,True)
                target=root/'fixture-view.html'
                dashboard.build(run,root/'fixture-figure.json',target)
                text=target.read_text()
                self.assertIn('R01',text)
                self.assertNotIn('fixture-',text)
                self.assertNotIn('__PAYLOAD__',text)
                self.assertIn("connect-src 'none'",text)
                self.assertRaises(ValueError,dashboard.build,run,root/'fixture-figure.json',analysis_data.ROOT/'viewer.html')
                (run/'transition-wave.onnx').write_bytes(b'tampered')
                self.assertRaises(ValueError,verify_local.audit,run)
            self.assertRaises(ValueError,analysis_data.load_dose,folder,['train'],['transition'])
