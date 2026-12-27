"""Run the published stages from a private folder."""
import argparse,os,subprocess,sys
from read08 import HERE,private,require,previous
from response08 import compatibility


def main():
    os.umask(0o077)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root")
    p.add_argument("--check",action="store_true",help="Offline preflight only")
    a=p.parse_args()
    root=private(a.root)
    require(not (root.stat().st_mode&0o077) and {p.name for p in root.iterdir()}=={"study07.zip"}
            and not (root/"study07.zip").is_symlink(),"begin in a fresh private folder containing study07.zip only")
    previous(root)
    compatibility()
    steps=[["read08.py","calibration",root],["fit08.py",root],["read08.py","assessment",root],
           *[[s+"08.py",root] for s in ("response","evaluate","reliability","shift","export","review","package")]]
    require(all((HERE/s[0]).is_file() for s in steps),"missing scripts")
    subprocess.run(["node","--version"],check=True)
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],cwd=HERE,check=True)
    print("Preflight passed",len(steps),"stages",flush=True)
    if not a.check:
        for i,s in enumerate(steps):
            print(i+1,s[0],flush=True)
            subprocess.run([sys.executable,"-u",*s],cwd=HERE,check=True)


if __name__=="__main__":
    main()
