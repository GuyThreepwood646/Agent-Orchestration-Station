"""Secret-bearing files are found by name, the secret match runs over a whole tree without printing the value,
and the web plan note names security-review only when the project has that task type.
Run: python tests/test_security_checks.py"""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from aos import hygiene, packs  # noqa: E402

WORK = os.path.join(os.path.dirname(HERE), ".tmp", "security_checks")
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"      # built in pieces: this file holds no key-shaped text itself


def diff_new(path, body="X=1\n"):
    lines = body.splitlines()
    return (f"diff --git a/{path} b/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/{path}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n" + "".join("+" + t + "\n" for t in lines))


def test_secret_files_by_name():
    names = [".env", ".env.local", "app/.env.production", "keys/server.pem", "android/app.keystore",
             "app/google-services.json", "src/app.py", ".env.example", "web/.env.sample", "docs/env.md"]
    diff = "".join(diff_new(n) for n in names)
    got = hygiene.secret_files(hygiene.parse(diff))
    assert got == [".env", ".env.local", "app/.env.production", "keys/server.pem", "android/app.keystore",
                   "app/google-services.json"], got
    notes = "\n".join(hygiene.review_notes(hygiene.parse(diff), []))
    assert "secret files" in notes and ".env.example" not in notes and "src/app.py" not in notes, notes
    gone = "diff --git a/.env b/.env\ndeleted file mode 100644\n--- a/.env\n+++ /dev/null\n@@ -1 +0,0 @@\n-X=1\n"
    assert hygiene.secret_files(hygiene.parse(gone)) == []
    binary_gone = ("diff --git a/release.keystore b/release.keystore\ndeleted file mode 100644\n"
                   "Binary files a/release.keystore and /dev/null differ\n")
    assert hygiene.secret_files(hygiene.parse(binary_gone)) == []


def test_tree_scan_never_shows_the_value():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(os.path.join(WORK, "src"))
    for rel, text in (("src/old.py", "a = 1\nkey = '" + KEY + "'\n"), ("src/clean.py", "a = 1\n"),
                      (".env", "X=1\n"), (".env.example", "X=\n")):
        with open(os.path.join(WORK, rel), "w", encoding="utf-8") as f:
            f.write(text)
    got = hygiene.scan_tree(WORK, ["src/old.py", "src/clean.py", ".env", ".env.example"])
    assert got == ["src/old.py:2 AWS access key", ".env (named like a secret file)"], got
    assert KEY not in "\n".join(got)


def test_plan_note_names_security_review_only_with_the_type():
    plain = packs.plan_notes_text("web", {"feature": {}})
    full = packs.plan_notes_text("web", {"feature": {}, "security-review": {}})
    assert "who may do the action" in plain and "security-review" not in plain
    assert "who may do the action" in full and "security-review" in full
    assert packs.plan_notes_text("software", {"security-review": {}}) == ""


if __name__ == "__main__":
    for name, fn in [(n, f) for n, f in globals().items() if n.startswith("test_")]:
        fn()
        print("OK", name)
    sys.stdout.flush()
    os._exit(0)
