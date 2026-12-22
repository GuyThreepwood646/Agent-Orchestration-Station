"""The phone bridge against a fake Telegram Bot API: pairing, only the paired chat is heard, a question
goes to the phone, a reply answers it and the item carries on, /status, /plan and approvals."""
import isolate  # noqa: F401  (first: keeps AOS's real settings and trust files out of reach)
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(os.path.dirname(HERE), ".tmp", f"telegram-{os.getpid()}")
if os.path.exists(WORK):
    shutil.rmtree(WORK, ignore_errors=True)
os.makedirs(WORK, exist_ok=True)

# ---- fake Bot API
SENT, UPDATES, CALLS, LOCK = [], [], [], threading.Lock()
TOKEN = "123456:ABCdefGHIjklMNOpqrSTUvwxYZ0123456789"


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])) or b"{}")
        method = self.path.rsplit("/", 1)[1]
        assert self.path.startswith(f"/bot{TOKEN}/"), self.path
        if method == "getMe":
            res = {"username": "deck_bot"}
        elif method == "sendMessage":
            with LOCK:
                SENT.append(body)
                res = {"message_id": 1000 + len(SENT)}
        elif method == "getUpdates":
            end = time.time() + min(body.get("timeout", 0), 1)
            while time.time() < end:
                with LOCK:
                    ups = [u for u in UPDATES if u["update_id"] >= body.get("offset", 0)]
                if ups:
                    break
                time.sleep(0.05)
            res = ups
        else:                                   # answerCallbackQuery, editMessageReplyMarkup, ...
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
os.environ["AOS_SETTINGS"] = os.path.join(WORK, "app.json")
sys.path.insert(0, os.path.dirname(HERE))
from aos.app import App  # noqa: E402

n_up = [0]


def incoming(text, chat=42, reply_to=None, user=None, kind="private"):
    n_up[0] += 1
    m = {"message_id": 5000 + n_up[0], "chat": {"id": chat, "type": kind},
         "from": {"id": user or chat, "first_name": "Me" if chat == 42 else "Eve"}, "text": text}
    if reply_to:
        m["reply_to_message"] = {"message_id": reply_to}
    with LOCK:
        UPDATES.append({"update_id": n_up[0], "message": m})


def tap(message_id, data, user=42):
    n_up[0] += 1
    cq = {"id": f"cq{n_up[0]}", "from": {"id": user}, "data": data,
          "message": {"message_id": message_id, "chat": {"id": 42, "type": "private"}}}
    with LOCK:
        UPDATES.append({"update_id": n_up[0], "callback_query": cq})


def mid_of(m):
    """The message id of m; the latest copy when the same text was sent more than once."""
    with LOCK:
        return 1000 + max(i for i, x in enumerate(SENT) if x is m) + 1


def wait(cond, timeout=30):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return
        time.sleep(0.2)
    raise AssertionError("timed out")


def sent_like(s):
    with LOCK:
        return [m for m in SENT if s in m["text"]]


ORCH = os.path.join(WORK, "orch.py")
ORCH_SRC = "\n".join([
    "import sys, json",
    "b = sys.stdin.read()",
    "if '## Their latest message' in b:",
    "    print(json.dumps({'reply': 'All quiet. Pausing is ready below.', 'actions': [{'type': 'pause'}]}))",
    "else:",
    "    print(json.dumps({'work_items': [{'title': 'add zz', 'task_type': 't', 'files': ['z.py']}]}))", ""])
open(ORCH, "w").write(ORCH_SRC)
repo = os.path.join(WORK, "repo")
os.makedirs(repo, exist_ok=True)
env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
       "GIT_COMMITTER_EMAIL": "t@t"}
for c in (["git", "init", "-q", "-b", "main"], ["git", "commit", "-q", "--allow-empty", "-m", "init"]):
    subprocess.run(c, cwd=repo, check=True, env=env)
app = App()
app.start_phone()
tg = app.telegram
e = app.open(repo)
c = e.cfg.data
f = {"provider": "fake", "model": "m"}
c["providers"]["fake"] = {"kind": "text", "cmd": [sys.executable, os.path.join(HERE, "fake_agent.py"), "0.5"],
                          "plan_cmd": [sys.executable, ORCH],
                          "prompt_via": "stdin", "local": False, "max_concurrent": 4}
c["task_types"] = {"t": {"default_tier": "cheap", "cpu": 0.5, "ram_gb": 0.1, "vram_gb": 0,
                         "tiers": {"cheap": f, "mid": f, "top": f}}}
c["orchestrator"] = f
# consults and chat run on the orchestrator (the fake)
c["review"]["enabled"] = False
c["routing_log"] = ""
c["batch"]["auto"] = False
c["auto_approve_plans"] = False
e.cfg.update(c)

# 1. Token and pairing: a wrong code and a stranger are ignored; the code pairs.
try:
    tg.set_token("not a token")
    raise AssertionError("bad token accepted")
except ValueError:
    pass
tg.set_token(TOKEN)
assert tg.status()["bot"] == "deck_bot" and not tg.status()["paired"]
assert "token" not in json.dumps(tg.status()).lower().replace("token_set", "")
code = tg.start_pairing()
incoming("000000", chat=7)
incoming("hello", chat=7)
time.sleep(2)
assert not tg.status()["paired"] and not SENT, SENT
incoming(code, chat=-100, user=42, kind="group")          # the right code, but in a group
time.sleep(1.5)
assert not tg.status()["paired"]
incoming(f"/start {code}")
wait(lambda: tg.status()["paired"])
wait(lambda: sent_like("Paired with AOS"))
assert json.load(open(os.environ["AOS_SETTINGS"]))["telegram"]["chat_id"] == 42

# 2. A question goes to the phone; replying answers it and the item carries on.
qid = e.create_item("ask qq", "", "t", ["q.py"])
wait(lambda: sent_like("asks:"), timeout=90)   # a session end runs several git commands; slow on a loaded machine
qmsg = 1000 + SENT.index(sent_like("asks:")[0]) + 1
assert "return 1 or 2" in sent_like("asks:")[0]["text"]
incoming("hello again", chat=7)                          # a stranger is still ignored
wait(lambda: sent_like("messaged this bot"))             # and you are told, once
incoming("again", chat=7)
incoming("Return 1.", reply_to=qmsg)
wait(lambda: sent_like("It carries on"))
wait(lambda: e.store.get("work_items", qid)["status"] == "ready")
assert "The user answered: Return 1." in e.store.get("work_items", qid)["description"]
assert not [m for m in SENT if m["chat_id"] == 7]
assert len(sent_like("messaged this bot")) == 1
incoming("/status", chat=42, user=7)                     # someone else posting in your chat id is refused

# 3. /plan from the phone, the proposed items alert, and yes approves them.
incoming("/plan add a zz function")
wait(lambda: sent_like("is planning"))
try:
    wait(lambda: sent_like("proposed item(s) wait"))
except AssertionError:
    print([m["text"][:150] for m in SENT]); print(e.store.query("SELECT id,title,status FROM work_items")); raise
pmsg = 1000 + SENT.index(sent_like("proposed item(s) wait")[0]) + 1
e.set_paused(True)                                         # approve, but start nothing
kb = sent_like("proposed item(s) wait")[0]["reply_markup"]["inline_keyboard"]
assert kb == [[{"text": "Approve all", "callback_data": "yes"}]], kb
tap(pmsg, "yes")                                           # the button does what replying yes does
wait(lambda: sent_like("Approved 1"))
assert e.store.query("SELECT status FROM work_items WHERE title='add zz'")[0]["status"] == "queued"

# 4. Help, and an unprompted message: it goes to the orchestrator's chat; its suggestion comes back
# numbered, a number does it, and the chat in the dashboard shows the same conversation.
incoming("/help")
wait(lambda: sent_like("/new  start a fresh conversation"))
incoming("what is going on?")
wait(lambda: sent_like("All quiet."))
r = sent_like("All quiet.")[-1]["text"]
assert "1. Pause new sessions" in r and "Reply with a number" in r, r
kb = sent_like("All quiet.")[-1]["reply_markup"]["inline_keyboard"]
assert [row[0]["text"] for row in kb] == ["Pause new sessions", "No"] and kb[0][0]["callback_data"] == "1", kb
assert not e.store.query("SELECT id FROM work_items WHERE title LIKE '%going on%'")
assert [m["who"] for m in e.state()["orch_chat"][-2:]] == ["you", "orchestrator"]
rmsg = 1000 + SENT.index(sent_like("All quiet.")[-1]) + 1
incoming("1", reply_to=rmsg)
wait(lambda: sent_like("Done: Pause new sessions"))
assert e.paused
e.set_paused(False)
incoming("1", reply_to=rmsg)
wait(lambda: sent_like("already done or declined"))
# 4b. Natural answers count: "yes" sent without replying, the action's name, and a tap on its button.
incoming("can you hold everything?")
wait(lambda: len(sent_like("All quiet.")) == 2)
incoming("Yes")                                           # not a reply, as people type on a phone
wait(lambda: len(sent_like("Done: Pause new sessions")) == 2)
assert e.paused
e.set_paused(False)
incoming("hold everything again")
wait(lambda: len(sent_like("All quiet.")) == 3)
time.sleep(0.5)
incoming("Pause new sessions", reply_to=mid_of(sent_like("All quiet.")[-1]))
try:
    wait(lambda: len(sent_like("Done: Pause new sessions")) == 3)
except AssertionError:
    print([m["text"][:120] for m in SENT[-5:]]); raise
e.set_paused(False)
incoming("and once more")
wait(lambda: len(sent_like("All quiet.")) == 4)
m4 = mid_of(sent_like("All quiet.")[-1])
tap(m4, "1", user=7)                                      # someone else's tap does nothing
time.sleep(1.5)
assert not e.paused
tap(m4, "1")
wait(lambda: len(sent_like("Done: Pause new sessions")) == 4)
assert e.paused
e.set_paused(False)
with LOCK:
    assert any(mth == "editMessageReplyMarkup" and b["message_id"] == m4 for mth, b in CALLS), CALLS
    assert any(mth == "answerCallbackQuery" and "Only the paired account" in b.get("text", "") for mth, b in CALLS)
# /new clears the conversation.
incoming("/new")
wait(lambda: sent_like("Started a new orchestrator"))
assert e.state()["orch_chat"] == [], e.state()["orch_chat"]

# 5. Unpair: nothing more is heard or sent.
tg.unpair()
before = len(SENT)
incoming("/status")
time.sleep(2)
assert len(SENT) == before
app.shutdown()
srv.shutdown()
print("OK telegram")
sys.stdout.flush()
os._exit(0)
