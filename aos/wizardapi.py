"""The New project wizard's routes, kept out of server.py, which calls app_post before the
engine is looked up and handle after. Both return (status, body), or None for a path that is not theirs.

A route whose engine method does not exist yet answers 501: the package that builds the method (under the name
used here) needs no change to this file."""
import base64

from . import newproject, pictures

NOT_YET = (501, {"error": "this part of New project is not built yet"})


def app_post(app, path, body):
    if path == "/api/newproject/check":
        return 200, newproject.check_target(body.get("parent"), body.get("name"))
    if path == "/api/newproject/create":
        ident = body.get("ident")
        repo = newproject.create(body.get("parent"), body.get("name"), body.get("idea"),
                                 ident if isinstance(ident, dict) else None)
        app.open(repo).wizard_start({"name": body.get("name"), "idea": body.get("idea")})
        return 200, {"path": repo}
    return None


def _options(idea):
    from . import funprofile
    from .tools import _unity_editor_roots
    import glob
    import os
    versions = sorted({os.path.basename(os.path.dirname(os.path.dirname(e))) for root in _unity_editor_roots()
                       for e in glob.glob(os.path.join(root, "*", "Editor", "Unity.exe"))}, reverse=True)
    return {"name": newproject.suggest_name(idea), "drives": newproject.drives(),
            "identity": newproject.identity(None), "unity": versions, "genres": funprofile.names()}


def _call(eng, method, *args):
    fn = getattr(eng, method, None)
    return (200, fn(*args)) if fn else NOT_YET


def handle(eng, method, path, query, body):
    if method == "GET":
        if path == "/api/newproject/options":
            return 200, _options(query.get("idea", ""))
        if path == "/api/plan":
            return 200, eng.wizard_plan_view()
        if path == "/api/plan/stage":
            return _call(eng, "planner_view", query.get("id", ""))
        if path == "/api/plan/look":
            return 200, eng.look_view()
        if path == "/api/plan/pictures":
            return 200, pictures.view(eng, query.get("stage", ""))
        if path == "/api/plan/pictures/image":
            return 200, pictures.data_url(eng, query.get("id", ""))
        if path == "/api/feedback":
            return 200, eng.feedback_list()
        return None
    if not path.startswith("/api/plan/"):
        return None
    what = path[len("/api/plan/"):]
    if what.startswith("pictures"):             # also for a project without a wizard record
        return _pictures(eng, what, body or {})
    if what == "look":
        return 200, eng.look_action(body or {})
    if what not in ("basics", "send", "stop", "approve", "skip", "reopen", "matter", "launch", "epic", "change",
                    "state"):
        return None
    if not eng.wizard_record():
        raise ValueError("this project was not made with New project")
    eng._need_trust()
    b = body or {}
    if what == "basics":
        return 200, eng.wizard_basics(b)
    if what == "matter":
        return 200, _matter(eng, b)
    if what == "state":
        if b.get("action") == "raise_depth":
            eng.wizard_depth_check(eng.wizard_record()["path"], b.get("value"))
            return _call(eng, "wizard_raise_depth", b.get("value"))
        return 200, eng.wizard_state_action(b.get("action"), b.get("value"))
    if what == "send":
        status, sid = _call(eng, "planner_send", b.get("stage"), b.get("text", ""), b.get("files") or [])
        return (status, {"sid": sid}) if status == 200 else (status, sid)
    if what == "stop":
        status, ok = _call(eng, "planner_stop")
        return (status, {"ok": ok}) if status == 200 else (status, ok)
    if what == "approve":
        return _call(eng, "planner_approve", b.get("stage"), b.get("keep") or "")
    if what in ("skip", "reopen"):
        args = (b.get("stage"), b.get("reason", "")) if what == "skip" else (b.get("stage"),)
        status, r = _call(eng, "planner_" + what, *args)
        return (status, {"ok": True}) if status == 200 else (status, r)
    if what == "launch":
        return _call(eng, "wizard_launch", b.get("action"))
    if what == "epic":
        return _call(eng, "wizard_epic", b.get("id"), b.get("action"), b.get("lessons", ""))
    status, sid = _call(eng, "wizard_change", b.get("text", ""))
    return (status, {"sid": sid}) if status == 200 else (status, sid)


def _pictures(eng, what, b):
    if what == "pictures":
        return 200, pictures.add(eng, b.get("stage"), b.get("request"), b.get("prefix", ""), b.get("avoid") or ())
    if what == "pictures/upload":
        try:
            data = base64.b64decode(str(b.get("data") or "").split(",")[-1], validate=True)
        except ValueError:
            raise ValueError("the picture did not arrive whole; upload it again") from None
        return 200, pictures.upload(eng, b.get("stage"), b.get("subject"), data, b.get("id"))
    if what == "pictures/retry":
        return 200, pictures.retry(eng, b.get("id"))
    return None


def _matter(eng, b):
    action = b.get("action")
    if action == "add":
        return {"ok": True, "id": eng.matter_add(b.get("kind") or "task", b.get("text"), due=b.get("due") or "")}
    if action == "assume_all":
        return {"ok": True, "count": eng.matters_assume()}
    if action == "later":
        return {"ok": True, "id": int(b.get("id") or 0), "due": eng.matter_later(int(b.get("id") or 0))}
    state = {"done": "done", "assume": "assumed", "drop": "dropped"}.get(action)
    if not state:
        raise ValueError("action must be add, done, assume, assume_all, later or drop")
    mid = int(b.get("id") or 0)
    eng.matter_set(mid, state)
    return {"ok": True, "id": mid}
