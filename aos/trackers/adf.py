"""Jira Cloud's rich text (Atlassian Document Format, ADF) as plain Markdown.

Covers paragraphs, headings, lists, code blocks, quotes, rules, tables, panels, expands, mentions, emoji
(as their :shortName: text, never emoji characters), cards, media and the text marks. A node it does not
know becomes its text content. A null, empty or odd document gives "". Deep nesting never raises: below
MAX_DEPTH a node is flattened to its text with a loop, not recursion."""
import datetime

MAX_DEPTH = 40
MAX_NODES = 20000            # a document bigger than this is cut, not walked to the end


def to_markdown(doc):
    """Markdown for an ADF document (a dict), or the text itself when Jira sent a plain string."""
    if isinstance(doc, str):
        return doc.strip()
    if not isinstance(doc, dict):
        return ""
    budget = [MAX_NODES]
    try:
        out = _blocks(doc.get("content") if doc.get("type") == "doc" else [doc], 0, budget)
    except RecursionError:           # belt and braces: the depth cap should always get there first
        out = plain(doc)
    return _tidy(out)


def plain(node):
    """All the text inside a node, by loop (safe for any nesting)."""
    out, stack, seen = [], [node], 0
    while stack and seen < MAX_NODES:
        n = stack.pop()
        seen += 1
        if isinstance(n, list):
            stack.extend(reversed(n))
        elif isinstance(n, dict):
            t = _leaf_text(n)
            if t is not None:
                out.append(t)
            else:
                stack.extend(reversed(n.get("content") or []))
                if n.get("type") in ("paragraph", "heading", "listItem", "tableRow", "codeBlock"):
                    stack.append({"type": "text", "text": "\n"})
    return "".join(out)


def _leaf_text(n):
    t = n.get("type")
    a = n.get("attrs") if isinstance(n.get("attrs"), dict) else {}
    if t == "text":
        return str(n.get("text") or "")
    if t == "hardBreak":
        return "\n"
    if t == "mention":
        return str(a.get("text") or "@user")
    if t == "emoji":
        return str(a.get("shortName") or "")
    if t in ("inlineCard", "blockCard", "embedCard"):
        return _card_url(a)
    if t in ("media", "mediaInline"):
        return _media(a)
    if t == "status":
        return str(a.get("text") or "")
    if t == "date":
        return _date(a.get("timestamp"))
    return None


def _tidy(text):
    lines = [ln.rstrip() for ln in str(text).replace("\r\n", "\n").split("\n")]
    out, blank = [], 0
    for ln in lines:
        blank = blank + 1 if not ln else 0
        if blank <= 1:
            out.append(ln)
    return "\n".join(out).strip()


def _attrs(n):
    a = n.get("attrs")
    return a if isinstance(a, dict) else {}


def _kids(n):
    c = n.get("content")
    return [x for x in c if isinstance(x, dict)] if isinstance(c, list) else []


def _card_url(a):
    d = a.get("data") if isinstance(a.get("data"), dict) else {}
    return str(a.get("url") or d.get("url") or d.get("@id") or "")


def _media(a):
    name = a.get("alt") or a.get("fileName") or a.get("name") or ("image" if a.get("type") == "file" else "file")
    return f"[attachment: {name}]"


def _date(ts):
    try:
        return datetime.datetime.fromtimestamp(int(ts) / 1000, datetime.timezone.utc).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _fence_for(text):
    run = cur = 0
    for ch in text:
        cur = cur + 1 if ch == "`" else 0
        run = max(run, cur)
    return "`" * max(3, run + 1)


def _blocks(nodes, depth, budget, sep="\n\n"):
    parts = []
    for n in nodes if isinstance(nodes, list) else []:
        if not isinstance(n, dict):
            continue
        s = _block(n, depth, budget)
        if s:
            parts.append(s)
    return sep.join(parts)


def _block(n, depth, budget):
    budget[0] -= 1
    if budget[0] < 0:
        return ""
    if depth > MAX_DEPTH:
        return plain(n)
    t = n.get("type")
    kids = _kids(n)
    a = _attrs(n)
    if t == "paragraph":
        return _inline(kids, depth, budget)
    if t == "heading":
        lvl = a.get("level") if isinstance(a.get("level"), int) else 1
        return "#" * min(max(lvl, 1), 6) + " " + _inline(kids, depth, budget).replace("\n", " ")
    if t in ("bulletList", "orderedList", "taskList"):
        return _list(n, depth, budget)
    if t == "codeBlock":
        body = plain(kids)
        f = _fence_for(body)
        return f"{f}{a.get('language') or ''}\n{body}\n{f}"
    if t == "blockquote":
        return _quote(_blocks(kids, depth + 1, budget))
    if t == "rule":
        return "---"
    if t == "table":
        return _table(kids, depth, budget)
    if t == "panel":
        label = str(a.get("panelType") or "info").capitalize()
        return _quote(f"**{label}:** " + _blocks(kids, depth + 1, budget))
    if t in ("expand", "nestedExpand"):
        title = str(a.get("title") or "").strip()
        body = _blocks(kids, depth + 1, budget)
        return (f"**{title}**\n\n" if title else "") + body
    if t in ("mediaSingle", "mediaGroup", "layoutSection", "layoutColumn", "doc", "multiBodiedExtension",
             "bodiedExtension", "extensionFrame"):
        return _blocks(kids, depth + 1, budget)
    if t in ("media", "blockCard", "embedCard"):
        return _inline([n], depth, budget)
    if t in ("text", "mention", "emoji", "inlineCard", "hardBreak", "status", "date", "mediaInline"):
        return _inline([n], depth, budget)
    return plain(n).strip()           # an unknown node: its text content


def _inline(nodes, depth, budget):
    out = []
    for n in nodes if isinstance(nodes, list) else []:
        if not isinstance(n, dict):
            continue
        budget[0] -= 1
        if budget[0] < 0:
            break
        t = n.get("type")
        if t == "text":
            out.append(_marked(str(n.get("text") or ""), n.get("marks")))
        elif t == "hardBreak":
            out.append("\n")
        elif t in ("mention", "emoji", "inlineCard", "blockCard", "embedCard", "media", "mediaInline", "status",
                   "date"):
            out.append(_leaf_text(n) or "")
        elif depth > MAX_DEPTH:
            out.append(plain(n))
        else:
            out.append(_inline(_kids(n), depth + 1, budget) if _kids(n) else plain(n))
    return "".join(out)


def _marked(text, marks):
    if not text:
        return ""
    ms = [m for m in marks if isinstance(m, dict)] if isinstance(marks, list) else []
    kinds = {m.get("type"): m for m in ms}
    if "code" in kinds:
        f = "`" * _tick_len(text)
        text = f"{f}{text}{f}" if text.strip("`") == text else f"{f} {text} {f}"
    if "em" in kinds:
        text = f"*{text}*"
    if "strong" in kinds:
        text = f"**{text}**"
    if "strike" in kinds:
        text = f"~~{text}~~"
    if "link" in kinds:
        href = str(_attrs(kinds["link"]).get("href") or "")
        if href:
            text = f"[{text}]({href})"
    return text


def _tick_len(text):
    run = cur = 0
    for ch in text:
        cur = cur + 1 if ch == "`" else 0
        run = max(run, cur)
    return run + 1 if run else 1


def _quote(text):
    return "\n".join("> " + ln if ln else ">" for ln in text.split("\n"))


def _list(n, depth, budget):
    kind = n.get("type")
    a = _attrs(n)
    start = a.get("order") if isinstance(a.get("order"), int) else 1
    lines = []
    for i, item in enumerate(_kids(n)):
        if kind == "orderedList":
            mark = f"{start + i}. "
        elif kind == "taskList" or item.get("type") == "taskItem":
            done = _attrs(item).get("state") == "DONE"
            mark = "- [x] " if done else "- [ ] "
        else:
            mark = "- "
        if depth + 1 > MAX_DEPTH:
            body = plain(item).strip()
        elif item.get("type") == "taskItem":
            body = _inline(_kids(item), depth + 1, budget)
        else:
            body = _blocks(_kids(item), depth + 1, budget, "\n")
        pad = " " * len(mark)
        first, *rest = (body.split("\n") or [""])
        lines.append(mark + first)
        lines += [(pad + ln) if ln else "" for ln in rest]
    return "\n".join(lines)


def _table(rows, depth, budget):
    grid = []
    for r in rows:
        if r.get("type") != "tableRow":
            continue
        cells = []
        for c in _kids(r):
            txt = _blocks(_kids(c), depth + 1, budget) if depth + 1 <= MAX_DEPTH else plain(c)
            cells.append(" ".join(txt.split()).replace("|", "\\|"))
        grid.append(cells)
    if not grid:
        return ""
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    lines = ["| " + " | ".join(grid[0]) + " |", "|" + " --- |" * width]
    lines += ["| " + " | ".join(r) + " |" for r in grid[1:]]
    return "\n".join(lines)
