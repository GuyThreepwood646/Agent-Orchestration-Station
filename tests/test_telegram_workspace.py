"""The phone bridge with workspaces, against a fake Telegram Bot API and fake engines and workspace (no real App,
no network): a single repository's card is unchanged; a workspace's cards name the member and the workspace,
carry their buttons, and a tap or reply calls setlanding.act, the dashboard's code; /status shows each member."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import os
import shutil
import sys
import threading
import time
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", f"telegram-ws-{os.getpid()}")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK, exist_ok=True)

SENT, CALLS, LOCK = [], [], threading.Lock()
TOKEN = "123456:ABCdefGHIjklMNOpqrSTUvwxYZ0123456789"


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        method = self.path.rsplit("/", 1)[1]
        if method == "getMe":
            res = {"username": "deck_bot"}
        elif method == "sendMessage":
            with LOCK:
                SENT.append(body)
                res = {"message_id": 2000 + len(SENT)}
        elif method == "getUpdates":
            time.sleep(0.2)
            res = []
        else:
            with LOCK:
                CALLS.append((method, body))
            res = True
        out = json.dumps({"ok": True, "result": res}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


srv = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["AOS_TELEGRAM_API"] = f"http://127.0.0.1:{srv.server_port}"
sys.path.insert(0, os.path.dirname(HERE))

from aos import setlanding, telegram  # noqa: E402


class FakeEng:
    """An open repository. In a workspace it has a role and the workspace; outside one, neither."""
    def __init__(self, repo, cards=(), role="", ws=None, busy=False):
        self.repo, self.cards, self.role, self.workspace, self._busy = repo, list(cards), role, ws, busy

    def needs_you(self):
        return list(self.cards)

    def busy(self):
        return self._busy

    def workspace_role(self):
        return self.role if self.workspace is not None else ""


class FakeWS:
    def __init__(self, folder, name, members):
        self.folder, self.name, self.members, self.trusted = folder, name, members, True
        self.engines = {}

    @staticmethod
    def _role(m):
        return m["role"]

    def engine_of(self, role):
        return self.engines.get(role)


class FakeApp:
    def __init__(self):
        self.settings = {"telegram": {"token": TOKEN, "chat_id": 42, "user_id": 42, "sent": [], "msgs": {}}}
        self.engines, self.workspaces = {}, {}

    def _save(self):
        pass

    def workspace(self, folder):
        if folder not in self.workspaces:
            raise ValueError("that workspace is not open")
        return self.workspaces[folder]


def texts():
    with LOCK:
        return [m["text"] for m in SENT]


def msg(text):
    """The sent message with this exact text; its Telegram message id is 2000 + its place in SENT, plus one."""
    with LOCK:
        idx = next(i for i, m in enumerate(SENT) if m["text"] == text)
        return SENT[idx], 2001 + idx


def mid_of(text):
    return msg(text)[1]


CARD_CALLS = []
ACT_RESULT = {}


def fake_act(ws, cs, what):
    CARD_CALLS.append((ws.folder, cs, what))
    if what in ("push", "retry") and ACT_RESULT.get("push_fails"):
        return {"set": cs, "record": {"push": {"failed": "api", "error": "rejected"}}}
    return {"set": cs, "record": None}


setlanding.act = fake_act
WS_CARDS = []
setlanding.cards = lambda ws: list(WS_CARDS) if ws.folder == "/x/deck" else []

app = FakeApp()
tg = telegram.Telegram(app)
tg.stop()                    # the bridge's own threads would also send: this test sends by calling _push itself

# ---- 1. A single repository: its card is exactly as before (no workspace tag, same buttons).
solo = FakeEng("/x/solo", [{"key": "c1", "kind": "command_blocked", "text": "npm test wants to run.", "who": "Build"}])
app.engines = {solo.repo: solo}
tg._push()
btn = msg("Build\nnpm test wants to run.\n\nReply allow or deny.")[0]["reply_markup"]["inline_keyboard"]
assert btn == [[{"text": "Allow and continue", "callback_data": "allow"}],
               [{"text": "Don't allow", "callback_data": "deny"}]], btn
solo.cards = []
assert tg._dispatch("/status", {}) == "Nothing needs you right now.", "single-repo /status changed"
app.engines = {}

# ---- 2. A workspace "Deck": web (role web) has a failed item, api is busy, docs is reference only.
deck = FakeWS("/x/deck", "Deck", [{"path": "/x/web", "role": "web", "reference": False},
                                 {"path": "/x/api", "role": "api", "reference": False},
                                 {"path": "/x/docs", "role": "docs", "reference": True}])
app.workspaces = {deck.folder: deck}
web = FakeEng("/x/web", [{"key": "f1", "kind": "item_failed", "text": "#4 failed: login form.", "who": "Add login",
                          "item": 4}], role="web", ws=deck, busy=False)
api = FakeEng("/x/api", [], role="api", ws=deck, busy=True)
app.engines = {web.repo: web, api.repo: api}
deck.engines = {"web": web, "api": api}
LAND = {"who": "workspace Deck", "member": "", "key": "land-cs-1-100", "kind": "ws_landing", "ts": 100,
        "set": "cs-1", "moved": {"web": "abc"}, "held": ["api #7"], "files": [],
        "acts": [{"id": "retry", "label": "Retry"}, {"id": "revert_all", "label": "Revert all"},
                 {"id": "hold", "label": "Hold"}],
        "text": "Change set cs-1 is partly landed. Landed: web (moved to abc). Held: api #7. boom"}
PUSH = {"who": "workspace Deck", "member": "", "key": "setpush-cs-2-200", "kind": "ws_push", "ts": 200,
        "set": "cs-2", "state": "failed", "roles": ["api"], "pushed": {"web": "abcdef1234"}, "skipped": [],
        "failed": "api", "error": "rejected", "acts": [{"id": "retry", "label": "Retry push"},
                                                       {"id": "dismiss", "label": "Not now"}],
        "text": "Change set cs-2 landed, but pushing api failed. Pushed: web (abcdef1234). Not pushed: api. rejected"}
WS_CARDS[:] = [LAND, PUSH]
tg._push()

failed_text = ("[web in Deck] Add login\n#4 failed: login form.\n"
               "Reply retry (carries on from the earlier work), start clean or cancel.")
assert failed_text in texts(), texts()
assert msg(failed_text)[0]["reply_markup"]["inline_keyboard"][0][0]["callback_data"] == "retry"

land_text = ("[workspace Deck] Change set cs-1 is partly landed. Landed: web (moved to abc). Held: api #7. boom"
             "\nReply retry, revert all or hold.")
land_msg, land_mid = msg(land_text)
assert [b["text"] for row in land_msg["reply_markup"]["inline_keyboard"] for b in row] == ["Retry", "Revert all", "Hold"]
push_text = ("[workspace Deck] Change set cs-2 landed, but pushing api failed. Pushed: web (abcdef1234). "
             "Not pushed: api. rejected\nReply retry or dismiss.")
push_msg, push_mid = msg(push_text)
assert [b["text"] for row in push_msg["reply_markup"]["inline_keyboard"] for b in row] == ["Retry", "Dismiss"]
msgs = tg.cfg["msgs"]
assert msgs[str(land_mid)] == {"ws": "/x/deck", "kind": "ws_landing", "set": "cs-1"}, msgs[str(land_mid)]
assert msgs[str(push_mid)] == {"ws": "/x/deck", "kind": "ws_push", "set": "cs-2"}, msgs[str(push_mid)]

before = len(SENT)
tg._push()                    # nothing new: each card is sent once
assert len(SENT) == before, "a card was sent twice"

# ---- 3. Replies and taps call setlanding.act with the workspace and the set.
def reply(text, to):
    return tg._dispatch(text, {"message_id": 9000, "reply_to_message": {"message_id": to}})


del CARD_CALLS[:]
assert reply("revert all", land_mid) == "Reverted change set cs-1: its changes are out of your checkouts."
assert reply("hold", land_mid) == "Held change set cs-1 for a day."
assert reply("maybe", land_mid) == "Reply retry, revert all or hold."
ACT_RESULT["push_fails"] = True
assert reply("retry", push_mid) == "The push of change set cs-2 failed: rejected"
ACT_RESULT["push_fails"] = False
assert reply("dismiss", push_mid) == "Dismissed the push of change set cs-2."
assert CARD_CALLS == [("/x/deck", "cs-1", "revert_all"), ("/x/deck", "cs-1", "hold"), ("/x/deck", "cs-2", "retry"),
                      ("/x/deck", "cs-2", "dismiss")], CARD_CALLS

# A tap sends the same reply (the button's data) and takes the buttons off.
tg._tap({"id": "q1", "from": {"id": 42}, "data": "hold",
         "message": {"message_id": land_mid, "chat": {"id": 42, "type": "private"}}})
assert CARD_CALLS[-1] == ("/x/deck", "cs-1", "hold"), CARD_CALLS
assert any(m == "editMessageReplyMarkup" for m, _ in CALLS)

# A tap from another account is refused and changes nothing.
n_calls = len(CARD_CALLS)
tg._tap({"id": "q2", "from": {"id": 7}, "data": "hold",
         "message": {"message_id": land_mid, "chat": {"id": 42, "type": "private"}}})
assert len(CARD_CALLS) == n_calls

# A workspace that is no longer open says so.
app.workspaces = {}
assert reply("retry", land_mid) == "That workspace is no longer open in AOS."
app.workspaces = {deck.folder: deck}

# ---- 4. /status names the workspace and each member's state, then resends the cards.
before = len(SENT)
status = tg._dispatch("/status", {})
assert status is None
expected = "Workspace Deck:\n- web: idle, 1 waiting for you\n- api: working\n- docs: reference only"
assert texts()[before] == expected, texts()[before:]
assert sum(1 for t in texts()[before:] if t.endswith("Reply retry, revert all or hold.")) == 1

# ---- 5. Nothing waiting: the workspace's state is still shown.
WS_CARDS[:] = []
web.cards = []
assert tg._dispatch("/status", {}) == ("Workspace Deck:\n- web: idle\n- api: working\n- docs: reference only"
                                       "\n\nNothing needs you right now.")

# ---- 6. "<member>:" picks a repository by its role or by its folder name.
assert tg._pick("web: hello")[0] is web and tg._pick("web: hello")[1] == "hello"
assert tg._pick("api: hi")[0] is api and tg._pick("api: hi")[1] == "hi"

tg.stop()
print("ok: telegram workspace checks passed")
