"""Signal-only transfer diagnostics. No label of responsiveness or NMBA exposure."""
import argparse
from collections import Counter, defaultdict
import io
import json
import os
import re
import zipfile
import numpy as np
from scipy.io import loadmat
from scipy.signal import welch
from auxiliary import site
from pathlib import Path
from urllib.request import Request,urlopen
from concurrent.futures import ThreadPoolExecutor
import hashlib

PIN = "a8638caa0db9fade8ac1ba502b2fa0e7de2d0460a017120da8faf0bf7f9dc204"
URL = "https://zenodo.org/api/records/4245091/files/Farnes_et_al_PLOS_ONE_Dryad.zip/content"
START, END = 672363843, 933721800
def store_tail(folder):
    folder.mkdir(mode=0o700, exist_ok=True)
    def download(start):
        stop = min(start + 8388608, END)
        path = folder / str(start)
        if path.exists() and path.stat().st_size == stop - start:
            return
        for i in range(3):
            try:
                req = Request(URL, headers={"Range": f"bytes={start}-{stop-1}"})
                with urlopen(req, timeout=48) as f:
                    if f.status != 206 or f.headers.get("Content-Range") != f"bytes {start}-{stop-1}/{END}":
                        raise ValueError("invalid archive range")
                    data = f.read(stop-start+1)
                    if len(data) != stop - start:
                        raise OSError("truncated")
                    path.write_bytes(data)
                    return
            except OSError:
                if i == 2:
                    raise
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(download, range(START, END, 8388608)))


def tail(folder):
    return b"".join((folder / str(start)).read_bytes() for start in range(START, END, 8388608))


def check(folder):
    raw = tail(folder)
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("the public archive segment changed")
    signals = {}
    groups = defaultdict(list)
    seen = set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        pairs = [i for i in z.infolist() if i.filename.endswith(".set") and "/spontaneous/" in i.filename]
        if len(pairs) != 40 or len(set(i.filename for i in pairs)) != 40:
            raise ValueError("incomplete spontaneous archive")
        for member in pairs:
            base = member.filename.split("/")[-1]
            found = re.fullmatch(r"(\d+)_\d{8}_(\d{4})(.*?)_afterICA\.set", base)
            if not found:
                raise ValueError("unmapped protocol label")
            pid, session, tag = found.groups()
            eyes = {"eyesopen": "open", "eyesclosed": "closed",
                    "closedeyes": "closed"}.get(tag.lower().replace("_", ""))
            groups[pid].append((int(session), eyes, member.filename))
        if len(groups) != 10 or any(len(set(s[0] for s in rows)) != 4 for rows in groups.values()):
            raise ValueError("participant grouping")
        counts = Counter(groups=len(groups))
        for pid, rows in groups.items():
            ordered = sorted(rows)
            if any({e for _,e,_ in pair} != {"open", "closed"} for pair in (ordered[:2], ordered[2:])):
                counts["unresolved_eye_label"] += 1
                continue
            for j, (_, eyes, member) in enumerate(ordered):
                info = loadmat(io.BytesIO(z.read(member)), variable_names=["EEG"],
                               struct_as_record=False, squeeze_me=True)["EEG"]
                payload = member[:-4] + ".fdt"
                if (info.nbchan != 62 or info.pnts != 2000 or info.srate != 250 or
                        str(info.data) != payload.split("/")[-1] or np.size(info.subject)):
                    raise ValueError("header or source identity")
                labels = [str(c.labels).upper() for c in info.chanlocs]
                if len(set(labels)) != 62:
                    raise ValueError("duplicate channels")
                data = z.read(payload)
                digest = hashlib.sha256(data).hexdigest()
                if digest in seen:
                    raise ValueError("duplicate signal")
                seen.add(digest)
                x = np.frombuffer(data, dtype="<f4").reshape(int(info.trials), 2000, 62)
                if not np.isfinite(x).all():
                    raise ValueError("non-finite samples")
                y = np.stack([x[:,:,labels.index(a)] - x[:,:,labels.index(b)]
                              for a,b in (("FP1","F7"), ("FP2","F8"))], axis=1)
                if np.any(y.std(axis=-1) == 0):
                    raise ValueError("flat channel")
                f, p = welch(y.astype(float), 250, nperseg=500)
                def logpower(a, b):
                    return np.log(np.maximum(1e-16, p[:, :, (f>=a) & (f<b)].sum(-1)))
                signals[pid, j // 2, eyes] = [np.median((logpower(8,13)-logpower(.5,4)).mean(1)),
                                               np.median((logpower(30,42)-logpower(.5,15)).mean(1))]
                counts["epochs"] += info.trials
                counts["files"] += 1
    out = dict(counts)
    out["participants_retained"] = len(signals) // 4
    for eye in ("open", "closed"):
        change = [np.subtract(signals[p,1,eye], signals[p,0,eye]) for p in groups if (p,0,eye) in signals]
        if len(change) < 2:
            raise ValueError("insufficient paired data")
        out[eye] = {"median_log_alpha_delta_change": float(np.median(np.asarray(change)[:,0])),
                    "median_log_high_low_change": float(np.median(np.asarray(change)[:,1]))}
    return out


if __name__ == "__main__":
    os.umask(0o077)
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    ap.add_argument("--fetch", action="store_true")
    args = ap.parse_args()
    folder = site(args.directory) / "ktail"
    if args.fetch:
        store_tail(folder)
    print(json.dumps(check(folder), indent=2))
