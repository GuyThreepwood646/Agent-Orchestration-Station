"""The guides AOS's New project wizard takes from BMAD (aos-planning/refs), pinned in aos-planning/manifest.json.

  python tools/planning_bundle.py --check                      the bundled files match the manifest
  python tools/planning_bundle.py --upstream <folder> --check  and so do the files in the downloaded sources
  python tools/planning_bundle.py --upstream <folder> --write  copy them in and record their hashes

<folder> holds both sources, unpacked at any depth. To move to a newer version, change its pin in SOURCES.
Hashes are of the text with plain line ends, so a checkout that changes them still matches."""
import argparse
import glob
import hashlib
import json
import os
import sys

BUNDLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aos-planning")
MANIFEST = os.path.join(BUNDLE, "manifest.json")

SOURCES = [
    {"name": "bmod", "repo": "https://github.com/bmad-code-org/BMAD-METHOD", "tag": "v7.2.1",
     "commit": "5b9138e610fb5f9d16e302b4be3f5f031f440864", "licence": "MIT"},
    {"name": "gds", "repo": "https://github.com/bmad-code-org/bmad-module-game-dev-studio",
     "tag": "two commits after v0.7.2", "commit": "1bea732e987ecf8d9c1b82695daf8b8c1954edf5", "licence": "MIT"},
]
# Where a source's files start, and the files taken from it. They land in refs/<name>/, without their folders;
# the game type guides keep one.
FROM = {
    "bmod": ("skills/method", [
        "bmod-method/doc-templates/guidance-method.md", "bmod-method/doc-templates/rubric-planning.md",
        "bmod-method/doc-templates/rubric-architecture.md", "bmod-method/doc-templates/rubric-ux.md",
        "bmod-method/doc-templates/template-brief.md", "bmod-method/help/epic-sizing-and-inception.md",
        "bmad-agent-ux-designer/references/design-md-spec.md",
        "bmad-agent-ux-designer/assets/design-example-shadcn.md",
        "bmad-agent-ux-designer/assets/experience-example-shadcn.md"]),
    "gds": ("src/workflows", [
        "2-design/gds-gdd/references/gdd-purpose.md", "2-design/gds-gdd/assets/game-types.csv",
        "2-design/gds-gdd/assets/game-types/*.md", "2-design/gds-ux/assets/design-example-game.md",
        "2-design/gds-ux/assets/experience-example-game.md",
        "2-design/gds-create-narrative/templates/narrative-template.md",
        "3-technical/gds-game-architecture/knowledge/unity-engine.md"]),
}


def content(path):
    with open(path, "rb") as f:
        return f.read().replace(b"\r\n", b"\n")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def upstream_files(folder):
    """[(manifest entry without its hash, file)] of every file taken from the sources under folder."""
    out = []
    for name, (base, files) in FROM.items():
        probe = files[0]
        hits = [h for h in glob.glob(os.path.join(glob.escape(folder), "**", *base.split("/"), *probe.split("/")),
                                     recursive=True)]
        if len(hits) != 1:
            sys.exit(f"{folder} holds {len(hits)} copies of {name} ({base}/{probe}); one is needed")
        root = os.path.normpath(hits[0])[:-len(os.path.normpath(probe))]
        for pattern in files:
            found = sorted(glob.glob(os.path.join(glob.escape(root), *pattern.split("/"))))
            if not found:
                sys.exit(f"{name} has no {pattern}")
            for path in found:
                rel = os.path.relpath(path, root).replace("\\", "/")
                keep = "game-types/" if "/game-types/" in rel else ""
                out.append(({"path": f"refs/{name}/{keep}{os.path.basename(path)}", "source": name,
                             "from": f"{base}/{rel}"}, path))
    return out


def check():
    """Lines that say where the bundle and the manifest differ."""
    with open(MANIFEST, encoding="utf-8") as f:
        files = {e["path"]: e["sha256"] for e in json.load(f)["files"]}
    bad = []
    for rel, want in files.items():
        path = os.path.join(BUNDLE, *rel.split("/"))
        if not os.path.isfile(path):
            bad.append(f"{rel}: missing")
        elif digest(content(path)) != want:
            bad.append(f"{rel}: changed")
    for path in glob.glob(os.path.join(BUNDLE, "refs", "**", "*"), recursive=True):
        rel = os.path.relpath(path, BUNDLE).replace("\\", "/")
        if os.path.isfile(path) and rel not in files:
            bad.append(f"{rel}: not in the manifest")
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upstream")
    how = ap.add_mutually_exclusive_group(required=True)
    how.add_argument("--check", action="store_true")
    how.add_argument("--write", action="store_true")
    a = ap.parse_args()
    if a.write:
        if not a.upstream:
            ap.error("--write needs --upstream")
        entries = []
        for entry, path in upstream_files(a.upstream):
            data = content(path)
            dst = os.path.join(BUNDLE, *entry["path"].split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
            entries.append(dict(entry, sha256=digest(data)))
        with open(MANIFEST, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"sources": SOURCES, "files": entries}, f, indent=1)
            f.write("\n")
        print(f"{len(entries)} files written")
    bad = check()
    if a.check and a.upstream:
        with open(MANIFEST, encoding="utf-8") as f:
            known = {e["path"]: e["sha256"] for e in json.load(f)["files"]}
        bad += [f"{e['path']}: the source differs" for e, path in upstream_files(a.upstream)
                if digest(content(path)) != known.get(e["path"])]
    print("\n".join(bad) or "the bundle matches")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
