"""Stand-in for an agent CLI that uses its scratch folder: saves a log and an evidence image there,
checks TEMP points inside it, asks the look command about the image, changes its claimed file, and
cites the evidence in its reply."""
import os
import re
import subprocess
import sys

from PIL import Image

brief = sys.stdin.read()
scratch = os.environ["AOS_SCRATCH"]
assert os.environ["TEMP"] == os.path.join(scratch, "tmp"), os.environ["TEMP"]
assert "look.py" in brief and scratch in brief, "the brief must explain the scratch folder and look"
open(os.path.join(scratch, "tmp", "big.log"), "w").write("x" * 1000)
shot = os.path.join(os.environ["AOS_EVIDENCE"], "shot.png")
Image.new("RGB", (640, 360), (200, 0, 0)).save(shot)
look = re.search(r"python -X utf8 (\S+look\.py) check", brief).group(1)
r = subprocess.run([sys.executable, "-X", "utf8", look, "check", shot, "--check", "the title is visible"],
                   capture_output=True, text=True)
assert r.returncode == 0, r.stdout + r.stderr
files = re.findall(r"^- (\S+)$", brief.split("## Files you are cleared to change")[1].split("Rules:")[0], re.M)
with open(files[0], "a") as f:
    f.write("\ndef added():\n    return 1\n")
print("Done. Evidence: .aos-scratch/evidence/shot.png")
