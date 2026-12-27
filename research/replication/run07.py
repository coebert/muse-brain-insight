"""Clean-room study 07 run. The only supplied model input is the public-data research archive from study 06."""
from pathlib import Path
import argparse
import os
import subprocess
import sys
from read07 import HERE,predecessor,private,require


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--check",action="store_true",help="Offline preflight only")
    parser.add_argument("--examples",action="store_true",help="Construct a separate private example page for each assessment")
    a=parser.parse_args()
    root=private(a.root)
    require(not (root.stat().st_mode&0o077) and {f.name for f in root.iterdir()}=={"study06.zip"},
            "use a new private directory with only study06.zip")
    predecessor(root)
    steps=[["collect07.py","development",root,"--workers","2"],["fit07.py",root],["control07.py","fit",root]]
    for k in ("internal","external"):
        steps.extend([["collect07.py",k,root,"--workers","3"],["evaluate07.py",k,root],["control07.py",k,root]])
        if a.examples:
            steps.append(["trace07.py",k,root])
    steps.extend([[s+"07.py",root] for s in ("sparse","boundary","export","review","package")])
    require(all((HERE/s[0]).is_file() for s in steps),"missing study files")
    subprocess.run(["node","--version"],check=True)
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],cwd=HERE,check=True)
    print("Preflight passed",len(steps),"steps",flush=True)
    if a.check:
        return
    for i,s in enumerate(steps):
        print(i+1,s[0],flush=True)
        subprocess.run([sys.executable,"-u",*s],cwd=HERE,check=True)


if __name__=="__main__":
    main()
