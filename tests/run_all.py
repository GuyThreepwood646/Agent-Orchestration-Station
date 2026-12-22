"""python tests/run_all.py [test names...]: runs tests/test_*.py as scripts, each in its own process,
longest first, then reruns failures alone. Names may be given with or without .py (test_guard or test_guard.py)
to run only those. Exits non-zero only when a test fails alone. Normal priority: low priority made the tests
about three times slower and some fail. Temp, caches and logs stay in <checkout>/.tmp."""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); n = 10
PY = sys.executable
tests_dir = os.path.join(root, "tests")
os.makedirs(os.path.join(root, ".tmp"), exist_ok=True)
if sys.argv[1:]:
    names = [a if a.endswith(".py") else a + ".py" for a in sys.argv[1:]]
    missing = [f for f in names if not os.path.isfile(os.path.join(tests_dir, f))]
    if missing: sys.exit(f"no such test: {', '.join(missing)}")
else:
    names = sorted(f for f in os.listdir(tests_dir) if f.startswith("test_") and f.endswith(".py"))
logs = os.path.join(root, ".tmp", "suite"); os.makedirs(logs, exist_ok=True)
TIMES = os.path.join(root, ".tmp", "suite-times.json")   # seconds per test, from earlier runs; absent is fine
try: times = json.load(open(TIMES, encoding="utf-8"))
except (OSError, ValueError): times = {}
names.sort(key=lambda f: -times.get(f, 1e9))
def run(f):
    t = os.path.join(root, ".tmp", "t", f[:-3]); os.makedirs(t, exist_ok=True)
    env = dict(os.environ, TEMP=t, TMP=t, PIP_CACHE_DIR=os.path.join(root, ".tmp", "pip"), PYTHONDONTWRITEBYTECODE="1",
               PYTHONUTF8="1", AOS_TRUST=os.path.join(t, "trust.json"), AOS_SETTINGS=os.path.join(t, "app.json"),
               GIT_CEILING_DIRECTORIES=root)   # git in a test folder never finds this repository
    a = time.time()
    with open(os.path.join(logs, f[:-3] + ".log"), "w", encoding="utf-8") as o:
        try: c = subprocess.run([PY, os.path.join("tests", f)], cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=subprocess.STDOUT, timeout=900).returncode
        except subprocess.TimeoutExpired: c = "timeout"
    return f, c, round(time.time() - a, 1)
a = time.time()
with ThreadPoolExecutor(n) as ex: res = list(ex.map(run, names))
times.update({f: t for f, c, t in res if c == 0}); json.dump(times, open(TIMES, "w", encoding="utf-8"), indent=0)
bad = [r for r in res if r[1] != 0]
print(f"first pass: {len(res) - len(bad)} of {len(res)} passed in {time.time() - a:.0f}s; slowest {sorted(res, key=lambda r: -r[2])[:5]}")
for b in bad:                # the rerun overwrites the log: keep the failing one
    os.replace(os.path.join(logs, b[0][:-3] + ".log"), os.path.join(logs, b[0][:-3] + f".failed-{int(time.time())}.log"))
still = [r for r in map(run, [b[0] for b in bad]) if r[1] != 0]
print("failed in parallel:", [b[:2] for b in bad]); print("STILL FAILING ALONE:", still)
sys.exit(bool(still))
