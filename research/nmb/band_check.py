"""Frequency sensitivity of held-out morphology scores. No clinical or paralysis simulation."""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.special import expit

import auxiliary as aux
from statistics_nmb import summary


def attenuate(x, floor):
    """Reflected padding. Scale amplitudes at 30–42 Hz with 2 Hz raised-cosine shoulders."""
    if not 0 <= floor <= 1:
        raise ValueError("invalid band fraction")
    pad = 500
    y = np.pad(x, ((0,0), (pad,pad)), mode="reflect")
    z = np.fft.rfft(y, axis=1)
    f = np.fft.rfftfreq(y.shape[1], 1 / 250)
    shoulder = np.clip(np.maximum(30-f, f-42)/2, 0, 1)
    gain = floor + (1-floor)*(.5-.5*np.cos(np.pi*shoulder))
    return np.fft.irfft(z * gain, n=y.shape[1], axis=1)[:,pad:-pad]


def score(fold, x):
    scale = np.asarray(fold["sd"])
    values = (aux.morphology(x)[:len(scale)] - fold["mean"]) / scale
    b = np.asarray(fold["beta"])
    return float(expit(b[0]+values @ b[1:]))


def audit(folder):
    out = folder / aux.VERSION
    d = json.loads((out / "quality.json").read_text())
    groups, inventory = aux.surgical(folder)
    if (inventory != d["inventory"] or d["version"] != aux.VERSION or
            d["code"] != aux.checksum(Path(aux.__file__))):
        raise ValueError("changed source or model code")
    result = {}
    for width in (1, 2):
        path = out / f"{aux.VERSION}-morph-{width}.json"
        original = d["morphology"][str(width)]
        if aux.checksum(path) != original["checkpoint"]:
            raise ValueError("model mismatch")
        models = json.loads(path.read_text())["folds"]
        y, reference, dropouts = [], [], 0
        altered = {"half_amplitude":[], "zero_amplitude":[], "uniform_half_gain":[]}
        for k, fold in zip(sorted(groups), models, strict=True):
            for label, _, _, x in groups[k]:
                y.append(label)
                reference.append(score(fold, x))
                for name, signal in (("half_amplitude", attenuate(x,.5)), ("zero_amplitude",attenuate(x,0)),
                                     ("uniform_half_gain", .5 * x)):
                    altered[name].append(score(fold, signal))
                try:
                    score(fold, x[:1])
                except ValueError:
                    dropouts += 1
        y, ref = np.asarray(y), np.asarray(reference)
        stats = summary(y, ref)
        if (stats["cm"] != original["cm"] or not np.isclose(stats["brier"],original["brier"],atol=1e-12,rtol=0)
                or dropouts != len(y)):
            raise ValueError("failed original prediction or missing channel check")
        measurement = dict(missing_lead_rejections=dropouts, epochs=len(y))
        for name, values in altered.items():
            p = np.asarray(values)
            if not np.isfinite(p).all():
                raise ValueError("invalid score")
            delta = p - ref
            if name == "uniform_half_gain" and np.max(abs(delta)) > 1e-8:
                raise ValueError("gain invariance failed")
            measurement[name] = dict(absolute_max=float(np.max(abs(delta))),
                                     absolute_median=float(np.median(abs(delta))),
                                     threshold_crossings=int(np.sum((p>=.5) != (ref>=.5))),
                                     new_baseline_flags=int(np.sum((y==0)&(p>=.5)&(ref<.5))),
                                     baseline_max_increase=float(delta[y==0].max()))
        result[str(width)] = measurement
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    print(json.dumps(audit(aux.site(p.parse_args().directory)), indent=2, allow_nan=False))
