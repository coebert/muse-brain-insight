"""Post hoc source-quality checks on Granada. No threshold, weight or model changes."""
from bisect import bisect_right
from collections import Counter
import csv
import json
from pathlib import Path
import argparse
import numpy as np

import behaviour as b
import granada_link as g
from statistics_nmb import exact


def flags(r, cue, following, uses):
    onset, latency = float(cue["sample"]), float(cue["response_time"])
    issues = []
    if float(r["theta_alpha_ratio"]) < float(r["cutoff_high_67"]):
        issues.append("below_67th")
    if 0 < latency < 150:
        issues.append("short_latency")
    if following is not None and following <= onset + (latency or 4000):
        issues.append("another_cue")
    if latency and sum(uses[t] for t in (onset + latency - 1, onset + latency, onset + latency + 1)) != 1:
        issues.append("nonunique_latency")
    return tuple(sorted(issues))


def quality(tables):
    assignment, paths, trials = tables
    all_rows, issues, by_pair = Counter(), Counter(), {}
    for k in sorted(assignment):
        with paths[k].open(encoding="utf-8-sig") as f:
            marks, _, refs = g.timeline(csv.DictReader(f, delimiter="\t"))
        cues = sorted(float(r["sample"]) for r in refs.values())
        # Check for a button assigned by a different cue in the full event table,
        # including trials missing from the published EEG feature subset.
        times = np.array([t for t, _ in marks])
        uses = Counter()
        for cue in refs.values():
            if cue["response_time"] == "n/a":
                continue
            on, rt = float(cue["sample"]), float(cue["response_time"])
            if rt > 4000:
                all_rows["late_all_events"] += 1
            if 0 < rt <= 4000:
                lo = int(times.searchsorted(on + rt - 1))
                hi = int(times.searchsorted(on + rt + 1, "right"))
                for t in times[lo:hi]:
                    uses[float(t)] += 1
        for r in trials[k]:
            cue = refs[int(r["trial_number"])]
            j = bisect_right(cues, float(cue["sample"]))
            reasons = flags(r, cue, cues[j] if j < len(cues) else None, uses)
            all_rows.update(reasons)
            key = k, *np.log([float(r["theta_power"]), float(r["alpha_power"])])
            if key in by_pair:
                raise ValueError("ambiguous trial")
            by_pair[key] = reasons
    clean = {}
    for split in ("train", "choice", "cal", "test"):
        ids, x, y, _ = g.subset(tables, split)
        reasons = [by_pair[(i, *v)] for i, v in zip(ids, x, strict=True)]
        issues.update(r for group in reasons for r in group)
        clean[split] = np.array([not r for r in reasons])
    return clean, dict(all_rows), dict(issues)


def inspect(directory):
    tables = g.get_tables(directory)
    out = directory / b.VERSION
    lock = out / "lock.json"
    result = json.loads((out / "evaluation.json").read_text())
    if not b.checksum(lock) == result["lock_sha256"] == (out / "lock.sha256").read_text().strip():
        raise ValueError("mismatched holdout run")
    info = json.loads(lock.read_text())
    if (info["link"] != b.checksum(Path(g.__file__)) or info["script"] != b.checksum(Path(b.__file__))
            or info["data"] != [g.PACK, g.MAP, g.TABLES]):
        raise ValueError("study implementation changed")
    model = b.restore(out, info["selected"], info["models"][info["selected"]]["sha256"])
    ids, x, y, _ = g.subset(tables, "test")
    p = b.predict(model, x)
    if b.metrics(y, p) != result["evaluations"]["guarded"]["models"][info["selected"]]:
        raise ValueError("original test did not reproduce")
    keep, source, screened = quality(tables)
    mask = keep["test"]
    negative = set(ids[y == 0])
    false = set(ids[(y == 0) & (p >= .5)])
    return dict(original_false_positive_people=len(false), original_negative_people=len(negative),
                false_person_exact95=exact(len(false), len(negative)), source_flags=source,
                guarded_flags=screened, excluded={k: int((~v).sum()) for k,v in keep.items()},
                stricter_test=b.metrics(y[mask], p[mask]), retained_ids=len(set(ids[mask])),
                label="post hoc, fixed original model and threshold, selected subset only")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory", type=Path)
    print(json.dumps(inspect(b.site(ap.parse_args().directory)), indent=2, allow_nan=False))
