"""Find game code that nothing in the game uses: a quick, read-only check for work that was built and
tested but never wired in.

    python -X utf8 unity_orphans.py <Unity project folder> [--json]

Two kinds of orphan, in runtime code only (Editor and test folders are left out):
  unplaced     a MonoBehaviour (or NetworkBehaviour) whose script is on no scene, prefab or asset, and that
               no other runtime code names (AddComponent<T>, GetComponent<T>, typeof(T), a field of type T)
  tests only   a class that no other runtime file names: only its own file and tests use it

Third-party folders (TextMesh Pro, Plugins, Samples) are skipped, and so is a class its own file uses
(a nested or helper type). It reads text only: script GUIDs from .meta files, GUID references in scenes and assets, and class names
in C#. A name used only by reflection or a string is reported as an orphan: say so when you judge it.
The last line is "ORPHANS: <count>".
"""
import json
import os
import re
import sys

SKIP_DIRS = {"library", "temp", "obj", "logs", "build", "builds", "usersettings", ".git",
             # third-party code and samples that ship inside Assets
             "textmesh pro", "plugins", "thirdparty", "third party", "third-party", "samples", "examples & extras"}
ASSET_EXT = (".unity", ".prefab", ".asset", ".controller", ".overridecontroller", ".playable", ".mat")
GUID = re.compile(r"guid:\s*([0-9a-f]{32})")
CLASS = re.compile(r"^[ \t]*(?:\[[^\]]*\][ \t]*)*(?:(?:public|internal|private|protected|static|sealed|abstract|partial|unsafe)\s+)*"
                   r"(class|struct|record)\s+([A-Za-z_]\w*)(?:\s*<[^>{]*>)?\s*(?::\s*([^{\n]+))?", re.M)
WORD = re.compile(r"[A-Za-z_]\w*")
COMPONENT_BASES = {"MonoBehaviour", "NetworkBehaviour"}
COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)
STRING = re.compile(r'@"(?:[^"]|"")*"|"(?:\\.|[^"\\\n])*"')


def _is_test_or_editor(rel):
    parts = [p.lower() for p in rel.replace("\\", "/").split("/")]
    return any(p in ("editor", "tests", "test", "testing") or p.endswith(".tests") or p.endswith("tests")
               for p in parts[:-1])


def _walk(root):
    for cur, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP_DIRS and not d.startswith(".")]
        for f in files:
            yield os.path.join(cur, f)


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def scan(project):
    assets = os.path.join(project, "Assets")
    if not os.path.isdir(assets):
        raise SystemExit(f"No Assets folder in {project}: give the Unity project folder.")
    used_guids = set()
    sources = {}                                   # rel path -> code without comments and strings
    for path in _walk(assets):
        low = path.lower()
        if low.endswith(ASSET_EXT):
            used_guids.update(GUID.findall(_read(path)))
        elif low.endswith(".cs"):
            rel = os.path.relpath(path, project).replace("\\", "/")
            sources[rel] = STRING.sub('""', COMMENT.sub("", _read(path)))
    runtime = {rel: text for rel, text in sources.items() if not _is_test_or_editor(rel)}
    declared = {}                                  # class name -> [(rel, bases)]
    for rel, text in runtime.items():
        for _kind, name, bases in CLASS.findall(text):
            declared.setdefault(name, []).append((rel, [b.strip().split("<")[0].split(".")[-1]
                                                        for b in (bases or "").split(",") if b.strip()]))
    # Which runtime files name each word (a file naming its own classes does not count for them).
    files_naming = {}
    for rel, text in runtime.items():
        for w in set(WORD.findall(text)):
            if w in declared:
                files_naming.setdefault(w, set()).add(rel)

    def is_component(name, seen=()):
        for _rel, bases in declared.get(name, []):
            for b in bases:
                if b in COMPONENT_BASES or (b in declared and b not in seen and is_component(b, seen + (name,))):
                    return True
        return False

    out = []
    for name, decls in sorted(declared.items()):
        own = {rel for rel, _ in decls}
        others = files_naming.get(name, set()) - own
        if name.endswith("Attribute"):
            others |= files_naming.get(name[:-len("Attribute")], set()) - own
        if not others and any(name in bases for n, ds in declared.items() if n != name for _r, bases in ds):
            others = {"(a base class)"}            # another class derives from it, in this file or another
        if others or name.endswith("Extensions"):
            continue                               # used, or extension methods (called without the class name)
        rel = decls[0][0]
        if is_component(name):
            meta = _read(os.path.join(project, rel) + ".meta")
            g = GUID.search(meta)
            if g and g.group(1) in used_guids:
                continue
            out.append({"kind": "unplaced", "class": name, "file": rel,
                        "why": "on no scene, prefab or asset, and no other runtime code names it"})
        else:
            if len(re.findall(r"\b" + re.escape(name) + r"\b", runtime[rel])) > 1:
                continue                           # used in its own file: a nested or helper type
            tested = any(name in set(WORD.findall(t)) for r, t in sources.items() if r not in runtime)
            out.append({"kind": "tests only" if tested else "unused", "class": name, "file": rel,
                        "why": "only tests name it" if tested else "nothing else names it"})
    return out


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    found = scan(os.path.abspath(args[0]))
    if "--json" in argv:
        print(json.dumps(found, indent=1))
    else:
        for kind in ("unplaced", "tests only", "unused"):
            rows = [o for o in found if o["kind"] == kind]
            if rows:
                print(f"\n{kind} ({len(rows)}):")
                for o in rows:
                    print(f"  {o['class']}  {o['file']}  ({o['why']})")
        print(f"\nORPHANS: {len(found)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
