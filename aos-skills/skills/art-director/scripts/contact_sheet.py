#!/usr/bin/env python3
"""Tile screenshots into a labelled contact sheet.

Usage: python contact_sheet.py <out.png> <shot1.png> [<shot2.png> ...] [--cols 4] [--width 360]
Each tile is scaled to --width pixels wide and labelled with its file name, so a reviewer can
compare every screen at one size on one page. Requires Pillow (pip install pillow).
"""
import sys, os
from PIL import Image, ImageDraw

def main(argv):
    cols, width, files, out = 4, 360, [], None
    it = iter(argv)
    for a in it:
        if a == '--cols': cols = int(next(it))
        elif a == '--width': width = int(next(it))
        elif out is None: out = a
        else: files.append(a)
    if not out or not files:
        print(__doc__); return 0
    tiles = []
    for f in files:
        im = Image.open(f).convert('RGB')
        h = round(im.height * width / im.width)
        tiles.append((os.path.basename(f), im.resize((width, h), Image.LANCZOS)))
    th = max(t.height for _, t in tiles) + 22
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * (width + 12) + 12, rows * (th + 12) + 12), (30, 30, 30))
    d = ImageDraw.Draw(sheet)
    for i, (name, t) in enumerate(tiles):
        x = 12 + (i % cols) * (width + 12); y = 12 + (i // cols) * (th + 12)
        sheet.paste(t, (x, y + 20)); d.text((x, y + 4), name[:48], fill=(230, 230, 230))
    sheet.save(out); print('wrote', out, sheet.size)
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
