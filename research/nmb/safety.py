"""Public research API. No inference engine, free-text path or depth score here."""
import json
import numpy as np
from scipy import signal
from scipy.special import entr
from dataclasses import asdict, dataclass
from fractions import Fraction

@dataclass(frozen=True)
class Config:
    channels: tuple = ('FP1-F7','FP2-F8')
    hz: int = 125
    seconds: int = 8
    low: float = 0.5
    high: float = 15.
    emg: tuple = (30.,42.)
    notch: int = 50
    min_windows: int = 8
    min_fraction: float = .75
    max_age_s: int = 60
    min_ptp: float = 1.
    max_ptp: float = 500.
    suppression_uv: float = 5.
    def __post_init__(self):
        if not (0 < self.low < self.high <= 20 < self.emg[0] < self.emg[1] < self.hz/2
                and self.seconds>=4 and len(self.channels)==2 and len(set(self.channels))==2
                and self.notch in (0,50,60)):
            raise ValueError('unsupported research configuration')
CFG=Config()
NAMES=['log theta / delta','log alpha / delta','low-band entropy','low-band SEF95','alpha variability','left–right alpha difference']
BANDS=[(.5,4),(4,8),(8,13),(13,20),(20,30),(30,42)]

def convert(x,names,hz,cfg=CFG):
    """Convert one contiguous segment in verified physical units, never stitch across gaps."""
    x=np.asarray(x,dtype=float)
    if not isinstance(hz,(int,float)) or not np.isfinite(hz) or not 100<=hz<=10000:
        raise ValueError('unsupported sampling rate')
    if x.ndim!=2 or len(names)!=x.shape[0] or len(names)!=len(set(names)) or any(k not in names for k in cfg.channels):
        raise ValueError('missing, duplicate or mislabelled derivation')
    x=x[[names.index(k) for k in cfg.channels]]
    if x.shape[1]<2 or not np.isfinite(x).all(): raise ValueError('gap or nonfinite samples')
    if hz!=cfg.hz:
        ratio=Fraction(cfg.hz)/Fraction(str(hz))
        if max(ratio.numerator,ratio.denominator)>10000: raise ValueError('unsupported rate ratio')
        x=signal.resample_poly(x,ratio.numerator,ratio.denominator,axis=-1,padtype='line')
    return x

def qc(x,cfg=CFG):
    if not np.isfinite(x).all(): return 'nonfinite'
    if np.any(np.ptp(x,axis=1)<cfg.min_ptp): return 'flat'
    if np.any(np.ptp(x,axis=1)>cfg.max_ptp): return 'amplitude excursion'
    if np.max(abs(np.diff(x,axis=-1)))>180: return 'step'
    if np.any(np.std(x.reshape(2,-1,cfg.hz),axis=-1)<.05): return 'dropout'
    if np.any(np.mean(np.diff(x,axis=-1)==0,axis=-1)>.1): return 'clipping or sample holds'
    if np.std(x[0]-x[1])<.01: return 'duplicate signal'
    f,p=signal.welch(x,fs=cfg.hz,nperseg=cfg.hz*2)
    mains=(abs(f-50)<1.1)|(abs(f-60)<1.1)
    if np.any(p[:,mains].sum(1)>.25*p.sum(1)): return 'line noise'
    return None

def suppression(x,fs,cutoff):
    # Bilateral low excursion in half-second bins. Flatline/dropout already excluded.
    t=np.rint(np.arange(0,x.shape[1]+1,fs/2)).astype(int)
    y=signal.sosfiltfilt(signal.butter(4,[.5,30],fs=fs,btype='bandpass',output='sos'),x)
    pp=np.asarray([np.ptp(y[:,i:j],axis=1) for i,j in zip(t,t[1:])])
    small=(pp<cutoff).all(1)
    runs=np.diff(np.r_[False,small,False].astype(int))
    lengths=(np.where(runs==-1)[0]-np.where(runs==1)[0])
    return {'low_voltage_fraction':float(small.mean()),
            'burst_suppression_candidate':bool((lengths>=1).sum()>=2 and (pp>15).all(1).any()),
            'max_low_voltage_s':float(lengths.max(initial=0)/2)}

def features(x,cfg=CFG):
    fs=cfg.hz
    x=np.asarray(x,dtype=float)
    if x.shape!=(2,fs*cfg.seconds): raise ValueError('incomplete window or missing channel')
    reason=qc(x,cfg)
    if reason: return {'quality':reason,'suppression':None}
    x=signal.detrend(x,axis=-1)
    if cfg.notch and cfg.notch<fs/2:
        b,a=signal.iirnotch(cfg.notch,30,fs=fs)
        x=signal.filtfilt(b,a,x,axis=-1)
    f,p=signal.welch(x,fs=fs,nperseg=2*fs)
    power=lambda lo,hi:p[:,(f>=lo)&(f<hi)].sum(1)*(f[1]-f[0])
    bands=np.stack([power(*s) for s in BANDS[:-1]+[cfg.emg]],axis=1)
    def detail(lo,hi):
        idx=(f>=lo)&(f<hi)
        rel=p[:,idx]/np.maximum(1e-18,p[:,idx].sum(1,keepdims=True))
        return entr(rel).sum(1)/np.log(idx.sum()), f[idx][(rel.cumsum(1)>=.95).argmax(1)]
    entropy,edge=detail(cfg.low,cfg.high)
    wide_e,wide_f=detail(.5,30)
    # Fixed low-band projection. Neither EMG proxy nor wide-band diagnostics are inputs.
    freq=np.fft.rfftfreq(x.shape[1],1/fs)
    z=np.fft.rfft(x,axis=1)
    z[:,(freq<cfg.low)|(freq>=cfg.high)]=0
    slow=np.fft.irfft(z,n=x.shape[1],axis=-1)
    slow=slow/np.maximum(1e-8,slow.std(1,keepdims=True))
    ff,tt,s=signal.spectrogram(slow,fs=fs,window='hann',nperseg=fs*2,
                               noverlap=fs+fs//2,scaling='density',detrend=False)
    spec=s[:,(ff>=cfg.low)&(ff<cfg.high)]
    alpha=spec[:,(ff[(ff>=cfg.low)&(ff<cfg.high)]>=8)&(ff[(ff>=cfg.low)&(ff<cfg.high)]<13)]
    ratios=np.log(np.maximum(bands[:,1:3],1e-14)/np.maximum(bands[:,0:1],1e-14))
    v=[*ratios.mean(0),entropy.mean(),edge.mean(),np.log(1e-8+alpha.sum(1)).std(1).mean(),
       abs(ratios[1,1]-ratios[0,1])]
    return {'quality':None,'suppression':suppression(x,fs,cfg.suppression_uv),
            'bands_uv2':bands.mean(0).tolist(),'entropy':float(wide_e.mean()),'sef95_hz':float(wide_f.mean()),
            'emg_proxy_db':float(10*np.log10(max(1e-15,bands[:,-1].mean()))),
            'vec':np.asarray(v),'wave':slow.astype('float32'),'spec':np.log(spec+1e-6).astype('float32')}

def verdict(context,digest,start,stop,cfg=CFG):
    if not isinstance(context,dict): return 'missing independent evidence'
    if context.get('recording_sha256')!=digest or len(digest)!=64: return 'recording mismatch'
    if context.get('source') not in ('adjudicated-chart','verified-study-log'): return 'unverified source'
    if context.get('blockade')!='documented-absent': return 'blockade unresolved or present'
    if any(context.get(k) is not False for k in ('conflict','bolus','reversal_uncertain','gap','mixed')):
        return 'conflict, exposure, gap or incomplete evidence'
    t=[context.get(k) for k in ('observed_s','from_s','to_s')]+[start,stop]
    if not all(type(q) in (float,int) and np.isfinite(q) for q in t):return 'invalid clock'
    obs,a,b,lo,hi=t
    if not (obs<=a<=lo<hi<=b and hi-obs<=cfg.max_age_s): return 'stale, future or incomplete evidence'
    return None

def inspect_recording(wave,names,hz,context=None,*,calibrated=False,recording_sha256='',offset=0,
                      embedded=None,reference=None,passband=None,cfg=CFG,ood=None):
    """Strict descriptor-only interface. Every invocation begins with empty state."""
    out=dict(schema='mindguard.nmb/1',status='abstain',research_only=True,consciousness_inference=None,
             quality=[],warnings=['No independent responsiveness or awake-blockade validation'],
             coverage=0.,suppression=None,ood='unassessed')
    if calibrated is not True:
        out['warnings'].append('unverified amplitude');return out
    try:
        if len(wave[0])%int(cfg.seconds*hz)!=0: raise ValueError('incomplete segment')
        x=convert(wave,names,hz,cfg)
        if passband is None or not (0<=passband[0]<=cfg.low and cfg.emg[1]<=passband[1]<=hz/2):
            raise ValueError('unverified bandwidth')
        if reference not in ('verified-bipolar','verified-common-reference'):
            raise ValueError('unverified reference')
        w=cfg.hz*cfg.seconds
        for c in [context]+([embedded] if embedded is not None else []):
            reason=verdict(c,recording_sha256,offset,offset+x.shape[1]/cfg.hz,cfg)
            if reason: out['warnings'].append(reason)
        rows=[features(x[:,i:i+w],cfg) for i in range(0,x.shape[1],w)]
        good=[r for r in rows if not r['quality']]
        out['coverage']=len(good)/len(rows)
        out['quality']=[r['quality'] or 'usable' for r in rows]
        out['suppression']=[r['suppression'] for r in rows]
        if len(good)<cfg.min_windows or out['coverage']<cfg.min_fraction:
            out['warnings'].append('insufficient usable duration')
        if good:
            out['spectral_descriptors']={k:float(np.median([r[k] for r in good])) for k in ('entropy','sef95_hz','emg_proxy_db')}
            if ood is not None:
                z=np.abs((np.stack([r['vec'] for r in good])-np.array(ood['mean']))/np.array(ood['scale']))
                if not np.isfinite(z).all():raise ValueError('invalid reference distribution')
                out['ood']='outside' if np.any(z>4) else 'within descriptor range only'
                if out['ood']=='outside':out['warnings'].append('out of distribution')
    except (TypeError,KeyError,ValueError,IndexError,ZeroDivisionError,OverflowError) as exc:
        out['warnings'].append('invalid signal or metadata: '+str(exc)[:80])
    return out
