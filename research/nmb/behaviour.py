"""Offline behavioural transfer. Input is two derived features, never voltage or patient context."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path

import numpy as np
import scipy
from scipy.optimize import minimize
from scipy.special import expit
import torch
from torch import nn

from auxiliary import checksum, site
from granada_link import PACK, MAP, TABLES, download, get_tables, subset
from statistics_nmb import fit_lr

VERSION = "granada-02"
CANDIDATES = ("ratio", "linear", "tiny")
SEED = 4817


def write(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def metrics(y, p):
    """Tied scores are grouped. PR metric is average precision, not trapezoidal area."""
    y, p = np.asarray(y), np.asarray(p, float)
    if (y.shape != p.shape or y.ndim != 1 or not set(y) <= {0, 1} or
            not np.isfinite(p).all() or np.any((p < 0) | (p > 1))):
        raise ValueError("invalid evaluation inputs")
    if not len(p):
        return {"n": 0}
    yp, yn = int(y.sum()), int(len(y) - y.sum())
    ix = np.argsort(-p)
    end = np.r_[np.flatnonzero(np.diff(p[ix])), len(ix)-1]
    hit = np.cumsum(y[ix])[end]
    avg, roc = None, None
    if yp and yn:
        tp = np.r_[0, hit]
        fp = np.r_[0, end + 1 - hit]
        avg = float(np.sum(np.diff(tp) * hit / (end + 1)) / yp)
        roc = float(np.sum(np.diff(fp) * (tp[1:] + tp[:-1])) / (2. * yp * yn))
    g = np.minimum((5 * p).astype(int), 4)
    err = np.bincount(g, weights=p-y, minlength=5)
    t = int(np.sum((p >= .5) & (y == 1)))
    f = int(np.sum((p >= .5) & (y == 0)))
    return dict(n=len(p), omissions=yp, auroc=roc, ap=avg, brier=float(np.mean((p-y)**2)),
                ece=float(np.sum(np.abs(err))/len(p)), cm=[[yn-f, f], [yp-t, t]],
                sensitivity=t/yp if yp else None, specificity=1-f/yn if yn else None,
                precision=t/(t+f) if t+f else None)


def uncertainty(ids, y, p, keep):
    def score(idx):
        d = metrics(y[idx], p[idx])
        d["abstention"] = float(1 - keep[idx].mean())
        return d
    ids = np.asarray(ids)
    groups = [np.where(ids == k)[0] for k in np.unique(ids)]
    result = score(np.arange(len(y)))
    result["retained"] = metrics(y[keep], p[keep])
    within = [score(i)["auroc"] for i in groups if len(set(y[i])) == 2]
    result.update(ids=len(groups), within_ids=len(within),
                  mean_within_auc=float(np.mean(within)) if within else None)
    rng = np.random.default_rng(SEED)
    draws = []
    for _ in range(1000):
        sample = rng.integers(0, len(groups), len(groups))
        draws.append(score(np.concatenate([groups[i] for i in sample])))
    result["ci"] = {}
    for k in ("auroc", "ap", "sensitivity", "specificity", "precision", "brier", "ece", "abstention"):
        values = [d[k] for d in draws if d[k] is not None]
        if values:
            result["ci"][k] = np.quantile(values, [.025, .975]).tolist()
    return result


class Probe(nn.Module):
    def __init__(self, kind, centre, scale):
        super().__init__()
        if kind not in CANDIDATES:
            raise ValueError("unknown model")
        self.kind = kind
        self.register_buffer("mean", torch.tensor(centre, dtype=torch.float32))
        self.register_buffer("sd", torch.tensor(scale, dtype=torch.float32))
        self.register_buffer("cal", torch.tensor([1., 0.]))
        self.net = (nn.Sequential(nn.Linear(2, 4), nn.Tanh(), nn.Linear(4, 1))
                    if kind == "tiny" else nn.Linear(len(centre), 1))

    def logits(self, x):
        if self.kind == "ratio":
            x = x[:, :1] - x[:, 1:2]
        return self.net((x-self.mean)/self.sd).flatten()

    def forward(self, x):
        return torch.sigmoid(self.logits(x)*self.cal[0] + self.cal[1])


def tensor(x):
    return torch.as_tensor(x, dtype=torch.float32)


@torch.no_grad()
def predict(model, x):
    return model(tensor(x)).cpu().numpy().astype(float)


def fit_model(kind, x, y):
    torch.manual_seed(SEED)
    raw = x[:, :1] - x[:, 1:2] if kind == "ratio" else x
    mean, sd = raw.mean(0), np.maximum(raw.std(0), 1e-7)
    model = Probe(kind, mean, sd)
    losses = []
    if kind == "tiny":
        opt = torch.optim.AdamW(model.parameters(), lr=.025, weight_decay=.02)
        x0, y0 = tensor(x), tensor(y)
        for _ in range(30):
            opt.zero_grad()
            loss = nn.functional.binary_cross_entropy_with_logits(model.logits(x0), y0)
            losses.append(loss.item())
            loss.backward()
            opt.step()
    else:
        b = fit_lr((raw - mean)/sd, y, penalty=2.)
        with torch.no_grad():
            model.net.weight.copy_(tensor(b[1:][None]))
            model.net.bias.copy_(tensor(b[:1]))
    return model.eval(), losses


def calibrate(model, x, y):
    if set(y) != {0, 1}:
        raise ValueError("empty calibration class")
    z = model.logits(tensor(x)).detach().numpy().astype(float)
    def f(v):
        t = z*v[0] + v[1]
        err = expit(t)-y
        return (np.sum(np.logaddexp(0, t)-t*y) + .5*((v[0]-1)**2 + v[1]**2),
                np.array([err@z + v[0]-1, err.sum()+v[1]]))
    sol = minimize(f, [1., 0.], jac=True, bounds=[(0., 8.), (-6., 6.)])
    if not sol.success:
        raise ValueError("failed calibration")
    model.cal.copy_(tensor(sol.x))


def restore(out, kind, digest):
    path = out / (kind + ".pt")
    if checksum(path) != digest:
        raise ValueError("checkpoint mismatch")
    state = torch.load(path, map_location="cpu", weights_only=True)
    obj = Probe(kind, state["mean"].numpy(), state["sd"].numpy())
    obj.load_state_dict(state)
    return obj.eval()


def describe(fold):
    ids, _, y, drops = fold
    return dict(ids=len(set(ids)), trials=len(y), omissions=int(y.sum()), exclusions=drops)


def freeze(tables, out):
    out.mkdir(mode=0o700, exist_ok=False)
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    dev = {s: subset(tables, s) for s in ("train", "choice", "cal")}
    _, x, y, _ = dev["train"]
    _, v, truth, _ = dev["choice"]
    _, cx, cy, _ = dev["cal"]
    groups = [set(r[0]) for r in dev.values()]
    if [len(g) for g in groups] != [16, 4, 4] or len(set.union(*groups)) != 24:
        raise ValueError("development group integrity")
    info = dict(version=VERSION, data=[PACK, MAP, TABLES], seed=SEED, device="cpu",
                versions=[str(torch.__version__), np.__version__, scipy.__version__],
                script=checksum(Path(__file__)), link=checksum(Path(__file__).with_name("granada_link.py")),
                partition=hashlib.sha256(json.dumps(tables[0], sort_keys=True).encode()).hexdigest(),
                development={s: describe(f) for s, f in dev.items()},
                reference=[x.mean(0).tolist(), x.std(0).tolist()], prevalence=float(y.mean()), models={})
    models = {}
    for k in CANDIDATES:
        model, losses = fit_model(k, x, y)
        models[k] = model
        info["models"][k] = {"selection": metrics(truth, predict(model, v)), "loss": losses}
    auc = {k: m["selection"]["auroc"] for k, m in info["models"].items()}
    info["selected"] = next(k for k in CANDIDATES if auc[k] >= max(auc.values()) - .01)
    for k, model in models.items():
        calibrate(model, cx, cy)
        path = out / (k + ".pt")
        torch.save(model.state_dict(), path)
        digest = checksum(path)
        if not np.array_equal(predict(restore(out, k, digest), v), predict(model, v)):
            raise ValueError("reload failure")
        info["models"][k]["sha256"] = digest
    write(out / "lock.json", info)
    digest = checksum(out / "lock.json")
    (out / "lock.sha256").write_text(digest + "\n")
    return digest


def parity(model, x, out):
    import onnx
    import onnxruntime as ort
    path = out / "offline-behaviour.onnx"
    raw = x.astype(np.float32)
    torch.onnx.export(model, tensor(raw[:2]), str(path), input_names=["log_theta_alpha"],
                      output_names=["study_omission"], opset_version=17, dynamo=False,
                      dynamic_axes={"log_theta_alpha": {0: "batch"}, "study_omission": {0: "batch"}})
    onnx.checker.check_model(onnx.load(str(path)))
    session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    diffs = []
    for n in [1, 7, len(raw)]:
        observed = session.run(None, {"log_theta_alpha": raw[:n]})[0]
        reference = predict(model, raw[:n])
        if observed.shape != reference.shape:
            raise ValueError("wrong ONNX output")
        diffs.append(float(np.max(np.abs(observed-reference))))
    if not np.isfinite(diffs).all() or max(diffs) > 1e-5:
        raise ValueError("ONNX mismatch")
    spec = dict(version=VERSION, sha256=checksum(path), max_abs=max(diffs), opset=17,
                input="float32 [N,2] natural logs of the authors' theta_power then alpha_power",
                output="float32 [N] probability of a coded button omission on the selected task",
                restriction="Offline Granada subset only. No voltage, depth or clinical use.")
    write(out / "offline-behaviour.io.json", spec)
    return spec


def test(tables, out):
    lock = out / "lock.json"
    if checksum(lock) != (out / "lock.sha256").read_text().strip():
        raise ValueError("lock mismatch")
    info = json.loads(lock.read_text())
    if (info["script"] != checksum(Path(__file__)) or info["version"] != VERSION or
            info["link"] != checksum(Path(__file__).with_name("granada_link.py")) or
            info["data"] != [PACK, MAP, TABLES] or
            info["partition"] != hashlib.sha256(json.dumps(tables[0], sort_keys=True).encode()).hexdigest()):
        raise ValueError("frozen analysis changed")
    choice = info["selected"]
    models = {k: restore(out, k, m["sha256"]) for k, m in info["models"].items()}
    ar = dict(version=VERSION, selected=choice, operational="abstain", awake_paralysis=None,
              lock_sha256=checksum(lock), evaluations={})
    for label, motor in [("guarded", False), ("prior_press_allowed", True)]:
        fold = subset(tables, "test", motor)
        ids, x, y, _ = fold
        if len(set(ids)) != 8 or any(tables[0][i] != "test" for i in ids):
            raise ValueError("invalid holdout")
        result = {"sample": describe(fold), "models": {}}
        result["models"]["prevalence"] = metrics(y, np.full(len(y), info["prevalence"]))
        for k, model in models.items():
            p = predict(model, x)
            result["models"][k] = metrics(y, p)
            if k != choice:
                continue
            centre, sd = np.asarray(info["reference"])
            typical = np.all(np.abs((x-centre)/np.maximum(sd, 1e-7)) <= 4, axis=1)
            keep = typical & ((p < .35) | (p > .65))
            result["primary_model"] = uncertainty(ids, y, p, keep)
            result["outlier_count"] = int((~typical).sum())
            if not motor:
                ar["parity"] = parity(model, x, out)
        ar["evaluations"][label] = result
    write(out / "evaluation.json", ar)
    return ar


if __name__ == "__main__":
    os.umask(0o077)
    a = argparse.ArgumentParser(description=__doc__)
    a.add_argument("stage", choices=("fetch", "fit", "test"))
    a.add_argument("directory", type=Path)
    args = a.parse_args()
    folder = site(args.directory)
    output = folder / VERSION
    if args.stage == "fetch":
        download(folder)
    elif args.stage == "fit":
        print("Study lock", freeze(get_tables(folder), output))
    else:
        print(json.dumps(test(get_tables(folder), output), indent=2))
