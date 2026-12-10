#!/usr/bin/env python3
"""WCAG 2.x contrast ratio between two colours, or between two pixels in a screenshot.

Usage:
  python contrast_sample.py '#F4E9D2' '#E6533C'
  python contrast_sample.py shot.png 120,340 140,352      # x,y of a text pixel and a background pixel
Standard WCAG 2.x relative-luminance formula, so numbers in the
report match any WCAG-based gate the project runs. Thresholds: 4.5:1 body text, 3:1 large text
(>= 18 pt or 14 pt bold) and non-text UI (WCAG 1.4.3 / 1.4.11).
"""
import sys

def srgb_to_lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

def luminance(rgb):
    r, g, b = (srgb_to_lin(x) for x in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b

def ratio(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)

def parse_hex(s):
    s = s.lstrip('#'); return tuple(int(s[i:i+2], 16) for i in (0, 2, 4))

def main(argv):
    if len(argv) == 2 and argv[0].startswith('#'):
        a, b = parse_hex(argv[0]), parse_hex(argv[1])
    elif len(argv) == 3:
        from PIL import Image
        im = Image.open(argv[0]).convert('RGB')
        a = im.getpixel(tuple(int(v) for v in argv[1].split(',')))
        b = im.getpixel(tuple(int(v) for v in argv[2].split(',')))
    else:
        print(__doc__); return 0
    r = ratio(a, b)
    verdict = 'AA body' if r >= 4.5 else 'AA large/graphics' if r >= 3 else 'FAIL'
    print(f'{a} vs {b}: {r:.2f}:1  {verdict}')
    return 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
