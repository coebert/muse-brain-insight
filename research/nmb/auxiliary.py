"""Isolated, aggregate-only screening of the 2026-12 public additions.

Run from the branch with a private directory OUTSIDE the repository.
Study keys, signals, scores and fitted weights never enter the public interface.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
from urllib.request import urlopen

import numpy as np
from scipy.io import loadmat
from scipy.special import expit
from scipy.signal import welch

from statistics_nmb import paired_ci, fit_lr, exact

VERSION = "aux-02"
SOURCES = {
    "doorn": (29859185, r"(?:Awake|Anes)\d+\.mat", "c005188f7eda7c9eb1cfe5d5e180d084683f9d53bdbac92af065d5c3f8f2b153"),
    "su": (3851385, r"sEEG\.mat", "960bc0d1d1b4a949e254e7300e5302b320987ccb05f7ac6fd5eb339cca2dc5d2"),
    "dry": (5537338, r"myogenic_dry_dataset_\d+\.mat", "539f488c452b595fdb84a6f8e0f1ed9cf659df8aeab65011c12d73ec9d5ff9bf"),
    "wet": (5537326, r"myogenic_wet_dataset_\d+\.mat", "fe875d9e76940c7d770511045c3f95f382e2dbf2c2dc32d19a106c84b6e6d26a"),
}


def checksum(path, method="sha256"):
    with path.open("rb") as fp:
        return hashlib.file_digest(fp, method).hexdigest()


def manifest(name, entries):
    _, pattern, expected = SOURCES[name]
    rows = sorted((int(x["id"]), x["name"], int(x["size"]), x["computed_md5"])
                  for x in entries if re.fullmatch(pattern, x["name"]))
    if hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest() != expected:
        raise ValueError("unexpected public manifest")
    return rows


def site(directory):
    directory = directory.expanduser().resolve()
    root = Path(__file__).resolve().parent
    if any(directory.is_relative_to(x) for x in (root, *(d for d in root.parents if (d / ".git").exists()))):
        raise ValueError("private working directory must be outside the repository")
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


def prepare(directory):
    folder = directory / "source"
    folder.mkdir(exist_ok=True, mode=0o700)
    index = {}
    for name, (record, _, _) in SOURCES.items():
        with urlopen(f"https://api.figshare.com/v2/articles/{record}/versions/1", timeout=45) as f:
            index[name] = json.load(f)["files"]
        entries = manifest(name, index[name])

        def one(row):
            key, _, size, md5 = row
            final = folder / str(key)
            if not final.exists():
                with tempfile.NamedTemporaryFile(dir=folder, delete=False) as fp:
                    part = Path(fp.name)
                    try:
                        with urlopen(f"https://ndownloader.figshare.com/files/{key}", timeout=90) as data:
                            shutil.copyfileobj(data, fp)
                        fp.flush()
                        if part.stat().st_size != size or checksum(part, "md5") != md5:
                            raise ValueError("incomplete download")
                        part.replace(final)
                    finally:
                        part.unlink(missing_ok=True)
            if final.stat().st_size != size or checksum(final, "md5") != md5:
                raise ValueError("invalid cache")

        with ThreadPoolExecutor(3) as pool:
            list(pool.map(one, entries))
    (directory / "figindex.json").write_text(json.dumps(index))


def inventory(directory, name):
    index = json.loads((directory / "figindex.json").read_text())
    for key, filename, nbytes, md5 in manifest(name, index[name]):
        path = directory / "source" / str(key)
        if path.stat().st_size != nbytes or checksum(path, "md5") != md5:
            raise ValueError("missing or modified source")
        yield filename, path


def key_for(name, embedded):
    container = re.fullmatch(r"(Awake|Anes)([0-9]+)\.mat", name)
    source = re.fullmatch(r"(AWAKE|ANES)([0-9]+)\.edf", embedded)
    if not container or not source or int(container[2]) != int(source[2]):
        raise ValueError("unresolvable participant key")
    code = container[1].upper()
    return int(container[2]), int(code == "ANES"), code == source[1]


def checked_groups(rows):
    groups = defaultdict(list)
    for row in rows:
        key, y, agrees = key_for(*row[:2])
        groups[key].append((y, agrees, *row[2:]))
    accepted = {}
    for key, pair in groups.items():
        if len(pair) != 2 or {p[0] for p in pair} != {0, 1} or not all(p[1] for p in pair):
            continue
        if pair[0][2] != pair[1][2]:
            continue
        accepted[key] = sorted(pair, key=lambda p: p[0])
    return accepted, len(groups) - len(accepted)


def surgical(directory):
    rows, hashes = [], set()
    for label, path in inventory(directory, "doorn"):
        data = loadmat(path, squeeze_me=True, struct_as_record=False,
                       variable_names=["EEGstruct"])["EEGstruct"]
        epochs = data.EEGepochs
        epochs = list(epochs) if epochs.dtype == object else [epochs]
        leads = tuple(map(str, data.leads))
        if data.fs != 250 or len(set(leads)) != 10 or not epochs:
            raise ValueError("invalid montage, rate or epoch count")
        positions = [leads.index(ch) for ch in ("C3-P3", "C4-P4")]
        for epoch in epochs:
            if epoch.shape != (10, 12500) or not np.isfinite(epoch).all():
                raise ValueError("bad surgical epoch")
            digest = hashlib.sha256(epoch[positions].astype("<f8").tobytes()).hexdigest()
            if digest in hashes:
                raise ValueError("duplicate epoch")
            hashes.add(digest)
        rows.append((label, str(data.filename), leads, epochs[0][positions].copy()))
    groups, excluded = checked_groups(rows)
    if (len(groups), excluded) != (9, 1):
        raise ValueError("source grouping changed")
    return groups, dict(files=len(rows), epochs=len(hashes), accepted_keys=len(groups),
                        excluded_keys=excluded, layouts=len({r[2] for r in rows}))


def morphology(x):
    x = np.asarray(x, dtype=float)
    if x.shape != (2, 12500) or not np.isfinite(x).all() or np.any(np.std(x, axis=-1) <= 0):
        raise ValueError("invalid epoch")
    span = np.ptp(x.reshape(2, 100, 125), axis=2)
    lo, hi = np.quantile(span, [.1, .9], axis=1)
    if np.any(lo <= 0):
        raise ValueError("unresolved flat segments")
    return np.array([np.log(hi / lo).mean(), (span < .2 * hi[:, None]).mean()])


def suppression_cv(groups, output):
    """One pair per group. Models are study-specific, uncalibrated and non-operational."""
    folds = [(i, [k for k in sorted(groups) if k != i]) for i in sorted(groups)]
    if len(folds) < 3:
        raise ValueError("too few pairs")
    data = {k: np.stack([morphology(x) for _, _, _, x in pair]) for k, pair in groups.items()}
    result = {}
    for width in (1, 2):
        y, p, ids, models = [], [], [], []
        for fold, (hold, train) in enumerate(folds):
            if hold in train:
                raise ValueError("group overlap")
            x = np.concatenate([data[k][:, :width] for k in train])
            mean, sd = x.mean(0), np.maximum(x.std(0), 1e-6)
            coef = fit_lr((x - mean) / sd, np.tile([0, 1], len(train)), penalty=2.)
            pred = expit(coef[0] + ((data[hold][:, :width] - mean) / sd) @ coef[1:])
            models.append(dict(mean=mean.tolist(), sd=sd.tolist(), beta=coef.tolist()))
            y.extend([0, 1])
            ids.extend([fold, fold])
            p.extend(pred)
        by_pair = np.asarray(p).reshape(-1, 2)
        right = int((by_pair[:, 1] > by_pair[:, 0]).sum())
        score = paired_ci(y, p, ids)
        score.update(pairs_ordered=right, paired_interval=exact(right, len(folds)),
                     specificity_interval=exact(int((by_pair[:, 0] < .5).sum()), len(folds)),
                     sensitivity_interval=exact(int((by_pair[:, 1] >= .5).sum()), len(folds)))
        checkpoint = output / f"{VERSION}-morph-{width}.json"
        checkpoint.write_text(json.dumps(dict(schema=VERSION, folds=models, target="selected EEG morphology",
                                               offline_only=True), sort_keys=True, allow_nan=False))
        score["checkpoint"] = checksum(checkpoint)
        result[str(width)] = score
    return result


def audit_su(directory):
    _, path = next(inventory(directory, "su"))
    recordings = loadmat(path, squeeze_me=True, variable_names=["sEEG"])["sEEG"]
    if len(recordings) != 20:
        raise ValueError("unexpected source size")
    seen = set()
    n = 0
    for a in recordings:
        if a.ndim != 2 or a.shape[1] != 3 or not np.isfinite(a).all():
            raise ValueError("bad signal array")
        if np.max(np.abs(np.diff(a[:, 0]) - .01)) > 1e-7:
            raise ValueError("irregular stored clock")
        seen.add(hashlib.sha256(a[:, 2].tobytes()).hexdigest())
        n += len(a)
    return dict(records=len(recordings), distinct_third_columns=len(seen), samples=n,
                increment=.01, unit_confirmed=False, response_eligible=False)


def jaw(directory, kind):
    # Cued task without verified contraction times or independent EMG.
    # Measure how often the within-file high-frequency proxy varies vs low-band features.
    contrasts = []
    signatures = set()
    rates = set()
    total = 0
    for _, path in inventory(directory, kind):
        eeg = loadmat(path, squeeze_me=True, struct_as_record=False, variable_names=["EEG"])["EEG"]
        raw = np.asarray(eeg.data)
        if (np.size(eeg.subject) or np.size(eeg.event) or not np.isfinite(raw).all()
                or eeg.srate != 1024 or raw.shape[0] != {"dry": 97, "wet": 128}[kind]):
            raise ValueError("unexpected identity field, event or acquisition")
        signatures.add(hashlib.sha256(raw.tobytes()).hexdigest())
        rates.add(int(eeg.srate))
        total += raw.shape[1]
        n = raw.shape[1] // 2048
        epochs = raw[:, :n*2048].reshape(len(raw), n, 2048)
        f, psd = welch(epochs, fs=1024, nperseg=2048)
        def band(a, b):
            return np.log(np.maximum(1e-20, psd[:, :, (f >= a) & (f < b)].sum(-1))).mean(0)
        hi = band(30, 42)
        ratio = band(8, 13) - band(.5, 4)
        order = np.argsort(hi)
        q = max(1, n // 4)
        change = lambda x: np.median(x[order[-q:]]) - np.median(x[order[:q]])
        contrasts.append([10 / np.log(10) * change(hi), change(ratio)])
    if len(signatures) != len(contrasts):
        raise ValueError("duplicate recordings")
    return dict(recordings=len(contrasts), samples=total, event_markers=0, validated_emg=False,
                median_proxy_difference_db=float(np.median(np.asarray(contrasts)[:, 0])),
                median_abs_log_alpha_delta_difference=float(np.median(np.abs(np.asarray(contrasts)[:, 1]))))


def run(directory, output):
    output.mkdir(mode=0o700, exist_ok=False)
    groups, evidence = surgical(directory)
    result = dict(version=VERSION, inventory=evidence, morphology=suppression_cv(groups, output),
                  su=audit_su(directory), jaw={k: jaw(directory, k) for k in ("dry", "wet")},
                  source_digests={k: v[2] for k, v in SOURCES.items()},
                  code=checksum(Path(__file__)), awake_paralysis={"eligible": 0, "error_rate": None},
                  operational_decision="abstain")
    (output / "quality.json").write_text(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--fetch", action="store_true", help="retrieve the pinned public Figshare sources")
    args = parser.parse_args()
    folder = site(args.directory)
    if args.fetch:
        prepare(folder)
    print(json.dumps(run(folder, folder / VERSION), indent=2))
