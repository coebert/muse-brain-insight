"""Offline preflight or full streamed public-data study 10."""
import argparse,os,sys,subprocess
from read10 import HERE,private,require,compatibility


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root")
    ap.add_argument("--check",action="store_true",help="offline preflight only")
    args=ap.parse_args()
    root=private(args.root)
    require(not list(root.iterdir()) and not root.stat().st_mode&0o077,"empty private folder required")
    # Subprocesses also reuse the earlier research metrics.
    nmb=HERE.parent/"nmb"
    if nmb.is_dir():
        os.environ["PYTHONPATH"]=os.pathsep.join(filter(None,(str(nmb),os.environ.get("PYTHONPATH"))))
    stages=[("read","us","dev"),("fit",),("context",),("read","us","test"),("read","in","test"),
            ("release",),("evaluate",),("audit",),("match",),("overlap",),("export",),("review",),("package",)]
    require(all((HERE/(s[0]+"10.py")).is_file() for s in stages),"missing study code")
    subprocess.run(["node","--version"],check=True)
    for site in ("us","in"):compatibility(site)
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],check=True,cwd=HERE)
    print("Preflight complete",flush=True)
    if not args.check:
        for stage,*options in stages:
            print(stage,options,flush=True)
            subprocess.run([sys.executable,"-u",stage+"10.py",root,*options],check=True,cwd=HERE)


if __name__=="__main__":
    main()
