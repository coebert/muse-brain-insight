"""Internal-only ONNX files. Do not distribute with a live monitor."""
from pathlib import Path
import sys,json
import numpy as np
import torch
import onnx
import onnxruntime as ort
from models import estimate,inputs,restore
from cohort import HASH
from analysis_data import write,ROOT

def verify(run):
    raw=(run/'lock.json').read_bytes()
    if HASH(raw)!= (run/'lock.sha256').read_text().split()[0]:raise ValueError('freeze mismatch')
    lock=json.loads(raw)
    for path,expected in {**lock['code'],'protocol.json':lock['protocol']}.items():
        if HASH((ROOT/path).read_bytes())!=expected:raise ValueError('code drift: '+path)
    for end,z in lock['outcomes'].items():
        for k,s in z['models'].items():
            if HASH((run/(end+'-'+k+'.pt')).read_bytes())!=s['weights_sha256']:
                raise ValueError('changed weights')
    return lock

def export_one(run,endpoint,name,rows,lock):
    m=restore(run/(endpoint+'-'+name+'.pt'))
    x=inputs(rows,name)
    path=run/(endpoint+'-'+name+'.onnx')
    torch.onnx.export(m,torch.tensor(x[:2]),str(path),input_names=['preprocessed_eeg'],
             output_names=['study_event_probability'],opset_version=17,dynamo=False,
             dynamic_axes={'preprocessed_eeg':{0:'N'},'study_event_probability':{0:'N'}})
    checked=onnx.load(str(path))
    onnx.helper.set_model_props(checked,{'purpose':'Offline study only. No awareness, depth or treatment inference.',
                'endpoint':endpoint,'model':name,'safety':'Unsafe standalone. No context or quality gate in graph.',
                'lock':HASH((run/'lock.json').read_bytes())})
    onnx.checker.check_model(checked)
    onnx.save(checked,str(path))
    options=ort.SessionOptions();options.intra_op_num_threads=1
    runtime=ort.InferenceSession(str(path),options,providers=['CPUExecutionProvider'])
    reference=estimate(m,rows)
    errors=[]
    for batch in [1,7,len(rows)]:
        o=np.concatenate([runtime.run(None,{'preprocessed_eeg':x[i:i+batch]})[0] for i in range(0,len(x),batch)])
        errors.append(float(np.max(abs(o-reference))))
    if not np.isfinite(errors).all() or max(errors)>1e-5:raise ValueError('ONNX disagreement')
    info=dict(version=lock['version'],endpoint=endpoint,chosen=name==lock['outcomes'][endpoint]['selected'],
           kind=name,input=['N',*x.shape[1:]],output=['N'],dtype='float32',runtime=ort.__version__,
           model_file=path.name,onnx_sha256=HASH(path.read_bytes()),matched_events=len(x),
           maximum_absolute_error=max(errors),tolerance=1e-5,preprocessing=lock['config'],
           preprocessing_sha256=lock['code']['safety.py'],normalisation_and_calibration='in graph',
           input_key='preprocessed_eeg',output_key='study_event_probability',
           positive='documented loss key' if endpoint=='transition' else 'MOAA/S bin 1',
           negative='documented return key' if endpoint=='transition' else 'MOAA/S bin 5',
           restrictions='Isolated retrospective evaluation. Never use graph alone. Public API abstains.',
           consciousness_inference=None)
    write(path.with_suffix('.io.json'),info)
    return info
