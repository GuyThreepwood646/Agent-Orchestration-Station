"""Jira Cloud (REST v3, ADF descriptions, basic auth with an email and an API token).

Settings. App settings (.aos-app.json, git-ignored), "jira": base_url, email, token (the AOS_JIRA_TOKEN
environment variable stands in for an empty token). Project config, "jira": see PROJECT_DEFAULTS.
The token is sent only as the Authorization header of a request to the site and appears nowhere else: not
in a reason, a ticket file or the plan block.

AOS_JIRA_API, if set, replaces the site as the address requests go to (tests point it at a fake server on
127.0.0.1); links in a goal are still matched against base_url."""
import base64
import copy
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request

from . import (Ref, Ticket, Tracker, TrackerError, R_BAD, R_NO_ACCESS, R_NOT_FOUND, R_NOT_SET_UP, R_RATE,
               R_SIGNED_OUT, R_TIMEOUT)
from .adf import to_markdown

TIMEOUT = 15                       # seconds per request
MAX_BODY = 8 * 1024 * 1024         # a reply bigger than this is a bad reply
FIELDS = ("summary", "description", "status", "issuetype", "priority", "labels", "parent", "subtasks",
          "issuelinks", "attachment", "comment")

PROJECT_DEFAULTS = {"enabled": True, "project_keys": [], "acceptance_field": "", "comments": 5, "children": 25,
                    "budget_chars": 8000}
APP_DEFAULTS = {"base_url": "", "email": "", "token": ""}

KEY = r"[A-Z][A-Z0-9_]+-[0-9]+"
_URL = re.compile(r"https?://[^\s<>\"'\\)\]]+", re.I)
_BARE = re.compile(r"(?<![A-Za-z0-9_\-/.])(" + KEY + r")(?![A-Za-z0-9_])")
_KEY_FULL = re.compile("^" + KEY + "$")
_CODE = re.compile(r"(`{3,}).*?\1|`[^`\n]*`", re.S)
_BROWSE = re.compile(r"^/browse/(" + KEY + r")/?$", re.I)


# ------------------------------------------------------------------------------------------ settings
def _num(v, default, lo, hi):
    if isinstance(v, bool):
        return default
    try:
        n = float(v)
    except (TypeError, ValueError):
        return default
    return int(n) if n == n and lo <= n <= hi else default


def normalize_project(raw):
    """The project config's jira section with every value of the right type and within bounds."""
    raw = raw if isinstance(raw, dict) else {}
    d = PROJECT_DEFAULTS
    keys = raw.get("project_keys")
    keys = [str(k).strip().upper() for k in keys] if isinstance(keys, list) else []
    af = raw.get("acceptance_field")
    af = af.strip() if isinstance(af, str) else ""
    return {"enabled": bool(raw.get("enabled", d["enabled"])),
            "project_keys": [k for k in dict.fromkeys(keys) if re.fullmatch(r"[A-Z][A-Z0-9_]+", k)],
            "acceptance_field": af if re.fullmatch(r"customfield_\d{1,9}", af) else "",
            "comments": _num(raw.get("comments"), d["comments"], 0, 50),
            "children": _num(raw.get("children"), d["children"], 0, 100),
            "budget_chars": _num(raw.get("budget_chars"), d["budget_chars"], 1000, 100000)}


def normalize_app(raw):
    """The app settings' jira section: three strings. The base URL has no trailing slash."""
    raw = raw if isinstance(raw, dict) else {}
    out = {k: (raw.get(k).strip() if isinstance(raw.get(k), str) else "") for k in APP_DEFAULTS}
    out["base_url"] = out["base_url"].rstrip("/")
    return out


def default_project():
    return copy.deepcopy(PROJECT_DEFAULTS)


# -------------------------------------------------------------------------------------------- tracker
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would resend the Authorization header to wherever it points: refuse it instead."""

    def redirect_request(self, *a, **k):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class JiraTracker(Tracker):
    name = "jira"

    def __init__(self, app_cfg, project_cfg):
        self.app = normalize_app((app_cfg or {}).get("jira"))
        self.project = normalize_project((project_cfg or {}).get("jira"))
        self.token = self.app["token"] or os.environ.get("AOS_JIRA_TOKEN", "").strip()

    # -- setup
    def configured(self):
        u = urllib.parse.urlsplit(self.app["base_url"])
        return bool(self.project["enabled"] and u.scheme == "https" and u.hostname
                    and self.app["email"] and self.token)

    def secrets(self):
        return [self.token]

    def _api_root(self):
        return (os.environ.get("AOS_JIRA_API") or self.app["base_url"]).rstrip("/")

    # -- detection
    def find_refs(self, text):
        if not self.configured() or not isinstance(text, str):
            return []
        base = urllib.parse.urlsplit(self.app["base_url"])
        found = []                                   # (position, key)
        masked = text
        for m in _URL.finditer(text):
            masked = masked[:m.start()] + " " * (m.end() - m.start()) + masked[m.end():]
            url = m.group(0).rstrip(".,;:!?")
            u = urllib.parse.urlsplit(url)
            if (u.hostname or "").lower() != (base.hostname or "").lower():
                continue                             # a link on another site: its keys are not ours
            hit = _BROWSE.match(u.path)
            if hit:
                found.append((m.start(), hit.group(1).upper()))
            for sel in urllib.parse.parse_qs(u.query).get("selectedIssue", []):
                if _KEY_FULL.match(sel.upper()):
                    found.append((m.start(), sel.upper()))
        prefixes = self.project["project_keys"]
        if prefixes:
            for m in _CODE.finditer(masked):         # keys written as code are not tickets named for AOS
                masked = masked[:m.start()] + " " * (m.end() - m.start()) + masked[m.end():]
            for m in _BARE.finditer(masked):
                if m.group(1).rsplit("-", 1)[0] in prefixes:
                    found.append((m.start(), m.group(1)))
        seen, refs = set(), []
        for _, key in sorted(found):
            if key not in seen:
                seen.add(key)
                refs.append(Ref("jira", key, f"{self.app['base_url']}/browse/{key}"))
        return refs

    # -- check (Settings' Test button)
    def check(self):
        """{"ok": True, "name": the account's display name} or {"ok": False, "reason": an R_ text}."""
        if not self.configured():
            return {"ok": False, "reason": R_NOT_SET_UP}
        try:
            data = self._get("/rest/api/3/myself", {})
        except TrackerError as e:
            return {"ok": False, "reason": e.reason}
        return {"ok": True, "name": _s(data.get("displayName"))}

    # -- fetch
    def _auth(self):
        raw = f"{self.app['email']}:{self.token}".encode("utf-8")
        return "Basic " + base64.b64encode(raw).decode("ascii")

    def _get(self, path, query):
        url = self._api_root() + path + "?" + urllib.parse.urlencode(query)
        req = urllib.request.Request(url, headers={"Authorization": self._auth(), "Accept": "application/json",
                                                   "User-Agent": "AOS"})
        try:
            with _OPENER.open(req, timeout=TIMEOUT) as r:
                body = r.read(MAX_BODY + 1)
        except urllib.error.HTTPError as e:
            raise TrackerError({401: R_SIGNED_OUT, 403: R_NO_ACCESS, 404: R_NOT_FOUND, 429: R_RATE}.get(e.code, R_BAD),
                               e.code) from None
        except (socket.timeout, TimeoutError):
            raise TrackerError(R_TIMEOUT) from None
        except urllib.error.URLError as e:
            raise TrackerError(R_TIMEOUT if isinstance(e.reason, (socket.timeout, TimeoutError)) else R_BAD) from None
        except (OSError, ValueError):
            raise TrackerError(R_BAD) from None
        if len(body) > MAX_BODY:
            raise TrackerError(R_BAD)
        try:
            data = json.loads(body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise TrackerError(R_BAD) from None
        if not isinstance(data, dict):
            raise TrackerError(R_BAD)
        return data

    def fetch(self, ref):
        if not self.configured():
            raise TrackerError(R_NOT_SET_UP)
        if not _KEY_FULL.match(ref.key):
            raise TrackerError(R_NOT_FOUND)
        fields = list(FIELDS)
        af = self.project["acceptance_field"]
        if af:
            fields.append(af)
        data = self._get(f"/rest/api/3/issue/{ref.key}", {"fields": ",".join(fields)})
        f = data.get("fields")
        if not isinstance(f, dict):
            raise TrackerError(R_BAD)
        t = Ticket("jira", ref.key, ref.url or f"{self.app['base_url']}/browse/{ref.key}")
        t.summary = _s(f.get("summary"))
        t.status = _name(f.get("status"))
        t.type = _name(f.get("issuetype"))
        t.priority = _name(f.get("priority"))
        t.labels = [_s(x) for x in f["labels"] if isinstance(x, str)] if isinstance(f.get("labels"), list) else []
        t.description_md = to_markdown(f.get("description"))
        if af:
            t.acceptance = to_markdown(f.get(af))
        p = f.get("parent")
        if isinstance(p, dict) and p.get("key"):
            t.parent = (_s(p["key"]), _s(_dict(p.get("fields")).get("summary")))
        for st in _list(f.get("subtasks")):
            t.subtasks.append((_s(st.get("key")), _s(_dict(st.get("fields")).get("summary")),
                               _name(_dict(st.get("fields")).get("status"))))
        for ln in _list(f.get("issuelinks")):
            kind = _dict(ln.get("type"))
            for side, word in (("outwardIssue", "outward"), ("inwardIssue", "inward")):
                other = _dict(ln.get(side))
                if other.get("key"):
                    t.links.append((_s(kind.get(word) or kind.get("name")), _s(other["key"]),
                                    _s(_dict(other.get("fields")).get("summary"))))
        for a in _list(f.get("attachment")):
            t.attachments.append((_s(a.get("filename")), a.get("size") if isinstance(a.get("size"), int) else 0,
                                  _s(a.get("mimeType"))))
        n = self.project["comments"]
        cblock = _dict(f.get("comment"))
        cs = _list(cblock.get("comments"))
        if n and isinstance(cblock.get("total"), int) and cblock["total"] > len(cs):
            cs = self._newest_comments(ref.key, n) or cs         # the issue reply held only a page of them
        for c in (cs[-n:] if n else []):
            t.comments.append((_s(_dict(c.get("author")).get("displayName")) or "unknown",
                               _s(c.get("created"))[:16], to_markdown(c.get("body"))))
        if t.type.lower() == "epic" and self.project["children"]:
            self._children(t)
        return t

    def _newest_comments(self, key, n):
        """The n newest comments, oldest first; [] when the request fails (the caller keeps what it has)."""
        try:
            data = self._get(f"/rest/api/3/issue/{key}/comment", {"orderBy": "-created", "maxResults": n})
        except TrackerError:
            return []
        return list(reversed(_list(data.get("comments"))[:n]))

    def _children(self, t):
        """An epic's children (a failure here leaves the list empty: the ticket itself is still useful)."""
        n = self.project["children"]
        try:
            data = self._get("/rest/api/3/search/jql", {"jql": f"parent={t.key}", "fields": "summary,status,issuetype",
                                                         "maxResults": n + 1})
        except TrackerError:
            return
        issues = _list(data.get("issues"))
        for i in issues[:n]:
            fl = _dict(i.get("fields"))
            t.children.append((_s(i.get("key")), _s(fl.get("summary")), _name(fl.get("status")),
                               _name(fl.get("issuetype"))))
        t.children_more = len(issues) > n


def _s(v):
    return v if isinstance(v, str) else ("" if v is None else str(v))


def _dict(v):
    return v if isinstance(v, dict) else {}


def _list(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def _name(v):
    return _s(_dict(v).get("name"))
