#!/usr/bin/env python3
"""Inventory every literal colour in a codebase: a frequency table with file:line locations.

Usage: python color_inventory.py <root> [<root> ...] [--tokens FILE ...] [--ext .cs,.unity,...]
                                 [--format md|tsv] [--max-locs 8] [--min-count 1] [--no-yaml]

Finds, in source, scene and YAML/asset files:
  - hex colours: #RGB, #RGBA, #RRGGBB, #RRGGBBAA (not HTML entities like &#123;)
  - Color(r, g, b[, a]) with 0..1 floats (Unity C#, Godot GDScript), Color32(...) / Color8(...) with 0..255 bytes
  - Unity YAML colours: {r: 1, g: 0.5, b: 0.2, a: 1} (m_Color, m_fontColor, material properties)
Numeric literals are normalised to #RRGGBB (plus AA when alpha is not opaque) so the same colour written
three ways counts once. Calls whose arguments are variables or HDR (>1) are listed verbatim as 'expr'.

--tokens FILE marks each colour as a token (exact match against every colour found in FILE, e.g. a
DTCG .tokens.json, a DESIGN.md or a C# token class; FILE itself is excluded from the counts) and, for
the rest, names the nearest token and its OKLab distance (x100; under ~2 is usually a near-duplicate,
a likely drift candidate rather than a new colour). No dependencies beyond Python 3.8.
"""
import os, re, sys

DEFAULT_EXT = ('.cs .shader .hlsl .cginc .uss .uxml .css .scss .less .js .jsx .ts .tsx .vue .html .svg '
               '.gd .tscn .tres .gdshader .cpp .h .hpp .swift .kt .java .dart .lua .py .json .xml '
               '.unity .prefab .asset .mat .controller .anim .yaml .yml .md .ini .cfg').split()
SKIP_DIRS = {'.git', 'Library', 'Temp', 'Logs', 'obj', 'bin', 'Build', 'Builds', 'node_modules',
             '.godot', '.import', 'Intermediate', 'Saved', 'DerivedDataCache', '__pycache__', '.venv'}
MAX_BYTES = 8 * 1024 * 1024

HEX_RE = re.compile(r'(?<![\w&#])#([0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}|[0-9A-Fa-f]{4}|[0-9A-Fa-f]{3})(?![\w])')
CALL_RE = re.compile(r'\b(Color32|Color8|Color)\s*\(([^()]*)\)')
YAML_RE = re.compile(r'\{\s*r:\s*([-\d.eE]+),\s*g:\s*([-\d.eE]+),\s*b:\s*([-\d.eE]+)(?:,\s*a:\s*([-\d.eE]+))?\s*\}')
NUM_RE = re.compile(r'^\s*(-?\d+(?:\.\d*)?(?:[eE]-?\d+)?|-?\.\d+)[fFdDmM]?\s*$')


def to_hex(rgba, scale):
    """rgba: numbers on a 0..scale range -> '#RRGGBB' or '#RRGGBBAA'; None if out of range."""
    vals = [v / scale for v in rgba]
    if any(v < 0 or v > 1 for v in vals):
        return None
    b = [round(v * 255) for v in vals]
    s = '#' + ''.join('%02X' % x for x in b[:3])
    if len(b) == 4 and b[3] != 255:
        s += '%02X' % b[3]
    return s


def norm_hex(h):
    h = h.upper()
    if len(h) in (3, 4):
        h = ''.join(c * 2 for c in h)
    if len(h) == 8 and h.endswith('FF'):
        h = h[:6]
    return '#' + h


def parse_call(name, args):
    if args.strip().startswith(('"', "'")) or not args.strip():
        return None  # string form (caught by HEX_RE) or empty constructor
    parts = args.split(',')
    nums = []
    for p in parts:
        m = NUM_RE.match(p)
        if not m:
            return 'expr:%s(%s)' % (name, ' '.join(args.split()))
        nums.append(float(m.group(1)))
    if len(nums) not in (3, 4):
        return 'expr:%s(%s)' % (name, ' '.join(args.split()))
    h = to_hex(nums, 255.0 if name in ('Color32', 'Color8') else 1.0)
    return h or 'expr:%s(%s)' % (name, ' '.join(args.split()))


def scan_text(text, yaml_ok):
    """Yield (line_no, colour_key, kind) for every colour literal in text."""
    for ln, line in enumerate(text.splitlines(), 1):
        for m in HEX_RE.finditer(line):
            yield ln, norm_hex(m.group(1)), 'hex'
        for m in CALL_RE.finditer(line):
            key = parse_call(m.group(1), m.group(2))
            if key:
                yield ln, key, m.group(1)
        if yaml_ok:
            for m in YAML_RE.finditer(line):
                nums = [float(x) for x in m.groups() if x is not None]
                key = to_hex(nums, 1.0) or 'expr:{r,g,b} HDR ' + ','.join(m.groups('1'))
                yield ln, key, 'yaml'


def walk(roots, exts):
    for root in roots:
        if os.path.isfile(root):
            yield root
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith('.')]
            for f in files:
                if os.path.splitext(f)[1].lower() in exts:
                    yield os.path.join(d, f)


def read(path):
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            return fh.read()
    except OSError:
        return None


# --- OKLab distance (Ottosson 2020 matrices) for nearest-token lookup ---
def _lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def oklab(h):
    r, g, b = (_lin(int(h[i:i + 2], 16)) for i in (1, 3, 5))
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(oklab(a), oklab(b))) ** 0.5 * 100


def main(argv):
    roots, tokens, exts, fmt, max_locs, min_count, yaml_ok = [], [], set(DEFAULT_EXT), 'md', 8, 1, True
    it = iter(argv)
    for a in it:
        if a in ('-h', '--help'):
            print(__doc__); return 0
        elif a == '--tokens': tokens.append(next(it))
        elif a == '--ext': exts = {e if e.startswith('.') else '.' + e for e in next(it).split(',')}
        elif a == '--format': fmt = next(it)
        elif a == '--max-locs': max_locs = int(next(it))
        elif a == '--min-count': min_count = int(next(it))
        elif a == '--no-yaml': yaml_ok = False
        else: roots.append(a)
    if not roots:
        print(__doc__); return 1

    token_set, token_paths = set(), {os.path.abspath(t) for t in tokens}
    for t in tokens:
        text = read(t) or ''
        token_set.update(k for _, k, _ in scan_text(text, True) if k.startswith('#'))

    hits = {}  # key -> list of (path, line, kind)
    for path in walk(roots, exts):
        if os.path.abspath(path) in token_paths:
            continue
        text = read(path)
        if text is None:
            continue
        for ln, key, kind in scan_text(text, yaml_ok):
            hits.setdefault(key, []).append((os.path.relpath(path), ln, kind))

    rows = sorted(((k, v) for k, v in hits.items() if len(v) >= min_count), key=lambda kv: (-len(kv[1]), kv[0]))
    solid = [h for h in token_set if len(h) in (7, 9)]
    sep = '\t' if fmt == 'tsv' else ' | '
    head = ['colour', 'count', 'files', 'kinds', 'token', 'nearest token (dE)', 'locations']
    print(sep.join(head) if fmt == 'tsv' else '| ' + sep.join(head) + ' |')
    if fmt != 'tsv':
        print('|' + '---|' * len(head))
    for key, locs in rows:
        files = len({p for p, _, _ in locs})
        kinds = ','.join(sorted({k for _, _, k in locs}))
        is_tok = 'yes' if key in token_set else ('' if not token_set else 'no')
        near = ''
        if token_set and key.startswith('#') and key not in token_set and solid:
            best = min(solid, key=lambda t: dist(key[:7], t[:7]))
            near = '%s (%.1f)' % (best, dist(key[:7], best[:7]))
        shown = ', '.join('%s:%d' % (p, l) for p, l, _ in locs[:max_locs])
        if len(locs) > max_locs:
            shown += ', +%d more' % (len(locs) - max_locs)
        cells = [key.replace('|', '/'), str(len(locs)), str(files), kinds, is_tok, near, shown]
        print(sep.join(cells) if fmt == 'tsv' else '| ' + sep.join(cells) + ' |')
    total = sum(len(v) for _, v in rows)
    print('\n%d distinct colours, %d occurrences%s' % (len(rows), total,
          (', %d token colours loaded' % len(token_set)) if tokens else ''), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
