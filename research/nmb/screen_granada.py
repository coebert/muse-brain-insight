"""Count event and timing consistency in Granada v1. No waveform decoding or model I/O."""
import argparse
import csv
import hashlib
import io
import json
import math
import re
import zipfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

# Zenodo 21620509, Alameda et al., v1. Provider checksums identify the archive version.
ARCHIVES = {
    "Subjects_1_to_5.zip": (8002038256, "43e38b16db983c7d2050b71d95ec05ad"),
    "Subjects_6_to_10.zip": (8732225303, "99cb20c74fad02919f5bac38891f40dd"),
    "Subjects_11_to_15.zip": (8366612163, "0002a5da9583b77730d4401248ebe8f7"),
    "Subjects_16_to_20.zip": (7735573640, "8d39d7b07f9dd08de162a1d011d3b448"),
    "Subjects_21_to_25.zip": (7985840259, "0cc1ccbbdae2a07c9c9a55dd94117626"),
    "Subjects_26_to_29.zip": (6285864429, "239e85672df46be67b1cbb30b5cb6cfa"),
    "Subjects_30_to_32.zip": (4271325408, "20535d5c21c7d1fa23b4eb3e08d1adf4"),
}


def tally(text, hz=1000.0):
    if not math.isfinite(hz) or hz <= 0:
        raise ValueError("invalid sample frequency")
    table = csv.DictReader(io.StringIO(text), delimiter="\t")
    required = {"value", "sample", "onset", "response_time", "response_code", "accuracy"}
    if not required.issubset(table.fieldnames or ()):
        raise ValueError("missing event fields")
    rows = list(table)
    if not rows:
        raise ValueError("empty event table")
    counts = Counter(tables=1, events=len(rows))
    marks = Counter()
    for row in rows:
        key = re.sub(r"\s+", "", row["value"])
        sample, sec = float(row["sample"]), float(row["onset"])
        if not all(math.isfinite(x) for x in (sample, sec)):
            raise ValueError("non-finite event time")
        if abs(sample - sec * hz) > 1.01:
            counts["time_discrepancies"] += 1
        if key in {"S32", "S34", "S64"}:
            counts[key] += 1
            marks[key, round(sample)] += 1
        elif key.lower() in {"boundary", "bufferoverflow"}:
            counts["interruptions"] += 1
    for row in rows:
        rt = row["response_time"]
        if rt == "n/a":
            continue
        ms = float(rt)
        if ms == 0:
            counts["no_recorded_response"] += 1
            continue
        if not 0 < ms <= 4000 or row["response_code"] not in ("1", "2"):
            counts["unresolved"] += 1
            continue
        counts["latencies"] += 1
        response = round(float(row["sample"]) + ms * hz / 1000)
        side = row["response_code"]
        counts["left" if side == "1" else "right"] += 1
        for code in (("S32", "S34") if side == "1" else ("S64",)):
            if any(marks[code, response + d] for d in (-1, 0, 1)):
                counts["near_" + code] += 1
    return counts


def screen(archive):
    """Read BIDS event tables only. No training labels or participant rows leave this function."""
    with zipfile.ZipFile(archive) as z:
        entries = [i for i in z.infolist() if not i.is_dir() and "__MACOSX" not in i.filename]
        tables = [i for i in entries if i.filename.endswith("_events.tsv")]
        names = {i.filename for i in entries}
        if not tables or len(names) != len(entries):
            raise ValueError("missing event tables or repeated file paths")
        total = Counter()
        for member in tables:
            stem = member.filename.removesuffix("_events.tsv")
            if not all(stem + ext in names for ext in ("_eeg.set", "_eeg.fdt", "_eeg.json")):
                raise ValueError("incomplete EEG and event pair")
            sidecar = z.getinfo(stem + "_eeg.json")
            if member.file_size > 2_000_000 or sidecar.file_size > 100_000:
                raise ValueError("unexpected metadata size")
            hz = float(json.loads(z.read(sidecar))["SamplingFrequency"])
            if hz != 1000:
                raise ValueError("unexpected sample rate")
            total.update(tally(z.read(member).decode("utf-8-sig"), hz))
        return total


class PublicMetadata:
    """Seekable range reader for the pinned public release. Never download a whole fallback ZIP."""
    def __init__(self, name):
        self.url = "https://zenodo.org/api/records/21620509/files/" + name + "/content"
        self.size = ARCHIVES[name][0]
        self.pos = self.start = 0
        self.data = b""

    def tell(self):
        return self.pos

    def seekable(self):
        return True

    def seek(self, offset, whence=0):
        self.pos = (0, self.pos, self.size)[whence] + offset
        if not 0 <= self.pos <= self.size:
            raise ValueError("invalid archive offset")
        return self.pos

    def read(self, n=-1):
        n = min(n, self.size - self.pos) if n >= 0 else self.size - self.pos
        if n > 2_000_000:
            raise ValueError("not a metadata read")
        if not n:
            return b""
        if self.pos < self.start or self.pos + n > self.start + len(self.data):
            start = min(self.pos, self.size - 131072)
            end = min(self.size, max(self.pos + n, start + 65536)) - 1
            if start == self.size - 131072:
                end = self.size - 1
            req = Request(self.url, headers={"Range": f"bytes={start}-{end}"})
            for attempt in range(2):
                try:
                    with urlopen(req, timeout=30) as response:
                        span = f"bytes {start}-{end}/{self.size}"
                        if response.status != 206 or response.headers.get("Content-Range") != span:
                            raise ValueError("server did not honour the expected range")
                        data = response.read(end - start + 2)
                        if len(data) != end - start + 1:
                            raise OSError("short or excess range")
                    break
                except OSError:
                    if attempt:
                        raise
            self.data, self.start = data, start
        offset = self.pos - self.start
        self.pos += n
        return self.data[offset:offset + n]


def screen_public(name):
    return screen(PublicMetadata(name))


def audit(directory=None):
    total = Counter()
    if directory is None:
        with ThreadPoolExecutor(3) as pool:
            for counts in pool.map(screen_public, ARCHIVES):
                total.update(counts)
    else:
        for name, (size, checksum) in ARCHIVES.items():
            path = directory / name
            if not path.is_file() or path.stat().st_size != size:
                raise ValueError("missing or truncated Granada v1 archive")
            with path.open("rb") as fp:
                if hashlib.file_digest(fp, "md5").hexdigest() != checksum:
                    raise ValueError("source checksum mismatch")
                fp.seek(0)
                total.update(screen(fp))
    if total["tables"] != 32:
        raise ValueError("unexpected event table count")
    for field in ("time_discrepancies", "S32", "S34", "S64", "near_S32", "near_S34", "near_S64"):
        total.setdefault(field, 0)
    return {"source": "10.5281/zenodo.21620509", "training_eligible": False,
            "checks": "member CRC and size" if directory is None else "whole ZIP MD5 and member CRC",
            "status": "manual_review_required", "counts": dict(total)}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--directory", type=Path, help="private directory with seven original ZIPs")
    group.add_argument("--public-events", action="store_true", help="probe public ZIP ranges in memory")
    print(json.dumps(audit(p.parse_args().directory), indent=2, sort_keys=True))
