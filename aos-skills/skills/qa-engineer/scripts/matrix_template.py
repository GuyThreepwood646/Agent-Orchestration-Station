#!/usr/bin/env python3
"""Emit a QA coverage-matrix skeleton (markdown) from surfaces and check types.

Usage:
  python3 matrix_template.py --surfaces "Sign in,Checkout,Settings,Admin: users" [--checks "Function,Boundary,..."]
  python3 matrix_template.py --json plan.json [--charters] [--out qa-plan.md]
  python3 matrix_template.py --list-presets

Rows are surfaces (every screen, route, feature, mode, overlay, dialog and state).
Columns are check types. With no --checks, the "qa" preset is used; --preset game adds game columns.
JSON shape: {"title": "...", "surfaces": ["A", {"name": "B", "note": "..."}],
             "checks": ["..."] or "preset": "qa", "min_rows": 20, "min_cols": 8}
Pass --json - to read the JSON from stdin.
Standard library only. Warnings about minimum size go to stderr; --strict turns them into exit code 1.
"""
import argparse
import json
import sys

PRESETS = {
    # SFDIPOT product elements (HTSM) as columns.
    "sfdipot": ["Structure", "Function", "Data", "Interfaces", "Platform", "Operations", "Time"],
    # Default QA columns for any product: function, boundary, state, timing, persistence, UI, compliance.
    "qa": [
        "Function/rules",
        "Boundary",
        "State/flow",
        "Timing/input",
        "Interruption",
        "Persistence",
        "Layout/sizes",
        "Console/errors",
        "Claims",
        "Accessibility",
        "Localization",
        "Compliance",
    ],
    # Game projects: the qa columns plus game test types (see references/game-test-types.md).
    "game": [
        "Function/rules",
        "Boundary",
        "State/flow",
        "Timing/input spam",
        "Interruption",
        "Persistence",
        "Layout/sizes",
        "Console/errors",
        "Claims",
        "Accessibility",
        "Localization",
        "Compliance",
        "Sound",
        "Controllers",
        "Netcode",
        "Monetization",
    ],
    # A narrower set for a single-feature or regression pass.
    "scoped": ["Function/rules", "Boundary", "State/flow", "Interruption", "Persistence", "Console/errors"],
}

LEGEND = (
    "Cell legend: `.` undecided, `P` planned, `x` done/clean, `F:<ID>` done with finding, "
    "`-` n/a (reason in Notes), `?` could not test (reason in Notes)."
)


def split_list(text):
    return [item.strip() for item in text.split(",") if item.strip()]


def md_escape(text):
    return str(text).replace("|", "\\|")


def load_json(path):
    if path == "-":
        data = json.load(sys.stdin)
    else:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    surfaces = []
    for entry in data.get("surfaces", []):
        if isinstance(entry, dict):
            surfaces.append((entry.get("name", ""), entry.get("note", "")))
        else:
            surfaces.append((str(entry), ""))
    checks = data.get("checks")
    if not checks and data.get("preset"):
        checks = PRESETS.get(data["preset"])
        if checks is None:
            sys.exit("unknown preset in JSON: %s (known: %s)" % (data["preset"], ", ".join(PRESETS)))
    return data.get("title"), surfaces, checks, data.get("min_rows"), data.get("min_cols")


def build(title, surfaces, checks, charters):
    lines = ["# %s" % (title or "Coverage matrix"), "", LEGEND, ""]
    header = ["#", "Surface"] + [md_escape(c) for c in checks] + ["Notes"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join(["---"] * len(header)) + "|")
    for index, (name, note) in enumerate(surfaces, start=1):
        row = [str(index), md_escape(name)] + ["."] * len(checks) + [md_escape(note)]
        lines.append("| " + " | ".join(row) + " |")
    cells = len(surfaces) * len(checks)
    lines += ["", "Size: %d surfaces x %d check types = %d cells." % (len(surfaces), len(checks), cells)]
    if charters:
        lines += ["", "## Charters", ""]
        for index, (name, _note) in enumerate(surfaces, start=1):
            lines.append(
                "%d. Explore %s with <resources: inputs, states, sizes, network preset> "
                "to discover <information: risk this charter targets>." % (index, name)
            )
    lines += [
        "",
        "## Session log",
        "",
        "| Session | Charter | Budget | Test/Bug/Setup % | Findings | Next charter |",
        "|---|---|---|---|---|---|",
        "",
    ]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--surfaces", help="comma-separated surfaces (rows)")
    parser.add_argument("--checks", help="comma-separated check types (columns)")
    parser.add_argument("--preset", choices=sorted(PRESETS), help="column preset when --checks is not given (default: qa; game adds game columns)")
    parser.add_argument("--json", help="JSON file (or - for stdin) with title, surfaces, checks or preset, min_rows, min_cols")
    parser.add_argument("--title", help="matrix title")
    parser.add_argument("--charters", action="store_true", help="append one charter stub per surface")
    parser.add_argument("--min-rows", type=int, default=None, help="warn below this many surfaces (default 20)")
    parser.add_argument("--min-cols", type=int, default=None, help="warn below this many check types (default 8)")
    parser.add_argument("--strict", action="store_true", help="exit 1 when below a minimum")
    parser.add_argument("--out", help="write to this file instead of stdout")
    parser.add_argument("--list-presets", action="store_true", help="print the column presets and exit")
    args = parser.parse_args(argv)

    if args.list_presets:
        for name, cols in PRESETS.items():
            print("%s: %s" % (name, ", ".join(cols)))
        return 0
    if not args.surfaces and not args.json:
        parser.print_help()
        return 0

    title, surfaces, checks, min_rows, min_cols = None, [], None, None, None
    if args.json:
        title, surfaces, checks, min_rows, min_cols = load_json(args.json)
    if args.surfaces:
        surfaces += [(name, "") for name in split_list(args.surfaces)]
    if args.checks:
        checks = split_list(args.checks)
    if not checks:
        checks = PRESETS[args.preset or "qa"]
    title = args.title or title
    min_rows = args.min_rows if args.min_rows is not None else (min_rows if min_rows is not None else 20)
    min_cols = args.min_cols if args.min_cols is not None else (min_cols if min_cols is not None else 8)

    if not surfaces:
        sys.exit("no surfaces given")
    below = []
    if len(surfaces) < min_rows:
        below.append("%d surfaces < minimum %d; add rows for every screen, route, mode or state from recon" % (len(surfaces), min_rows))
    if len(checks) < min_cols:
        below.append("%d check types < minimum %d; add columns (see the reference for your project type)" % (len(checks), min_cols))
    for message in below:
        print("warning: %s, or state in the plan why the pass is scoped." % message, file=sys.stderr)

    text = build(title, surfaces, checks, args.charters)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        sys.stdout.write(text)
    return 1 if (below and args.strict) else 0


if __name__ == "__main__":
    sys.exit(main())
