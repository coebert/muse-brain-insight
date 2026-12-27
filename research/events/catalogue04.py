"""Audit the older NMT record catalogue without extracting any EDF member."""
from collections import Counter
from csv import DictReader
from io import StringIO
from pathlib import Path
from urllib.request import Request,urlopen
from zipfile import ZipFile
from routine04 import Blocks,SIZE,sha

OLD_SIZE=13415695628
SOURCE="https://zenodo.org/records/10909103/files/NMT.zip"
DIRECTORY="839351b6d565fa44582e9c69d650267a6941d71e5ce77c87489c9b6434d3f9a9"
CSV="41e1364f443dc332977c98f68dac4d21fe5de1e8d45b95058c7f584b77a4f036"


def fetch(a,b):
    if not 0<=a<b<=OLD_SIZE or b-a>2_000_000:
        raise ValueError("index outside allowed bounds")
    request=Request(SOURCE,headers={"Range":f"bytes={a}-{b-1}","Accept-Encoding":"identity"})
    with urlopen(request,timeout=60) as f:
        if f.status!=206 or f.headers["Content-Range"]!=f"bytes {a}-{b-1}/{OLD_SIZE}":
            raise ValueError("incorrect response")
        block=f.read(b-a+1)
    if len(block)!=b-a:
        raise ValueError("incomplete archive range")
    return block


class Index(Blocks):
    def __init__(self,tail,segment=b"",lo=0):
        super().__init__(b"")
        self.blocks=[(OLD_SIZE-len(tail),tail),(lo,segment)]
    def seek(self,k,whence=0):
        self.pos=[0,self.pos,OLD_SIZE][whence]+k
        if self.pos<0:
            raise ValueError("invalid index")
        return self.pos
    def read(self,n=-1):
        end=OLD_SIZE if n<0 else min(self.pos+n,OLD_SIZE)
        if end<=self.pos:
            return b""
        for lo,x in self.blocks:
            if lo<=self.pos and end<=lo+len(x):
                left=self.pos-lo
                self.pos=end
                return x[left:end-lo]
        raise ValueError("outside index")


def audit():
    tail=fetch(OLD_SIZE-600000,OLD_SIZE)
    with ZipFile(Index(tail)) as z:
        if sha(tail[z.start_dir-(OLD_SIZE-len(tail)):])!=DIRECTORY:
            raise ValueError("changed index")
        files=[Path(f.filename) for f in z.infolist() if f.filename.endswith(".edf")
               and not Path(f.filename).name.startswith(".")]
        target,=[f for f in z.infolist() if f.filename.endswith("/Labels.csv")]
        lo=target.header_offset
        hi=min([f.header_offset for f in z.infolist() if f.header_offset>lo]+[z.start_dir])
    with ZipFile(Index(tail,fetch(lo,hi),lo)) as z:
        content=z.read(target.filename)
    if sha(content)!=CSV:
        raise ValueError("changed labels")
    rows=list(DictReader(StringIO(content.decode())))
    labels={r["recordname"]:r for r in rows}
    if not (len(labels)==len(files)==len(rows)==len(set(p.name for p in files))==2417
            and set(labels)==set(p.name for p in files)):
        raise ValueError("non-unique correspondence")
    counts=Counter()
    for path in files:
        row=labels[path.name]
        counts[path.parts[-2],row["loc"],path.parts[-3],row["label"]]+=1
    return {" | ".join(k):v for k,v in sorted(counts.items())}


if __name__=="__main__":
    print(audit())
