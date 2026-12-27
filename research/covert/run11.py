"""Offline preflight or end-to-end replay of Study 11 in a fresh private directory."""
import argparse,os,sys,subprocess
from read11 import HERE,private,require,compat

def main():
    os.umask(0o077)
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root")
    cli.add_argument("--check",action="store_true",help="offline preflight only")
    args=cli.parse_args()
    root=private(args.root)
    require(not list(root.iterdir()) and not root.stat().st_mode&0o077,"empty private folder required")
    nmb=HERE.parent/"nmb"
    if nmb.is_dir():
        os.environ["PYTHONPATH"]=os.pathsep.join(filter(None,(str(nmb),os.environ.get("PYTHONPATH"))))
    steps=[("read",),("fit",),("read","--test"),("transfer",),("evaluate",),("match",),("export",),("review",),("package",)]
    require(all((HERE/(k+"11.py")).is_file() for k,*_ in steps),"incomplete study")
    subprocess.run(["node","--version"],check=True)
    for fs in [512,160]:
        compat(fs)
    subprocess.run([sys.executable,"-m","unittest","discover","-v"],check=True,cwd=HERE)
    print("Preflight complete",flush=True)
    if not args.check:
        for k,*opt in steps:
            subprocess.run([sys.executable,"-u",k+"11.py",str(root),*opt],check=True,cwd=HERE)

if __name__=="__main__":
    main()
