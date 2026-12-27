"""Reproduce study 06 on a new private run directory. Stop on the first failed check."""
from pathlib import Path
import argparse
import os
import sys
import subprocess
from ingest06 import HERE, prior, private, require


def commands(root,workers):
    p=str(root)
    args=["--workers",str(workers)]
    return [
        ["ingest06.py","development",p,*args],
        ["fit06.py",p],
        ["context06.py","fit",p],
        ["ingest06.py","assessment",p,*args],
        ["evaluate06.py",p],
        ["context06.py","assess",p],
        ["queue06.py",p],
        ["psg06.py","development",p],
        ["sleep06.py","fit",p],
        ["psg06.py","assessment",p],
        ["sleep06.py","assess",p],
        ["dependence06.py",p],
        ["../localisation/external05.py",p,"nm001677"],
        ["movement06.py",p],
        ["export06.py",p],
        ["review06.py",p],
        ["package06.py",p],
    ]


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("directory")
    ap.add_argument("--workers",type=int,choices=range(1,9),default=6)
    ap.add_argument("--check",action="store_true",help="Offline preflight only")
    a=ap.parse_args()
    root=private(a.directory)
    require(not (root.stat().st_mode & 0o077),"use a private working directory")
    require({p.name for p in root.iterdir()}=={"study05.zip"},"expected a fresh directory with only study05.zip")
    prior(root)
    steps=commands(root,a.workers)
    require(all((HERE/row[0]).is_file() for row in steps),"incomplete source tree")
    subprocess.run(["node","--version"],check=True)
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],cwd=HERE,check=True)
    print("Preflight complete",len(steps),"steps",flush=True)
    if a.check:
        return
    for i,(name,*args) in enumerate(steps,1):
        print(i,name,flush=True)
        subprocess.run([sys.executable,"-u",str(HERE/name),*args],cwd=HERE,check=True)


if __name__=="__main__":
    main()
