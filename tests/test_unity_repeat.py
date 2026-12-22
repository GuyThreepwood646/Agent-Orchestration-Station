"""unity_cmd.py answers an unchanged repeat from the saved result (same session, after one free rerun) and runs Unity
again after an edit or when the last two results differ. A fake Unity counts its starts."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
UC = os.path.join(os.path.dirname(HERE), "aos", "unity_cmd.py")
tmp = tempfile.mkdtemp(prefix="uc", dir=os.environ.get("TEMP"))
proj, logs = os.path.join(tmp, "p"), os.path.join(tmp, "logs")
os.makedirs(os.path.join(proj, "ProjectSettings"))
os.makedirs(os.path.join(proj, "Assets"))
open(os.path.join(proj, "Assets", "a.cs"), "w").write("1")
fake = os.path.join(tmp, "fake.py")
open(fake, "w").write(
    "import os,sys\n"
    "a=sys.argv[1:]\n"
    "log=open(a[a.index('-logFile')+1],'w')\n"
    "log.write('ok\\n')\n"
    f"open(r'{tmp}\\starts','a').write('x')\n"
    "th=[a[i+1] for i,v in enumerate(a) if v=='-aosThen']\n"
    "if th:\n"
    "    assert a[a.index('-executeMethod')+1]=='AosThenRunner.Run'\n"
    f"    assert os.path.isfile(r'{proj}\\Assets\\_AosThen\\Editor\\AosThenRunner.cs')\n"
    f"    open(r'{tmp}\\ran','a').write(' '.join(th)+'\\n')\n"
    "    for n,m in enumerate(th,1):\n"
    "        t='%d/%d %s'%(n,len(th),m)\n"
    "        log.write('[AOS-THEN] begin '+t+'\\n')\n"
    "        if m==os.environ.get('EXIT0'):\n"
    "            log.write('exiting\\n'); log.close(); sys.exit(0)\n"
    "        if m==os.environ.get('FAILON'):\n"
    "            log.write('[AOS-THEN] FAILED '+t+'\\n'); log.close(); sys.exit(1)\n"
    "        log.write('[AOS-THEN] ok '+t+'\\n')\n"
    "log.close()\n"
    "sys.exit(int(open(os.environ['CODEFILE']).read()))\n")
exe = os.path.join(tmp, "unity.cmd")
open(exe, "w").write(f'@"{sys.executable}" "{fake}" %*\r\n')
codefile = os.path.join(tmp, "code")


def run(code=0, sid="7", *extra):
    open(codefile, "w").write(str(code))
    env = dict(os.environ, AOS_UNITY_EXE=exe, AOS_UNITY_PROJECT=proj, AOS_UNITY_LOG_DIR=logs, AOS_SESSION_ID=sid,
               CODEFILE=codefile)
    r = subprocess.run([sys.executable, UC, "-executeMethod", "A.B", *extra], env=env, capture_output=True, text=True)
    return r.returncode, r.stdout


def starts():
    return len(open(os.path.join(tmp, "starts")).read())


run()
run()
assert starts() == 2                                   # the first run and one free rerun
code, out = run()
assert starts() == 2 and code == 0 and "NOT started" in out      # the third, unchanged, is answered
run(0, "8")
assert starts() == 3                                   # another session does its own run
open(os.path.join(proj, "Assets", "a.cs"), "w").write("22")
run()
assert starts() == 4                                   # an edit runs Unity again
arg = os.path.join(tmp, "in.json")                     # a file the arguments name: a change to it runs Unity
open(arg, "w").write("a")
run(0, "7", "--cfg=" + arg)
run(0, "7", "--cfg=" + arg)
open(arg, "w").write("bb")
run(0, "7", "--cfg=" + arg)
assert starts() == 7
run(1)
run(2)                                                 # two unchanged runs that ended differently
run(2)
assert starts() == 10                                  # still no answer: they must agree first
# several methods in one start: in order, stop at the first failure, the runner exists only during the run
def chain(*methods, fail="", sid="9", exit0="", extra=()):
    env = dict(os.environ, AOS_UNITY_EXE=exe, AOS_UNITY_PROJECT=proj, AOS_UNITY_LOG_DIR=logs, AOS_SESSION_ID=sid,
               CODEFILE=codefile, FAILON=fail, EXIT0=exit0)
    open(codefile, "w").write("0")
    cmd = [sys.executable, UC, "-executeMethod", methods[0], *extra] + [x for m in methods[1:] for x in ("--then", m)]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    return r.returncode, r.stdout


before = starts()
code, out = chain("A.Compile", "A.Capture", "T.Run")
assert code == 0 and starts() == before + 1, out       # three methods, one start
assert open(os.path.join(tmp, "ran")).read().split() == ["A.Compile", "A.Capture", "T.Run"]
assert "1. A.Compile: ok" in out and "3. T.Run: ok" in out, out
assert not os.path.exists(os.path.join(proj, "Assets", "_AosThen")), "runner left in the project"
code, out = chain("A.Compile", "A.Capture", "T.Run", fail="A.Capture")
assert code == 1 and starts() == before + 2, out       # stops at the first failure, with its code
assert "2. A.Capture: FAILED" in out and "3. T.Run: not run" in out, out
assert not os.path.exists(os.path.join(proj, "Assets", "_AosThen")) and not os.path.exists(
    os.path.join(proj, "Assets", "_AosThen.meta"))
code, out = chain("A.Compile", "A.Capture", "T.Run", fail="A.Capture")      # the free rerun
assert starts() == before + 3 and "NOT started" not in out
code, out = chain("A.Compile", "A.Capture", "T.Run", fail="A.Capture")      # unchanged again: answered, no start
assert starts() == before + 3 and code == 1 and "NOT started" in out, out
code, out = chain("A.Compile", "A.Capture")            # another combination has its own key
assert starts() == before + 4 and "NOT started" not in out
# a method that ends Unity with code 0 inside the chain is not a success
code, out = chain("A.One", "A.Probe", "A.Three", exit0="A.Probe", sid="10")
assert code == 3 and "method 2 (A.Probe) ended Unity itself; not run: A.Three" in out, (code, out)
code, out = chain("A.One", "A.Probe", "A.Three", exit0="A.Probe", sid="10")
code, out = chain("A.One", "A.Probe", "A.Three", exit0="A.Probe", sid="10")
assert code == 3 and "NOT started" in out, (code, out)         # the saved result keeps the code
code, out = chain("A.One", "A.Probe", exit0="A.Probe", sid="11")   # last method: it ends Unity after its own work
assert code == 0, out                                          # the last method may end Unity itself
code, out = chain("A.One", "A.Two", extra=("--no-quit",))
assert code == 2 and "--no-quit cannot be combined" in out, out
print("ok")
