"""Offline preflight or full streamed public-data study 09."""
import argparse,os,sys,subprocess
from read09 import HERE,private,require,montage


def main():
    os.umask(0o077)
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root")
    ap.add_argument("--check",action="store_true",help="offline preflight only")
    args=ap.parse_args()
    root=private(args.root)
    require(not list(root.iterdir()) and not root.stat().st_mode&0o077,"empty private folder required")
    # Subprocesses also reuse study 02's event reconciliation and metrics.
    nmb=HERE.parent/"nmb"
    if nmb.is_dir():
        os.environ["PYTHONPATH"]=os.pathsep.join(filter(None,(str(nmb),os.environ.get("PYTHONPATH"))))
    stages=[("read","dev"),("fit",),("read","test"),("evaluate",),("transfer",),
            ("drowsy",),("delay",),("export",),("audit",),("review",),("package",)]
    require(all((HERE/(s[0]+"09.py")).is_file() for s in stages),"missing study code")
    subprocess.run(["node","--version"],check=True)
    montage()
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],check=True,cwd=HERE)
    print("Preflight complete",flush=True)
    if not args.check:
        for stage,*options in stages:
            print(stage,options,flush=True)
            subprocess.run([sys.executable,"-u",stage+"09.py",root,*options],check=True,cwd=HERE)


if __name__=="__main__":
    main()
