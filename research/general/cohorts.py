"""Pinned PhysioNet 1.0.0 cohort definitions. Only public study keys, never patient headers."""
from collections import defaultdict
import hashlib
import io
from pathlib import Path
import re
import time
from urllib.request import urlopen
import xlrd

PINS = {
    "sleep-edfx": "1bc88e19e2e921f7851d7cf61e31ceb8f6d670211ca546a323e9db5a77525edf",
    "eegmmidb": "7f5d16957d8ee7bce86cc7ccba0e5994f63f33781607eb3f838392d49311a208",
    "chbmit": "f1698efeb9fef887e55cedf6eda13386d9a888db663aec48b2aa194b7b753d2b",
}
STUDY = {"sleep":"sleep-edfx", "eyes":"eegmmidb", "ictal":"chbmit"}
LEADS = {
    "sleep": ("EEG FPZ-CZ", "EEG PZ-OZ"),
    "eyes": ("O1", "O2", "P3", "P4"),
    "ictal": ("FP1-F7","FP2-F8","F7-T7","F8-T8","F3-C3","F4-C4","C3-P3","C4-P4","P3-O1","P4-O2"),
}
RATE = {"eyes":160, "sleep":100, "ictal":256}
SECONDS = {"eyes":8, "sleep":30, "ictal":4}
CLASSES = {"eyes":["open","closed"], "sleep":["W","1","2","3+4","REM"], "ictal":["background","annotated ictal"]}
ORDER = ("fit","selection","calibration","test")
SEED = 2703


def sha(x):
    return hashlib.sha256(x).hexdigest()


def private(p):
    p = Path(p).expanduser().resolve()
    here = Path(__file__).resolve().parent
    if any((x / ".git").exists() or x == here for x in (p, *p.parents)):
        raise ValueError("choose an access-controlled directory outside version control")
    p.mkdir(mode=0o700, parents=True, exist_ok=True)
    return p


def retrieve(db, name, expected, cache=None):
    if db not in PINS or not re.fullmatch(r"[\w/.+\-]+", name) or ".." in name or name.startswith("/"):
        raise ValueError("unexpected URL")
    if cache is not None and cache.is_file():
        data = cache.read_bytes()
        if sha(data) != expected:
            raise ValueError("stale cache")
        return data
    for trial in range(4):
        try:
            with urlopen(f"https://physionet.org/files/{db}/1.0.0/{name}",timeout=75) as f:
                if f.status != 200:
                    raise OSError("partial download")
                data = f.read(220_000_001)
            if len(data) > 220_000_000 or sha(data) != expected:
                raise OSError("release checksum or size")
            if cache is not None:
                cache.write_bytes(data)
            return data
        except (OSError, EOFError) as exc:
            if trial == 3:
                raise RuntimeError("failed to verify public file " + name) from exc
            time.sleep(2**trial)


def indexes(root):
    out = {}
    for db, expected in PINS.items():
        lines = retrieve(db, "SHA256SUMS.txt", expected, root/(db+".txt")).decode().splitlines()
        rows = [r.split(maxsplit=1) for r in lines]
        index = {path:d for d,path in rows}
        if len(index) != len(rows) or not all(re.fullmatch("[0-9a-f]{64}",d) for d in index.values()):
            raise ValueError("invalid release index")
        out[db] = index
    return out


def allocate(ids, counts, family):
    if len(set(ids)) != len(ids) or sum(counts) != len(ids):
        raise ValueError("participant inventory changed")
    keys = sorted(ids,key=lambda s: sha(f"general-03|{family}|{s}".encode()))
    values = [k for k,n in zip(ORDER, counts, strict=True) for _ in range(n)]
    return dict(zip(keys,values,strict=True))


def seizure_times(raw, summary, name):
    # Strict subset of WFDB used in this release. Initial time-resolution control and SKIP.
    preamble = b"\x00X\x17\xfc## time resolution: 256\x00\x00\xec\xff\xff\xff\xff\x01\x00"
    if (raw[:36] != preamble or raw[-2:] != b"\0\0" or len(raw) < 54 or (len(raw)-38)%16):
        raise ValueError("unsupported seizure annotations")
    cursor, times = 0, []
    for i in range(36, len(raw)-2, 8):
        if raw[i:i+2] != b"\x00\xec" or raw[i+6:i+8] != (b"\0\x84" if len(times)%2 else b"\0\x80"):
            raise ValueError("unrecognised onset or offset")
        cursor += 65536*int.from_bytes(raw[i+2:i+4],"little")+int.from_bytes(raw[i+4:i+6],"little")
        if cursor%256 or (times and cursor//256 <= times[-1]):
            raise ValueError("unresolved event time")
        times.append(cursor//256)
    if summary.count(name) != 1:
        raise ValueError("unmatched clinical file")
    chunk = summary.split(name)[1].split("File Name",1)[0]
    text = re.findall(r"Seizure.*?(?:Start|End) Time:\s*(\d+)", chunk)
    if list(map(int,text)) != times:
        raise ValueError("annotation disagreement")
    return list(zip(times[::2],times[1::2],strict=True))


def plans(root, index):
    work = []
    def add(task, key, group, path, **metadata):
        d = index[STUDY[task]][path]
        work.append(dict(task=task, person=f"{task}/{key}", split=group, path=path, digest=d, **metadata))

    eyes = allocate(range(1,110), (65,12,12,20), "eyes")
    for i, group in eyes.items():
        for run in (1,2):
            add("eyes", i, group, f"S{i:03d}/S{i:03d}R{run:02d}.edf", target=run-1, age=None)

    db = "sleep-edfx"
    for cohort in ("SC","ST"):
        folder = {"SC":"sleep-cassette/", "ST":"sleep-telemetry/"}[cohort]
        paths = defaultdict(list)
        for name in sorted(index[db]):
            if name.startswith(folder) and name.endswith("-PSG.edf"):
                short = Path(name).name
                paths[int(short[3:5])].append(name)
        source = cohort+"-subjects.xls"
        sheet = xlrd.open_workbook(file_contents=retrieve(db,source,index[db][source],root/source)).sheet_by_index(0)
        if cohort == "SC":
            splits = allocate(list(paths), (48,8,8,14), "SC")
        else:
            if len(paths) != 22:
                raise ValueError("telemetry inventory")
            picks = sorted(paths, key=lambda i:sha(f"general-03|ST|{i}".encode()))[:12]
            splits = {i:"transfer" for i in picks}  # neither night from the other ten subjects
        for i, group in splits.items():
            path = paths[i][0]
            night = int(Path(path).name[5])
            hyp, = [h for h in index[db] if h.startswith(path[:-9]) and h.endswith("-Hypnogram.edf")]
            rows = [r for r in range(1 if cohort=="SC" else 2, sheet.nrows) if sheet.cell_value(r,0)==i]
            if cohort == "SC":
                row, = [r for r in rows if sheet.cell_value(r,1)==night]
                age, exposure = sheet.cell_value(row,2), "cassette"
            else:
                row, = rows
                age = sheet.cell_value(row,1)
                sessions = {int(sheet.cell_value(row,3)):"placebo", int(sheet.cell_value(row,5)):"temazepam"}
                if len(sessions)!=2:
                    raise ValueError("ambiguous protocol")
                exposure = sessions[night]
            add("sleep", cohort+str(i),group,path,hyp=hyp,age=age,protocol=exposure)

    db = "chbmit"
    files = root/"audit"
    files.mkdir(exist_ok=True)
    def read(path):
        return retrieve(db,path,index[db][path],files/path.replace("/","_"))
    ordered = read("RECORDS").decode().split()
    marked = set(read("RECORDS-WITH-SEIZURES").decode().split())
    age_table = read("SUBJECT-INFO").decode().splitlines()[1:]
    age = {a[0].lower():float(a[-1]) for line in age_table if len(a:=line.split())==3}
    for i in range(1,25):
        if i == 21:  # same individual as chb01
            continue
        group = "fit" if i<=12 else "selection" if i<=15 else "calibration" if i<=18 else "test"
        key = f"chb{i:02d}"
        summary = read(key+"/"+key+"-summary.txt").decode("latin1")
        names = [n for n in ordered if n.startswith(key+"/")]
        for path in [n for n in names if n in marked][:2]+[n for n in names if n not in marked][:1]:
            name = Path(path).name
            if path in marked:
                events = seizure_times(read(path+".seizures"),summary,name)
            else:
                if i == 24 and name not in summary:  # missing negative-file documentation
                    continue
                chunk = summary.split(name)[1].split("File Name",1)[0]
                if path+".seizures" in index[db] or not re.search(r"Number of Seizures in File:\s*0\b",chunk):
                    raise ValueError("ambiguous background")
                events = []
            add("ictal", key,group,path,events=events,age=age.get(key))
    if len({r["digest"] for r in work}) != len(work) or len(work)!=376:
        raise ValueError("duplicate source or changed cohort")
    return work
