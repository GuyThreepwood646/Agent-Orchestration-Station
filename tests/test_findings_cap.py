"""Open findings in the plan prompt: the section is capped, and the full list goes to .aos/findings.md.
Fake objects only: a small stand-in for the engine, with no store and no agents."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos.findings import FindingsMixin  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "findings-cap")
SECTION_CAP = 2500
TEXT_CAP = 160


class Cfg:
    def __init__(self, folder):
        self.dir = folder


class Fake(FindingsMixin):
    """Holds a fixed list of open findings, newest first, as open_findings() would return it."""

    def __init__(self, folder, found):
        self.cfg = Cfg(folder)
        self._found = found

    def open_findings(self):
        return self._found


def long_findings(n):
    body = "the menu button is unreachable on small phones " * 8
    return [{"id": f"{900 - i}.1", "kind": "FINDING" if i % 2 else "IDEA", "item": 900 - i,
             "text": f"Finding {i}: {body}"} for i in range(n)]


def fresh(name):
    folder = os.path.join(WORK, name)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    return folder


def item_lines(section):
    return [l for l in section.splitlines() if l.startswith("- #")]


def test_section_is_capped_and_ends_with_the_pointer():
    folder = fresh("capped")
    sec = Fake(folder, long_findings(60)).findings_section()
    assert 0 < len(sec) <= SECTION_CAP, len(sec)
    last = sec.rstrip().splitlines()[-1]
    m = re.fullmatch(r"- and (\d+) more in (.+)", last)
    assert m, last
    assert m.group(2) == os.path.join(folder, "findings.md"), m.group(2)
    listed = len(item_lines(sec))
    assert listed >= 1 and listed + int(m.group(1)) == 60, (listed, last)


def test_each_line_is_one_line_with_short_text():
    sec = Fake(fresh("lines"), long_findings(60)).findings_section()
    for l in item_lines(sec):
        assert re.fullmatch(r"- #\d+\.1 (FINDING|IDEA): (.*)", l), l
        assert len(l.split(": ", 1)[1]) <= TEXT_CAP, len(l)


def test_file_holds_every_finding_in_full():
    folder = fresh("full")
    multi = {"id": "1.1", "kind": "IDEA", "item": 1,
             "text": "first line of a finding\nits second line, which must reach the file too"}
    found = long_findings(59) + [multi]
    Fake(folder, found).findings_section()
    with open(os.path.join(folder, "findings.md"), encoding="utf-8") as fh:
        text = fh.read()
    assert sum(1 for l in text.splitlines() if l.startswith("## #")) == 60
    for f in found:
        assert f"## #{f['id']} {f['kind']}\n{f['text']}\n" in text, f["id"]
    assert "its second line, which must reach the file too" in text


def test_each_call_rewrites_the_file():
    folder = fresh("rewrite")
    obj = Fake(folder, long_findings(60))
    obj.findings_section()
    obj._found = long_findings(3)
    sec = obj.findings_section()
    with open(os.path.join(folder, "findings.md"), encoding="utf-8") as fh:
        text = fh.read()
    assert sum(1 for l in text.splitlines() if l.startswith("## #")) == 3
    assert "more in" not in sec


def test_failed_write_still_returns_the_section():
    folder = fresh("blocked")
    blocker = os.path.join(folder, "not-a-folder")
    with open(blocker, "w", encoding="utf-8") as fh:
        fh.write("a file where the .aos folder should be")
    sec = Fake(blocker, long_findings(5)).findings_section()
    assert len(item_lines(sec)) == 5, sec


def test_none_gives_empty_string():
    assert Fake(fresh("none"), []).findings_section() == ""


if __name__ == "__main__":
    failed = []
    for name in sorted(n for n in dir() if n.startswith("test_")):
        try:
            globals()[name]()
            print("ok", name)
        except Exception as e:
            failed.append(name)
            print("FAIL", name, e)
    if failed:
        sys.exit(f"{len(failed)} failed: {', '.join(failed)}")
