"""The Ko-fi support link: one plain link in the dashboard's top bar, opening in the person's own browser,
with nothing loaded from Ko-fi, and the README line about it. Run: python tests/test_support_link.py"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INDEX = os.path.join(ROOT, "aos", "static", "index.html")
README = os.path.join(ROOT, "README.md")

URL = "https://ko-fi.com/guythreepwood646"
TITLE = "Opens ko-fi.com in your browser"
README_LINE = ("AOS is free. If it is useful to you, you can [support it on Ko-fi](" + URL + "). "
               "It is optional, and nothing in AOS depends on it.")


def check(html, readme):
    """Return a list of problems; an empty list means the link is as specified."""
    problems = []
    anchors = re.findall(r"<a\b[^>]*>", html)
    kofi = [a for a in anchors if "ko-fi.com" in a]
    if len(kofi) != 1:
        problems.append(f"expected exactly one ko-fi <a> link, found {len(kofi)}")
    for a in kofi:
        if f'href="{URL}"' not in a:
            problems.append("ko-fi link has the wrong href")
        if 'target="_blank"' not in a:
            problems.append('ko-fi link lacks target="_blank"')
        if 'rel="noopener noreferrer"' not in a:
            problems.append('ko-fi link lacks rel="noopener noreferrer"')
        if f'title="{TITLE}"' not in a:
            problems.append("ko-fi link lacks the title")
    # The link is in the top bar (the header), not elsewhere on the page.
    header = re.search(r"<header>(.*?)</header>", html, re.S)
    if not header or not any("ko-fi.com" in a for a in re.findall(r"<a\b[^>]*>", header.group(1))):
        problems.append("ko-fi link is not inside the <header> top bar")
    if re.search(r"<script[^>]*ko-fi|<iframe[^>]*ko-fi|<img[^>]*ko-fi", html, re.I):
        problems.append("something from ko-fi is loaded (script, iframe or image)")
    if README_LINE not in readme:
        problems.append("README 'What it costs' line is missing or changed")
    return problems


def main():
    with open(INDEX, encoding="utf-8") as f:
        html = f.read()
    with open(README, encoding="utf-8") as f:
        readme = f.read()
    problems = check(html, readme)
    for p in problems:
        print("FAIL:", p)
    if problems:
        sys.exit(1)
    print("support link: ok")


def test_support_link_matches_spec():
    with open(INDEX, encoding="utf-8") as f:
        html = f.read()
    with open(README, encoding="utf-8") as f:
        readme = f.read()
    assert check(html, readme) == []


if __name__ == "__main__":
    main()
