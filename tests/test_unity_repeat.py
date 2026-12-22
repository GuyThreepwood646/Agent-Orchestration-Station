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
    "open(a[a.index('-logFile')+1],'w').write('ok')\n"
    f"open(r'{tmp}\\starts','a').write('x')\n"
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
print("ok")
