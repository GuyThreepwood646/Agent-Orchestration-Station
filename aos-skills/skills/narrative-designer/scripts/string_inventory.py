#!/usr/bin/env python3
"""string_inventory.py - inventory candidate player-facing string literals in source code as CSV.

Usage: python3 string_inventory.py [ROOT ...] [--ext .cs,.gd,.ts,.tsx] [--out inventory.csv]
       [--cap 60] [--cap-rule "GLOB=N" ...] [--expansion 1.35] [--include-tests]
       [--skip-dir NAME ...] [--all] [--min-len 2] [--summary]

What it does
  Walks ROOT (default: current directory), reads source files by extension, pulls string
  literals line by line, drops obvious non-prose (identifiers, paths, keys, colours, log and
  asset-loading calls), and writes one CSV row per literal:

    location,file,line,lang,text,length,visible_length,cap,cap_flag,placeholders,interp,concat,wrapped

  visible_length strips rich-text tags (<b>, [color=x]) and counts each placeholder
  ({name}, {0}, %s, %d, ${x}) as --placeholder-width characters. cap_flag is OVER when
  visible_length > cap, TIGHT when visible_length * expansion > cap, else ok (empty if no cap).
  interp = the literal has placeholders; concat = the line joins a literal with '+' (a
  localization smell); wrapped = the literal sits inside a known localization call (tr(),
  GetLocalizedString, LOCTEXT, t(), ...), so it is probably a key or already localized.

Defaults and why
  - Languages: C# (.cs), GDScript (.gd), TypeScript/JavaScript (.ts .tsx .js .jsx) by default;
    C++ (.cpp .h) is known but opt-in via --ext.
  - Test folders and files are skipped (tests are full of fixture strings); use --include-tests.
  - Vendor/build folders are skipped (.git node_modules Library Temp obj bin Build Builds .godot
    .import dist build Plugins ThirdParty); add more with --skip-dir.
  - --cap 60 is a localization vendor's heuristic for one-line system messages (see
    references/sources.md [S18]); set the project's own caps with --cap and --cap-rule, e.g.
    --cap-rule "*Button*=12" --cap-rule "*Bark*=70". The first matching rule wins. --cap 0 disables.
  - --expansion 1.35 approximates German growth over English (30-40%, [S18]).
  This is a heuristic grep, not a parser: multi-line literals, raw strings and strings built in
  data files are not seen. Inventory dialogue files, string tables and scene files separately.
"""
import argparse
import csv
import fnmatch
import os
import re
import sys

DEFAULT_EXTS = [".cs", ".gd", ".ts", ".tsx", ".js", ".jsx"]
LANG_BY_EXT = {
    ".cs": "cs", ".gd": "gd", ".ts": "ts", ".tsx": "ts", ".js": "ts", ".jsx": "ts",
    ".cpp": "cpp", ".h": "cpp", ".hpp": "cpp",
}
DEFAULT_SKIP_DIRS = {".git", "node_modules", "library", "temp", "obj", "bin", "build", "builds",
                     ".godot", ".import", "dist", "plugins", "thirdparty", "__pycache__"}
TEST_DIRS = {"test", "tests", "__tests__", "spec", "specs", "__mocks__", "testdata", "fixtures"}
TEST_FILE_PATTERNS = ["*Test.cs", "*Tests.cs", "test_*.gd", "*_test.gd", "*.test.*", "*.spec.*",
                      "*_test.cpp", "*Test.cpp", "*Tests.cpp"]

# String literal patterns per language. Group 'body' holds the text, 'pre' any prefix.
STRING_RE = {
    "cs": re.compile(r'(?P<pre>\$@|@\$|@)"(?P<vbody>(?:[^"\n]|"")*)"'
                     r'|(?P<pre2>\$)?"(?P<body>(?:[^"\\\n]|\\.)*)"'),
    "gd": re.compile(r'(?P<pre>[&^])?(?P<q>["\'])(?P<body>(?:(?!(?P=q))[^\\\n]|\\.)*)(?P=q)'),
    "ts": re.compile(r'(?P<q>["\'`])(?P<body>(?:(?!(?P=q))[^\\\n]|\\.)*)(?P=q)'),
    "cpp": re.compile(r'(?P<pre>TEXT\(|L|u8|u|U)?"(?P<body>(?:[^"\\\n]|\\.)*)"'),
}
COMMENT_PREFIX = {"cs": ("//", "/*", "*"), "gd": ("#",), "ts": ("//", "/*", "*"), "cpp": ("//", "/*", "*")}

# Lines whose literals are almost never player-facing.
SKIP_LINE = {
    "cs": re.compile(r'\b(Debug\.Log\w*|Console\.Write\w*|throw new|nameof|Resources\.Load|PlayerPrefs\.'
                     r'|EditorPrefs\.|GetComponent|AssetDatabase|Shader\.(Find|PropertyToID)|Animator\.|SetTrigger'
                     r'|SetBool|SetFloat|CompareTag|Path\.Combine|DllImport|StartCoroutine|Invoke\(|MenuItem'
                     r'|FindObject\w*|\.Find\(|LayerMask|SceneManager\.LoadScene|Addressables\.)'
                     r'|^\s*(using |#|\[)'
                     r'|const string \w*(Key|Prefix|Path|Id|Clip|Scene|Tag)\b'),
    "gd": re.compile(r'\b(print\w*|push_error|push_warning|preload|load|get_node\w*|has_node|emit_signal|connect'
                     r'|has_method|call_deferred|Input\.is_action\w*|add_to_group|is_in_group|ProjectSettings)\s*\('
                     r'|^\s*(extends|class_name|signal|@export|@onready)\b|res://|user://'),
    "ts": re.compile(r'^\s*(import|export \* from)\b|\bfrom\s+["\']|\brequire\(|\bconsole\.\w+\('
                     r'|throw new \w*Error|addEventListener\(|querySelector\w*\(|getElementById\(|data-testid'
                     r'|className=|\.classList\.'),
    "cpp": re.compile(r'^\s*#|\bUE_LOG\(|\bcheckf?\(|\bensure\w*\(|TEXT\("/|FName\(|StaticLoad\w*\('
                      r'|ConstructorHelpers|GetDefault<'),
}
WRAPPED = {
    "cs": re.compile(r'\b(GetLocalizedString\w*|LocalizedString|Localize\w*|Translate\w*|L10n\w*|Loc\.\w+)\s*\('),
    "gd": re.compile(r'\b(tr|tr_n|atr|atr_n)\s*\('),
    "ts": re.compile(r'(\bi18n\.t|\bt|\$t|\b__|formatMessage|\bi18next\.t)\s*\('),
    "cpp": re.compile(r'\b(LOCTEXT|NSLOCTEXT|INVTEXT)\s*\('),
}
BRACE_PH = r'\$\{[^}]*\}|\{[^{}]*\}'
PRINTF_PH = r'%(?:\d+\$)?[-+#0]*\d*(?:\.\d+)?[sdifgxXeEoc]'
PLACEHOLDER_BY_LANG = {
    "cs": re.compile(BRACE_PH),                      # string.Format / interpolation
    "gd": re.compile(BRACE_PH + "|" + PRINTF_PH),    # String.format and % formatting
    "ts": re.compile(BRACE_PH),                      # template literals / i18n braces
    "cpp": re.compile(BRACE_PH + "|" + PRINTF_PH),   # FText::Format braces and printf
}
RICH_TAG = re.compile(r'</?[a-zA-Z][^<>]*>|\[/?(?:b|i|u|s|color|size|font|url|center|right|wave|shake|rainbow)[^\]]*\]')
NON_PROSE = [
    re.compile(r'^[a-z0-9_.\-/:\\]+$'),                 # lowercase keys, paths, ids
    re.compile(r'^#?[0-9A-Fa-f]{3,8}$'),                 # colours / hex
    re.compile(r'://'),                                  # urls
    re.compile(r'^[A-Za-z][a-z0-9]*(?:[A-Z][a-z0-9]+)+$'),  # camelCase / PascalCase identifiers
    re.compile(r'^[A-Z0-9]+(?:_[A-Z0-9]+)+$'),           # CONSTANT_KEYS
    re.compile(r'^[A-Za-z]\d*$'),                        # format specifiers like N2, F1
]


def looks_like_prose(visible):
    t = visible.strip()
    if not re.search(r'[A-Za-zÀ-￿]', t):
        return False
    if any(p.search(t) for p in NON_PROSE):
        return False
    if " " in t or re.search(r'[!?.…:]$', t):
        return True
    if re.fullmatch(r"[A-Z][a-z'À-￿]{2,}", t):      # Settings, Continue
        return True
    if re.fullmatch(r"[A-Z][A-Z'!]{1,}", t):                  # OK, FIGHT
        return True
    return False


def is_test_path(rel_parts, name):
    if any(p.lower() in TEST_DIRS for p in rel_parts):
        return True
    return any(fnmatch.fnmatch(name, pat) for pat in TEST_FILE_PATTERNS)


def cap_for(rel, default_cap, rules):
    for pattern, n in rules:
        if fnmatch.fnmatch(rel, pattern) or fnmatch.fnmatch(os.path.basename(rel), pattern):
            return n
    return default_cap


def scan_file(path, rel, lang, args, rules):
    rows = []
    str_re, skip_re, wrap_re = STRING_RE[lang], SKIP_LINE[lang], WRAPPED[lang]
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
    except OSError as exc:
        print(f"skip {rel}: {exc}", file=sys.stderr)
        return rows
    in_block = False
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if lang != "gd":
            if in_block:
                if "*/" in s:
                    in_block = False
                continue
            if s.startswith("/*") and "*/" not in s:
                in_block = True
                continue
        if not s or s.startswith(COMMENT_PREFIX[lang]):
            continue
        if not args.all and skip_re.search(raw):
            continue
        line = raw
        if lang == "cs":
            line = re.sub(r"'(?:[^'\\\n]|\\.)'", "''", line)   # char literals such as '"'
        if '"""' in line:
            continue                                            # raw / triple-quoted: out of scope
        concat = bool(re.search(r'["\'`]\s*\+|\+\s*[$@]?["\'`]', line))
        for m in str_re.finditer(line):
            gd = m.groupdict()
            pre = (gd.get("pre") or "") + (gd.get("pre2") or "")
            if lang == "gd" and pre in ("&", "^"):
                continue                                        # StringName / NodePath
            text = gd.get("vbody") if gd.get("vbody") is not None else gd.get("body")
            if text is None:
                continue
            ph_re = PLACEHOLDER_BY_LANG[lang]
            visible = RICH_TAG.sub("", text)
            placeholders = ph_re.findall(visible)
            visible_len = len(ph_re.sub("", visible)) + args.placeholder_width * len(placeholders)
            probe = ph_re.sub("", visible) if placeholders else visible
            if len(visible.strip()) < args.min_len:
                continue
            if not args.all and not looks_like_prose(probe):
                continue
            wrapped = bool(wrap_re.search(line[:m.start()][-40:]))
            cap = cap_for(rel, args.cap, rules)
            flag = ""
            if cap:
                if visible_len > cap:
                    flag = "OVER"
                elif visible_len * args.expansion > cap:
                    flag = "TIGHT"
                else:
                    flag = "ok"
            rows.append({
                "location": f"{rel}:{i}", "file": rel, "line": i, "lang": lang, "text": text,
                "length": len(text), "visible_length": visible_len, "cap": cap or "",
                "cap_flag": flag, "placeholders": len(placeholders),
                "interp": "yes" if placeholders else "", "concat": "yes" if concat else "",
                "wrapped": "yes" if wrapped else "",
            })
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Inventory candidate player-facing string literals into a CSV "
                    "(file:line, text, length, UI-cap flag, localization smells).")
    ap.add_argument("roots", nargs="*", default=["."], help="folders or files to scan (default: .)")
    ap.add_argument("--ext", default=",".join(DEFAULT_EXTS),
                    help="comma-separated extensions (default: %(default)s; .cpp/.h also known)")
    ap.add_argument("--out", help="CSV path (default: stdout)")
    ap.add_argument("--cap", type=int, default=60, help="default character cap; 0 disables (default: 60)")
    ap.add_argument("--cap-rule", action="append", default=[], metavar="GLOB=N",
                    help="per-path cap, e.g. '*Button*=12'; repeatable; first match wins")
    ap.add_argument("--expansion", type=float, default=1.35,
                    help="expansion factor for the TIGHT flag (default: 1.35)")
    ap.add_argument("--placeholder-width", type=int, default=4,
                    help="characters counted per placeholder (default: 4)")
    ap.add_argument("--min-len", type=int, default=2, help="drop literals shorter than this (default: 2)")
    ap.add_argument("--include-tests", action="store_true", help="also scan test folders and files")
    ap.add_argument("--skip-dir", action="append", default=[], help="extra folder name to skip; repeatable")
    ap.add_argument("--all", action="store_true",
                    help="keep every literal (no prose heuristic, no skip-line filter)")
    ap.add_argument("--summary", action="store_true", help="print per-file counts and flag totals to stderr")
    args = ap.parse_args(argv)

    exts = {e if e.startswith(".") else "." + e for e in (x.strip() for x in args.ext.split(",")) if e}
    unknown = [e for e in exts if e not in LANG_BY_EXT]
    if unknown:
        ap.error(f"no language profile for {', '.join(sorted(unknown))}; known: {', '.join(sorted(LANG_BY_EXT))}")
    rules = []
    for r in args.cap_rule:
        if "=" not in r:
            ap.error(f"--cap-rule needs GLOB=N, got {r!r}")
        g, n = r.rsplit("=", 1)
        rules.append((g, int(n)))
    skip_dirs = DEFAULT_SKIP_DIRS | {d.lower() for d in args.skip_dir}

    rows = []
    for root in args.roots:
        if os.path.isfile(root):
            ext = os.path.splitext(root)[1]
            if ext in LANG_BY_EXT:
                rows += scan_file(root, root, LANG_BY_EXT[ext], args, rules)
            continue
        if not os.path.isdir(root):
            print(f"not found: {root}", file=sys.stderr)
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            rel_dir = os.path.relpath(dirpath, root)
            parts = [] if rel_dir == "." else rel_dir.split(os.sep)
            dirnames[:] = sorted(d for d in dirnames if d.lower() not in skip_dirs
                                 and (args.include_tests or d.lower() not in TEST_DIRS))
            for name in sorted(filenames):
                ext = os.path.splitext(name)[1]
                if ext not in exts:
                    continue
                if not args.include_tests and is_test_path(parts, name):
                    continue
                path = os.path.join(dirpath, name)
                rel = os.path.relpath(path, root)
                rows += scan_file(path, rel, LANG_BY_EXT[ext], args, rules)

    fields = ["location", "file", "line", "lang", "text", "length", "visible_length", "cap", "cap_flag",
              "placeholders", "interp", "concat", "wrapped"]
    out = open(args.out, "w", newline="", encoding="utf-8") if args.out else sys.stdout
    try:
        w = csv.DictWriter(out, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    finally:
        if args.out:
            out.close()

    over = sum(r["cap_flag"] == "OVER" for r in rows)
    tight = sum(r["cap_flag"] == "TIGHT" for r in rows)
    concat = sum(r["concat"] == "yes" for r in rows)
    wrapped = sum(r["wrapped"] == "yes" for r in rows)
    files = len({r["file"] for r in rows})
    print(f"{len(rows)} literals in {files} files; OVER {over}, TIGHT {tight}, concat {concat}, "
          f"wrapped {wrapped}" + (f" -> {args.out}" if args.out else ""), file=sys.stderr)
    if args.summary:
        counts = {}
        for r in rows:
            counts[r["file"]] = counts.get(r["file"], 0) + 1
        for f, n in sorted(counts.items(), key=lambda kv: -kv[1]):
            print(f"{n:6d}  {f}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
