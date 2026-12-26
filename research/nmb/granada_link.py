"""Granada v1 + authors' pre-stimulus table. No deep sedation or awareness labels."""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import shutil
from urllib.request import urlopen
import zipfile
import numpy as np

from auxiliary import checksum
from screen_granada import PublicMetadata, ARCHIVES

PACK = "78e0fcce396a51a8a9557d6e29bdf4a28e229808c018d8192e117f40dde6021d"
MAP = "f8da7c65f8e3cbbd8253c78f8d54ca62930838b0236fdfabca38852f3c7c09d7"
MEMBER = ("Processed_data_and_code/EEG/Unresponsiveness_LRP_ratio/"
          "R_trial_level_DROWSY_correct_incorrect_noresponse_theta_alpha_LME.csv")
# Content pins are for the aggregate of 32 event file digests ordered by the source keys.
TABLES = "2883b5e27194e93bf0a226b6f4a77c4f8ffd0d900e96a919e840fb3a9ca85df6"
CODES = {1: "S4", 2: "S8", 3: "S5", 4: "S10", 5: "S6", 6: "S9"}


def download(folder):
    """Only fixed public URLs. No uploads. Never execute scripts or deserialise pickles."""
    folder = Path(folder)
    info = "https://api.osf.io/v2/files/6b193fd4073c39a8968990b7/"
    with urlopen(info, timeout=30) as f:
        obj = json.load(f)["data"]
    if obj["attributes"]["extra"]["hashes"]["sha256"] != PACK:
        raise ValueError("OSF version mismatch")
    for local, url, digest in [
        ("granada.zip", obj["links"]["download"], PACK),
        ("crosswalk.m", "https://zenodo.org/records/21620509/files/BIDS_export_localization2026.m?download=1", MAP),
    ]:
        p = folder / local
        if not p.exists():
            part = folder / (local + ".part")
            with urlopen(url, timeout=90) as resp, part.open("wb") as out:
                shutil.copyfileobj(resp, out)
            if checksum(part) != digest:
                raise ValueError("bad source digest")
            part.replace(p)
        if checksum(p) != digest:
            raise ValueError("modified source")
    target = folder / "meta"
    target.mkdir(exist_ok=True)
    def events(name):
        with zipfile.ZipFile(PublicMetadata(name)) as z:
            for i in z.infolist():
                if not i.filename.endswith("_events.tsv") or "__MACOSX" in i.filename:
                    continue
                m = re.search(r"(?:^|/)sub-(\d+)_", i.filename)
                if not m or i.file_size > 2_000_000:
                    raise ValueError("unexpected event table")
                out = target / (str(int(m[1])) + ".tsv")
                if not out.exists() or zipfile.crc32(out.read_bytes()) != i.CRC:
                    out.write_bytes(z.read(i))
    with ThreadPoolExecutor(3) as pool:
        list(pool.map(events, ARCHIVES))


def partition(keys):
    if set(keys) != set(range(1, 33)):
        raise ValueError("incomplete Granada v1")
    ordered = sorted(keys, key=lambda n: hashlib.sha256(f"MG-granada-v1|{n}".encode()).digest())
    return dict(zip(ordered, ["train"]*16 + ["choice"]*4 + ["cal"]*4 + ["test"]*8, strict=True))


def get_tables(folder):
    pack, crosswalk = folder / "granada.zip", folder / "crosswalk.m"
    if checksum(pack) != PACK or checksum(crosswalk) != MAP:
        raise ValueError("unverified provenance")
    matches = re.findall(r"(?m)^\s*%\s*(\d+)\)\s*D(\d+)", crosswalk.read_text(errors="ignore"))
    ids = {int(author): int(bids) for bids, author in matches}
    if len(matches) != 32 or len(ids) != 32 or len(set(ids.values())) != 32:
        raise ValueError("ambiguous author mapping")
    parts = partition(ids.values())
    files = {k: folder / "meta" / f"{k}.tsv" for k in range(1, 33)}
    if hashlib.sha256("".join(checksum(p) for p in files.values()).encode()).hexdigest() != TABLES:
        raise ValueError("event tables changed")
    with zipfile.ZipFile(pack) as z:
        if z.namelist().count(MEMBER) != 1 or z.getinfo(MEMBER).file_size != 5070471:
            raise ValueError("unexpected feature table")
        trials = defaultdict(list)
        seen, unique = set(), set()
        for r in csv.DictReader(io.StringIO(z.read(MEMBER).decode("utf-8-sig"))):
            k = ids[int(r["subject_id"])]
            key = k, int(r["trial_number"])
            values = float(r["theta_power"]), float(r["alpha_power"])
            if key in seen or values in unique:
                raise ValueError("duplicate source or predictor pair")
            seen.add(key)
            unique.add(values)
            trials[k].append(r)
    if set(trials) != set(parts) or len(seen) != 21466:
        raise ValueError("cohort changed")
    return parts, files, trials


def timeline(events):
    marks, gaps, records = [], [], {}
    for row in events:
        t = float(row["sample"])
        onset = float(row["onset"])
        if not (math.isfinite(t) and math.isfinite(onset) and abs(t - 1000 * onset) <= 1.01):
            raise ValueError("invalid time base")
        val = re.sub(r"\s+", "", row["value"])
        if val in ("S32", "S64"):
            marks.append((t, val))
        elif val not in CODES.values():
            gaps.append(t)
        if row["trial"] != "n/a":
            n = int(row["trial"])
            if n in records:
                raise ValueError("ambiguous trial key")
            records[n] = row
    if len({m[0] for m in marks}) != len(marks):
        raise ValueError("overlapping button events")
    return sorted(marks), sorted(gaps), records


def reconcile(trials, events):
    """Link behavioural evidence. The public v1 codebook's S34 is never accepted as a valid S32."""
    marks, gaps, records = timeline(events)
    times = [m[0] for m in marks]
    last_cue = max(float(a["sample"]) for a in records.values())
    uses = Counter()
    staged = []
    dropped = Counter()
    for r in trials:
        w = records[int(r["trial_number"])]
        t, rt = float(w["sample"]), float(w["response_time"])
        y = int(r["responded"] == "0")
        if (r["block"] != w["block"] or r["stim"] != w["stimulus_code"] or
                CODES[int(r["stim"])] != re.sub(r"\s+", "", w["value"])):
            raise ValueError("stimulus mismatch")
        if y:
            if not (r["response_outcome"] == "noresponse" and r["RT"] == r["accuracy"] == "NaN"
                    and rt == 0 and w["accuracy"] == w["response_code"] == "n/a"):
                raise ValueError("omission mismatch")
        elif not (r["responded"] == "1" and r["accuracy"] == w["accuracy"] in ("0", "1")
                  and r["response_outcome"] == ("correct" if r["accuracy"] == "1" else "incorrect")
                  and float(r["RT"]) == rt and w["response_code"] in ("1", "2")):
            raise ValueError("button mismatch")
        stop = t + (4000 if y else rt + 1)
        if t < 2000 or bisect_right(gaps, stop) > bisect_left(gaps, t-2000):
            dropped["gap_or_other_event"] += 1
            continue
        motor = bisect_left(times, t) > bisect_left(times, t - 2000)
        lo, hi = bisect_left(times, t), bisect_right(times, stop)
        if y:
            if hi > lo or last_cue < stop:
                dropped["uncertain_omission"] += 1
                continue
            mark = None
        else:
            if (not 0 < rt <= 4000 or hi - lo != 1 or abs(times[lo] - (t + rt)) > 1
                    or marks[lo][1] != {"1": "S32", "2": "S64"}[w["response_code"]]):
                dropped["ambiguous_press"] += 1
                continue
            mark = times[lo]
            uses[mark] += 1
        # EEG predictors only. They are measured by the authors before the cue.
        x = np.log([float(r["theta_power"]), float(r["alpha_power"])])
        if not np.isfinite(x).all() or abs(x[0] - x[1] - float(r["log_theta_alpha"])) > 1e-6:
            raise ValueError("inconsistent EEG features")
        staged.append((mark, x, y, motor))
    clean = []
    for mark, x, y, motor in staged:
        if mark is not None and uses[mark] != 1:
            dropped["reused_press"] += 1
            continue
        clean.append((x, y, motor))
    return clean, dropped


def subset(tables, part, include_motor=False):
    parts, paths, rows = tables
    records = []
    counts = Counter()
    for k, split in sorted(parts.items()):
        if split != part:
            continue
        with paths[k].open(encoding="utf-8-sig") as f:
            valid, rejected = reconcile(rows[k], csv.DictReader(f, delimiter="\t"))
        counts.update(rejected)
        for x, y, motor in valid:
            if motor and not include_motor:
                counts["prior_motor"] += 1
            else:
                records.append((k, x, y))
    ids, X, y = zip(*records)
    return np.array(ids), np.stack(X), np.array(y), dict(counts)
