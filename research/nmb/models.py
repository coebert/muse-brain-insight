"""Small frozen estimators for study replay. No clinical interface."""
import numpy as np
import torch
from torch import nn
from scipy.special import expit
from scipy.optimize import minimize
from statistics_nmb import fit_lr

class Temporal(nn.Module):
    def __init__(self):
        super().__init__()
        self.blocks=nn.Sequential(nn.Conv1d(2,12,31,stride=3,padding=15),nn.BatchNorm1d(12),nn.ELU(),
                      nn.AvgPool1d(4),nn.Conv1d(12,12,9,padding=4,groups=12),nn.Conv1d(12,8,1),
                      nn.BatchNorm1d(8),nn.ELU(),nn.AdaptiveAvgPool1d(1),nn.Flatten(),nn.Linear(8,1))
    def forward(self,x):return self.blocks(x).flatten()

class Spectral(nn.Module):
    def __init__(self):
        super().__init__()
        self.blocks=nn.Sequential(nn.Conv2d(2,8,(5,3),padding=(2,1)),nn.BatchNorm2d(8),
                     nn.ELU(),nn.AvgPool2d((3,2)),nn.Conv2d(8,8,3,padding=1,groups=8),
                     nn.Conv2d(8,5,1),nn.ELU(),nn.AvgPool2d((3,3)),nn.Flatten(),nn.Linear(30,1))
    def forward(self,x):return self.blocks(x).flatten()

class StudyModel(nn.Module):
    """Input has already been projected onto a bounded spectrum by safety.features."""
    def __init__(self,kind,mean,scale):
        super().__init__()
        self.kind=kind
        self.register_buffer('centre',torch.as_tensor(mean,dtype=torch.float32))
        self.register_buffer('scale',torch.as_tensor(scale,dtype=torch.float32))
        self.register_buffer('slope',torch.tensor(1.))
        self.register_buffer('offset',torch.tensor(0.))
        if kind=='wave':self.base=Temporal()
        elif kind=='spec':self.base=Spectral()
        else:self.base=nn.Linear(len(mean),1)
    def forward(self,x):
        z=self.base((x-self.centre)/self.scale).reshape(-1)
        return torch.sigmoid(self.slope*z+self.offset)

def inputs(rows,kind):
    if kind=='ratio':return np.stack([r['vec'][:2] for r in rows]).astype('float32')
    if kind=='delta':return np.stack([r['vec'][1:2] for r in rows]).astype('float32')
    name='vec' if kind=='linear' else kind
    return np.stack([r[name] for r in rows]).astype('float32')

def logits(model,x):
    with torch.no_grad():
        z=(torch.tensor(x)-model.centre)/model.scale
        return model.base(z).reshape(-1).numpy().astype(float)

def estimate(model,rows):
    with torch.no_grad(): return model(torch.from_numpy(inputs(rows,model.kind))).numpy().astype(float)

def calibrate(model,rows):
    z=logits(model,inputs(rows,model.kind))
    y=np.array([r['y'] for r in rows])
    if len(np.unique(y))!=2:raise ValueError('both calibration classes required')
    def loss(v):
        a,b=v
        m=z*a+b
        return np.sum(np.logaddexp(0,m)-m*y)+.5*((a-1)**2+b*b)
    opt=minimize(loss,[1.,0.],bounds=[(0.,8.),(-6.,6.)])
    if not opt.success:raise ArithmeticError('calibration failed')
    model.slope.fill_(float(opt.x[0]))
    model.offset.fill_(float(opt.x[1]))
    return opt.x.tolist()

def fit(kind,train,choice,device,seed,epochs):
    x=inputs(train,kind)
    y=np.array([r['y'] for r in train])
    if kind=='wave':mean=np.array(0.);scale=np.array(1.)
    elif kind=='spec':mean=x.mean(axis=(0,3),keepdims=True);scale=x.std(axis=(0,3),keepdims=True)
    else:mean=x.astype(float).mean(0);scale=x.astype(float).std(0)
    torch.manual_seed(seed)
    m=StudyModel(kind,mean,np.maximum(scale,.0001))
    if kind not in ('wave','spec'):
        b=fit_lr((x-mean)/np.maximum(scale,.0001),y,penalty=10. if kind=='legacy' else 2.,
                 penalize_intercept=kind=='legacy')
        with torch.no_grad():
            m.base.weight.copy_(torch.tensor(b[1:][None]))
            m.base.bias.copy_(torch.tensor([b[0]]))
        return m.eval(),[]
    m=m.to(device)
    def tensors(x,y):
        return ((torch.from_numpy(x).to(device)-m.centre)/m.scale,torch.tensor(y,dtype=torch.float32,device=device))
    X,Y=tensors(x,y)
    V,W=tensors(inputs(choice,kind),[r['y'] for r in choice])
    loss=nn.BCEWithLogitsLoss()
    opt=torch.optim.AdamW(m.parameters(),lr=.004,weight_decay=.02)
    curve=[]
    order=np.random.default_rng(seed)
    best=(np.inf,None)
    for epoch in range(epochs):
        m.train()
        for idx in np.array_split(order.permutation(len(X)),max(1,len(X)//32)):
            opt.zero_grad(set_to_none=True)
            ix=torch.tensor(idx,device=device)
            l=loss(m.base(X[ix]).flatten(),Y[ix])
            l.backward()
            opt.step()
        m.eval()
        with torch.no_grad():
            train_loss=loss(m.base(X).flatten(),Y).item()
            val_loss=loss(m.base(V).flatten(),W).item()
            curve.append([train_loss,val_loss])
            if val_loss<best[0]:
                best=(val_loss,{k:t.detach().cpu().clone() for k,t in m.state_dict().items()})
    m=m.cpu()
    m.load_state_dict(best[1])
    return m.eval(),curve

def save_model(path,m):
    torch.save({'kind':m.kind,'state':m.state_dict(),'schema':'nmb-01'},path)

def restore(path):
    state=torch.load(path,weights_only=True,map_location='cpu')
    if state['schema']!='nmb-01':raise ValueError('unknown weights')
    params=state['state']
    m=StudyModel(state['kind'],params['centre'],params['scale'])
    m.load_state_dict(params)
    return m.eval()

def explain(model,rows):
    """Signed logit contributions or change in probability under band removal."""
    if model.kind in ('ratio','linear','delta'):
        from safety import NAMES
        vals=(inputs(rows,model.kind)-model.centre.numpy())/model.scale.numpy()
        labels=NAMES[:vals.shape[-1]] if model.kind!='delta' else NAMES[1:2]
        return labels, vals*model.base.weight.detach().numpy()*float(model.slope),'log odds vs training centre'
    if model.kind not in ('wave','spec'):raise ValueError('explain selected candidates only')
    changes=[];p=estimate(model,rows)
    for a,b in [(.5,4),(4,8),(8,13),(13,15)]:
        x=inputs(rows,model.kind)
        if model.kind=='wave':
            f=np.fft.rfftfreq(x.shape[-1],1/125)
            z=np.fft.rfft(x)
            z[:,:,(f>=a)&(f<b)]=0
            x=np.fft.irfft(z,n=x.shape[-1]).astype('float32')
        else:
            f=np.arange(.5,15,.5)
            ix=(f>=a)&(f<b)
            x[:,:,ix,:]=model.centre.numpy()[:,:,ix,:]
        with torch.no_grad(): changes.append(p-model(torch.from_numpy(x)).numpy())
    return ['0.5–4 Hz','4–8 Hz','8–13 Hz','13–15 Hz'],np.array(changes).T,'probability change on band occlusion'
