"""Phone bridge over a Telegram bot: what needs you is sent to your phone, and your replies go back to
the item or the orchestrator that asked.

Free: Telegram's Bot API has no message charges. AOS polls Telegram from this computer (long
polling), so no port is opened and nothing runs in the cloud; it works while AOS runs.

Only you are listened to. Pairing: Settings shows a one-time 8-digit code (10 minutes, void after 5
wrong tries); you send it to your bot in a private chat, and your Telegram account and that chat
become the only ones AOS reads or writes. Telegram stamps each message with the sender's
account id, which the sender cannot change. Anyone else is ignored, and you are told once a day per
sender that they tried.

The bot token lives in the app settings file (.aos-app.json, git-ignored) and is never logged."""
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request

from . import advice, pickq, setlanding
from .policy import cut_section
from .rulekeep import proposal_change

API = os.environ.get("AOS_TELEGRAM_API", "https://api.telegram.org")
HELP = ("Any message that is not a reply goes to the orchestrator, as in the dashboard's chat: ask what is "
        "happening, or what to do next. When it suggests something, reply with its number to do it, or no.\n"
        "Reply to one of my other messages to answer it: to a question, your answer; to proposed items, yes to "
        "approve them all; to a failed item, retry or cancel; to a review that needs you, accept, or send back "
        "followed by what to fix.\n"
        "Send a picture, with or without words, to show it: it goes with the message or the answer.\n"
        "With several repos open, start a message with <repo>: to say which.\n"
        "Commands:\n/status  what waits on you\n/plan <goal>  plan a goal straight away\n"
        "/away  work without me: the orchestrator decides for you\n/back  decisions wait for you again\n"
        "/new  start a fresh conversation with the orchestrator\n/help  this message")
YES = {"yes", "y", "ok", "okay", "approve", "approved", "go", "go ahead", "sure", "yep"}
# A workspace card's buttons (setlanding's acts): action id -> (label, the reply a tap sends).
# The reply that stands for each option of a decision card (aos/advice.py); an option not listed is its own reply.
WORDS = {"goal_aside": {"carry": "carry on"}, "goal_unmet": {"another": "another wave"}, "proposed": {"approve": "yes"},
         "item_failed": {"requeue": "retry", "start_clean": "start clean"},
         "review_stuck": {"rereview": "review again", "send_back": "send back"}, "kept_rules": {"no": "not now"},
         "upkeep_result": {"plan": "plan this", "no": "not now"}}
# Other ways to say one, and what a plain yes means.
SAME = {"accepted": "accept", "try again": "retry", "again": "retry", "plan another wave": "another wave",
        "accept as it is": "accept", "carry on after the new goal": "carry on", "drop it": "drop", "trim and approve": "trim"}
MEANS_YES = {"review_stuck": "accept", "records_proposal": "approve", "kept_rules": "adopt", "proposed": "approve",
             "upkeep_result": "plan"}
WS_BUTTONS = {"retry": ("Retry", "retry"), "revert_all": ("Revert all", "revert all"), "hold": ("Hold", "hold"),
              "push": ("Push", "push"), "dismiss": ("Dismiss", "dismiss")}
# What a reply to a workspace card means, per card kind (a tap sends the same words).
WS_REPLIES = {"ws_landing": {"retry": "retry", "try again": "retry", "again": "retry", "revert all": "revert_all",
                             "revert": "revert_all", "hold": "hold", "not now": "hold"},
              "ws_push": {"push": "push", "yes": "push", "ok": "push", "retry": "retry", "dismiss": "dismiss",
                          "not now": "dismiss", "no": "dismiss"}}
WS_WORDS = {"ws_landing": ["retry", "revert all", "hold"], "ws_push": ["push", "retry", "dismiss"]}
WS_DONE = {"retry": "Retried change set {cs}.", "revert_all": "Reverted change set {cs}: its changes are out of "
           "your checkouts.", "hold": "Held change set {cs} for a day.", "push": "Pushed change set {cs}.",
           "dismiss": "Dismissed the push of change set {cs}."}


def _is_ws(owner):
    """A workspace (its cards come from setlanding), not a repository's engine."""
    return not hasattr(owner, "repo")


def _owner_key(owner):
    return owner.folder if _is_ws(owner) else owner.repo


def _or_join(words):
    """"a", "a or b", "a, b or c"."""
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " or " + words[-1]


def _names(eng):
    """What "<name>:" may say for an open repository: its folder name, or its workspace role."""
    return {os.path.basename(eng.repo).lower(), eng.workspace_role().lower()} - {""}


class Telegram:
    def __init__(self, app):
        self.app = app
        self.pair_code = None
        self.pair_until = 0
        self.last_error = ""
        self.username = ""
        self._stop = threading.Event()
        self._offset = None
        self._lock = threading.Lock()
        self._bad_tries = 0
        self._strangers = {}
        threading.Thread(target=self._poll_loop, daemon=True).start()
        threading.Thread(target=self._push_loop, daemon=True).start()

    # ------------------------------------------------------------------ settings
    @property
    def cfg(self):
        return self.app.settings.setdefault("telegram", {})

    def _save(self):
        self.app._save()

    def status(self):
        c = self.cfg
        return {"token_set": bool(c.get("token")), "paired": bool(c.get("chat_id")), "bot": self.username,
                "chat_name": c.get("chat_name", ""), "pairing": bool(self.pair_code and time.time() < self.pair_until),
                "code": self.pair_code if self.pair_code and time.time() < self.pair_until else "",
                "error": self.last_error}

    def set_token(self, token):
        token = (token or "").strip()
        if token and not re.fullmatch(r"\d+:[\w-]{20,}", token):
            raise ValueError("that does not look like a bot token (digits, a colon, then letters)")
        with self._lock:
            if token != self.cfg.get("token"):
                self.cfg.update({"token": token, "chat_id": None, "user_id": None, "chat_name": "", "sent": [],
                                 "msgs": {}})
                self.username, self.last_error, self._offset = "", "", None
                self._save()
        if token:
            me = self._call("getMe")
            self.username = (me or {}).get("username", "")

    def start_pairing(self):
        if not self.cfg.get("token"):
            raise ValueError("save the bot token first")
        self.pair_code = f"{random.SystemRandom().randrange(10**7, 10**8)}"
        self._bad_tries = 0
        self.pair_until = time.time() + 600
        return self.pair_code

    def unpair(self):
        with self._lock:
            self.cfg.update({"chat_id": None, "user_id": None, "chat_name": ""})
            self._save()

    def test(self):
        if not self.cfg.get("chat_id"):
            raise ValueError("pair your phone first")
        self.send("AOS test message. Replies to my messages go back to the agents. /help lists what I understand.")

    # ------------------------------------------------------------------ Bot API
    def _call(self, method, wait_s=15, **params):
        token = self.cfg.get("token")
        if not token:
            return None
        req = urllib.request.Request(f"{API}/bot{token}/{method}", data=json.dumps(params).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=wait_s) as r:
                body = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                desc = json.load(e).get("description", "")
            except ValueError:
                desc = ""
            self.last_error = f"Telegram said {e.code}: {desc}" + (
                " (another copy of AOS may be using this bot)" if e.code == 409 else "")
            return None
        except (urllib.error.URLError, OSError, ValueError) as e:
            self.last_error = f"could not reach Telegram: {getattr(e, 'reason', e)}"
            return None
        self.last_error = ""
        return body.get("result")

    def send(self, text, reply_to=None, buttons=None):
        """buttons: [(label, reply)], shown as tap buttons under the message; a tap counts as replying to
        the message with that reply."""
        chat = self.cfg.get("chat_id")
        if not chat:
            return None
        params = {"chat_id": chat, "text": text[:4000]}
        if reply_to:
            params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        if buttons:
            params["reply_markup"] = self._keyboard(buttons)
        m = self._call("sendMessage", **params)
        return m and m.get("message_id")

    CAPTION_MAX = 1024              # characters Telegram takes under a photo
    PHOTO_MAX = 10_000_000          # bytes Telegram takes as a photo; a larger picture goes as a file
    PICTURES_PER_CARD = 4

    def _upload(self, method, field, name, data, **params):
        """A Bot API call that sends a file (multipart/form-data). Returns its result, or None."""
        token = self.cfg.get("token")
        if not token:
            return None
        bound = "aos" + "".join(random.choice("0123456789abcdef") for _ in range(24))
        parts = []
        for k, v in params.items():
            v = json.dumps(v) if isinstance(v, (dict, list)) else str(v)
            parts.append(f'--{bound}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        safe = re.sub(r'[^\w.-]', "_", name) or "picture"
        parts.append(f'--{bound}\r\nContent-Disposition: form-data; name="{field}"; filename="{safe}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n".encode() + data + b"\r\n")
        parts.append(f"--{bound}--\r\n".encode())
        req = urllib.request.Request(f"{API}/bot{token}/{method}", data=b"".join(parts),
                                     headers={"Content-Type": f"multipart/form-data; boundary={bound}"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r).get("result")
        except (urllib.error.URLError, OSError, ValueError) as e:
            self.last_error = f"could not send a picture: {getattr(e, 'reason', e)}"
            return None

    def send_picture(self, name, path, reply_to=None):
        """Send one picture under a card (as a reply to it): a photo, or a file when Telegram will not take it as one.
        Returns the message id, or None."""
        chat = self.cfg.get("chat_id")
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return None
        if not chat or not data:
            return None
        params = {"chat_id": chat, "caption": name[:200]}
        if reply_to:
            params["reply_parameters"] = {"message_id": reply_to, "allow_sending_without_reply": True}
        m = self._upload("sendPhoto", "photo", name, data, **params) if len(data) <= self.PHOTO_MAX else None
        if not m:                                        # too large or too tall for a photo
            m = self._upload("sendDocument", "document", name, data, **params)
        return m and m.get("message_id")

    def _send_card(self, eng, n, buttons):
        """Send one card and remember what its messages stand for. A picture question goes as its sheet, with the
        buttons under it; a text too long for a caption goes first, as its own message. Returns the id of the
        message that carries the buttons, or None."""
        text = self._format(eng, n)
        sheet = "" if _is_ws(eng) or not n.get("picks") else pickq.files(eng, n)["sheet"]
        try:
            with open(sheet, "rb") as f:
                data = f.read()
        except OSError:                                  # no sheet: the card goes as text, its pictures under it
            data = b""
        if data:
            short, caption = len(text) > self.CAPTION_MAX, text
            if short:
                first = self.send(text)
                if not first:
                    return None
                self.cfg.setdefault("msgs", {})[str(first)] = self._msg_meta(eng, n)
                caption = "Tap an answer, or reply to this message with your own."
            params = {"chat_id": self.cfg.get("chat_id"), "caption": caption}
            if buttons:
                params["reply_markup"] = self._keyboard(buttons)
            m = self._upload("sendPhoto", "photo", pickq.SHEET, data, **params) if len(data) <= self.PHOTO_MAX else None
            m = m or self._upload("sendDocument", "document", pickq.SHEET, data, **params)
            mid = m and m.get("message_id")
            if mid:
                self.cfg.setdefault("msgs", {})[str(mid)] = dict(self._msg_meta(eng, n),
                                                                photo="short" if short else "full")
            return mid
        mid = self.send(text, buttons=buttons)
        if mid:
            self.cfg.setdefault("msgs", {})[str(mid)] = self._msg_meta(eng, n)
            if not _is_ws(eng):
                self._send_pictures(eng, n, mid)
        return mid

    def _send_pictures(self, eng, n, mid):
        """The pictures a card names, each as a reply to the card's message; a reply to one answers the card too."""
        find = getattr(eng, "card_picture_files", None)
        if not find:
            return
        try:
            pics = find(n, self.PICTURES_PER_CARD)
        except Exception:                                # a card goes out without its pictures rather than not at all
            return
        for name, path in pics:
            pid = self.send_picture(name, path, reply_to=mid)
            if pid:
                self.cfg.setdefault("msgs", {})[str(pid)] = self._msg_meta(eng, n)

    def _fetch_picture(self, msg):
        """(bytes, kind) of the picture in an incoming message, the largest size of a photo or an image file; or None."""
        photo = msg.get("photo") or []
        doc = msg.get("document") or {}
        fid = (max(photo, key=lambda x: x.get("file_size") or x.get("width", 0) * x.get("height", 0))["file_id"] if photo
               else doc.get("file_id") if str(doc.get("mime_type") or "").startswith("image/") else None)
        if not fid:
            return None
        f = self._call("getFile", file_id=fid)
        if not f or not f.get("file_path"):
            return None
        try:
            with urllib.request.urlopen(f"{API}/file/bot{self.cfg.get('token')}/{f['file_path']}", timeout=60) as r:
                return r.read(30_000_000)
        except (urllib.error.URLError, OSError) as e:
            self.last_error = f"could not fetch your picture: {getattr(e, 'reason', e)}"
            return None

    def _picture_in(self, msg, text):
        """The text of a message with a picture in it: the picture is kept in the repository it goes to (the one the
        replied-to card belongs to, else the one the text names) and its path added, as when pasted in the dashboard.
        Returns (text, a reason it could not be kept or '')."""
        data = self._fetch_picture(msg)
        if data is None:
            return text, "I could not fetch that picture from Telegram."
        ref = (msg.get("reply_to_message") or {}).get("message_id")
        target = self.cfg.get("msgs", {}).get(str(ref)) if ref else None
        try:
            eng = self.app.get(target["repo"]) if target and target.get("repo") else self._pick(text)[0]
        except ValueError:
            eng = "That repository is no longer open in AOS."
        if isinstance(eng, str):
            return text, eng
        try:
            got = eng.save_pasted_picture(data)
        except ValueError as e:
            return text, f"I could not keep that picture: {e}."
        return (text + "\n" if text else "") + f"[Pasted picture: {got['path']}]", ""

    @staticmethod
    def _keyboard(buttons):
        return {"inline_keyboard": [[{"text": lbl[:60], "callback_data": data[:60]}] for lbl, data in buttons]}

    def _edit(self, mid, text, buttons):
        """Bring a sent message up to date; Telegram does not buzz the phone for it."""
        photo = (self.cfg.get("msgs", {}).get(str(mid)) or {}).get("photo")
        if photo:                                        # a sheet: only its caption and buttons can change
            caption = {"caption": text[:self.CAPTION_MAX]} if photo == "full" else {}
            return self._call("editMessageCaption" if caption else "editMessageReplyMarkup",
                              chat_id=self.cfg.get("chat_id"), message_id=mid,
                              reply_markup=self._keyboard(buttons), **caption)
        return self._call("editMessageText", chat_id=self.cfg.get("chat_id"), message_id=mid, text=text[:4000],
                          reply_markup=self._keyboard(buttons))

    @classmethod
    def _buttons(cls, n):
        """Tap buttons for something that needs you: each is a canned reply to the message. A decision without buttons
        of its own here gets one per option, and the recommended one says so."""
        picks = {word: o for word, o in cls._picks(n).items()}
        number = (lambda word: f"{word}. ") if n.get("picks") else lambda word: ""     # the sheet numbers its pictures
        out = cls._own_buttons(n) or [(number(word) + o["label"], word) for word, o in picks.items() if not o["form"]]
        best = (n.get("advice") or {}).get("option")
        return [(f"Recommended: {label}" if best and picks.get(word, {}).get("id") == best else label, word) for label, word in out]

    @staticmethod
    def _picks(n):
        """{reply: option} of a decision card."""
        words = WORDS.get(n["kind"], {})
        if n["kind"] in ("item_question", "orchestrator_questions"):          # its answers are numbered
            words = {o["id"]: o["id"].removeprefix("answer") for o in n.get("options") or [] if n.get("seen")}
        return {words.get(o["id"], o["id"]): o for o in n.get("options") or [] if n.get("seen")}

    @staticmethod
    def _advice_text(n):
        """What each option loses, and what research found, as the page shows them."""
        opts, a = {o["id"]: o for o in n.get("options") or []} if n.get("seen") else {}, n.get("advice") or {}
        out = [f"{o['label']}: {o['loses']}" for o in opts.values() if o["loses"]]
        label = lambda i: opts[i]["label"] if i in opts else i  # noqa: E731
        if a.get("state") == "ready":
            out.append((f"Recommended: {label(a['option'])}." if a["option"] else
                        f"Leans towards \"{label(a['leans'])}\", but not sure enough to recommend it.") + f"\n{a['reason']}")
        elif a.get("state") == "none_fits":
            out.append(f"None of these fits. {a['reason']}\nYou could answer: {a['instead']}")
        elif a.get("state") == "unsure":
            out.append(f"No recommendation: not enough evidence. {a['reason']}")
        return "".join("\n\n" + x for x in out)

    @staticmethod
    def _mark(n):
        """What a sent message showed of a decision card; with another one, the message is brought up to date."""
        a = n.get("advice") or {}
        return f"{n['seen']} {a['id'] if a.get('state') not in (None, 'preparing') else ''}" if n.get("seen") else ""

    @staticmethod
    def _own_buttons(n):
        k = n["kind"]
        if k in ("ws_landing", "ws_push"):
            return [WS_BUTTONS[a["id"]] for a in n["acts"] if a["id"] in WS_BUTTONS]
        if k == "records_batch":
            return [("Approve all", "approve all"), ("Review", "review"), ("Decline all", "decline all")]
        if k == "records_proposal":
            p = n["p"]
            if p["trimming"]:
                return []
            if (p["trim"] or {}).get("text"):
                return [("Write this version", "write"), ("Discard it", "discard")]
            return ([("Approve", "approve")] if p["applies"] else []) + [("Trim and approve", "trim"), ("Reject", "reject")]
        return {"rules_review": [("Review the rules", "review"), ("Not now", "not now")],
                "kept_rules": [("Adopt", "adopt"), ("Not now", "not now")],
                "command_blocked": [("Allow and continue", "allow"), ("Don't allow", "deny")],
                "proposed": [("Approve all", "yes")],
                "goal_aside": [("Carry on after the new goal", "carry on"), ("Drop it", "drop")],
                "goal_unmet": [("Plan another wave", "another wave"), ("Accept as it is", "accept")],
                "item_failed": [("Retry", "retry"), ("Start clean", "start clean"), ("Cancel", "cancel")],
                "usage_limit": [("Resume now", "resume"), ("Keep waiting", "keep waiting")],
                "guard_missing": [("Try again", "resume"), ("Keep waiting", "keep waiting")],
                "effort_unset": [("Not now", "not now")],
                "review_stuck": [("Accept", "accept"), ("Send back", "send back"), ("Review again", "review again")],
                "vgac_commit": [("Commit them", "commit")],
                "signed_out": [("I've signed in", "check")],
                "batch_held": [("Commit them", "commit"), ("Stash them", "stash")] if n.get("dirty")
                else [("Run a batch now", "run"), ("Not now", "not now")],
                "batch_untracked": [("Clear and merge", "clear"), ("Always clear", "always")],
                # Setting a test command is a form in the dashboard: here only the risk can be accepted.
                "no_tests": [("Accept the risk", "accept the risk")],
                "setup": ([("Fix all", "fix all")] if any(r.get("auto") for r in n.get("rows") or []) else [])
                + [("Not now", "not now")],
                "optimizer_offer": [("Turn it on", "turn it on"), ("Not now", "not now")],
                "optimizer_suggestion": [("Apply", "apply"), ("Decline", "decline")],
                "upkeep_result": [("Plan this", "plan this"), ("Not now", "not now")],
                "model_trial_offer": [("Try it", "try it"), ("Not now", "not now")],
                }.get(k, [])

    # ------------------------------------------------------------------ outgoing
    def _repo_tag(self, eng):
        role = eng.workspace_role()
        if role:                                          # a workspace member: its role names it
            return f"[{role} in {eng.workspace.name}] "
        return f"[{os.path.basename(eng.repo)}] " if len(self.app.engines) > 1 else ""

    def _waiting(self):
        """(owner, card): an engine's cards, then each trusted workspace's own cards (setlanding)."""
        out = []
        for eng in list(self.app.engines.values()):
            try:
                for n in eng.needs_you():
                    out.append((eng, n))
            except Exception:
                pass
        for ws in list(getattr(self.app, "workspaces", {}).values()):
            try:
                if ws.trusted:
                    out += [(ws, n) for n in setlanding.cards(ws)]
            except Exception:
                pass
        return out

    def _msg_meta(self, owner, n):
        """What a sent card's message stands for, so a reply to it can be acted on."""
        if _is_ws(owner):
            return {"ws": owner.folder, "kind": n["kind"], "set": n["set"]}
        meta = {"repo": owner.repo, "kind": n["kind"], "item": n.get("item"), "provider": n.get("provider")}
        if n["kind"] == "records_proposal":
            t = n["p"]["trim"] or {}
            meta.update(proposal=n["proposal"], trim=t["ts"] if t.get("text") else None)
        if n["kind"] == "records_batch":
            meta.update(proposals=n["proposals"])         # what the buttons act on: the ones sent, not later ones
        if n["kind"] == "kept_rules":
            meta.update(keys=n["keys"])
        if n["kind"] == "optimizer_suggestion":
            meta.update(index=n["index"], analysis_ts=n["analysis_ts"])
        if n.get("seen"):
            meta.update(key=n["key"], seen=n["seen"], picks={word: o["id"] for word, o in Telegram._picks(n).items()})
        return dict(meta, check=n["check"]) if n.get("check") else meta

    def _format_ws(self, ws, n):
        words = [reply for _, reply in self._buttons(n)]
        text = f"[workspace {ws.name}] {n['text']}"
        return f"{text}\nReply {_or_join(words)}." if words else text

    def _format(self, eng, n):
        """The text of one card; eng is the repository (or the workspace) it belongs to."""
        return self._format_ws(eng, n) if _is_ws(eng) else self._format_card(eng, n) + self._advice_text(n)

    def _format_card(self, eng, n):
        tag = self._repo_tag(eng) + (f"{n['who']}\n" if n.get("who") else "")
        k = n["kind"]
        if k == "command_blocked":
            return f"{tag}{n['text']}\n\nReply allow or deny."
        if k == "item_question":
            q, found = advice.answers(n["question"])
            if n.get("picks"):
                tag = self._repo_tag(eng)     # the title once, whole: the "who" header repeats it cut short
                found = [o["label"] for o in n["options"]]
            return (f"{tag}{n['text']}\n\n{q}" + "".join(f"\n{i}. {a}" for i, a in enumerate(found, 1))
                    + f"\n\n{'Tap an answer, reply with its number, or reply' if found else 'Reply'} to this message with your answer.")
        if k == "orchestrator_questions":
            asked = [advice.answers(q) for q in n["questions"]]
            qs = "\n".join((f"{i + 1}. " if len(asked) > 1 else "") + q + "".join(
                f"\n   {j if len(asked) == 1 else chr(96 + j)}. {a}" for j, a in enumerate(found, 1)) for i, (q, found) in enumerate(asked))
            return f"{tag}The orchestrator asks, before planning the rest of: {n['goal'][:300]}\n\n{qs}\n\nReply to this message with your answers."
        if k == "records_batch":
            items = "\n".join(f"{i + 1}. {w}" for i, w in enumerate(n["items"]))
            return f"{tag}{n['text']}\n{items}\nReply approve all, review, or decline all."
        if k == "records_proposal":
            return f"{tag}{n['text']}\n\n{self._format_rule(n['p'])}"
        if k == "rules_review":
            return f"{tag}{n['text']}\nReply review, or not now."
        if k == "kept_rules":
            rules = "\n".join(f"- {r['text']} ({r['project']}, {r['date']})" for r in n["rules"])
            return f"{tag}{n['text']}\n{rules}\nReply adopt (each rule becomes a proposal for you to approve), or not now."
        if k == "goal_unmet":
            return f"{tag}{n['text']}\nReply another wave or accept."
        if k == "goal_aside":
            return f"{tag}{n['text']}\nReply carry on (after the new goal) or drop."
        if k == "proposed":
            return f"{tag}{n['text']}.\nReply yes to approve them all, or look at them in the dashboard first."
        if k == "item_failed":
            return f"{tag}{n['text']}\nReply retry (carries on from the earlier work), start clean or cancel."
        if k == "review_stuck":
            return f"{tag}{n['text']}\nReply accept, review again, or send back followed by what to fix."
        if k == "requirement":
            more = "".join(f"\n{lbl}: {n[key]}" for lbl, key in (("Get it", "link"), ("Command", "command")) if n.get(key))
            after = f"\nThen: {n['after']}" if n.get("after") else ""
            return (f"{tag}{n['text']}{more}{after}\n\nThis needs the computer: install it there, then press Check "
                    "again under Requirements in Settings. AOS never installs programs by itself.")
        if k == "provider_missing":
            return f"{tag}{n['text']}\nThis needs the computer: install the tool there, or change the provider in Settings."
        if k == "signed_out":
            how = f" (it runs {n['login']})" if n.get("login") else ""
            return (f"{tag}{n['text']}\nIt said: {n.get('said', '')}\n\nSigning in needs the computer: press Sign in "
                    f"under Needs you in the dashboard{how}. AOS notices by itself; reply check to look now.")
        if k == "effort_unset":
            return f"{tag}{n['text']}\n{'; '.join(n['places'])}\nSet them in Settings on the computer, or reply not now to hide this."
        if k == "guard_missing":
            return f"{tag}{n['text']}\nReply resume to try again, or keep waiting."
        if k == "usage_limit":
            return f"{tag}{n['text']}\nIt said: {n.get('said', '')}\nReply resume or keep waiting."
        if k == "vgac_commit":
            paths = "\n".join(n["paths"][:15]) + (f"\n(and {len(n['paths']) - 15} more)" if len(n["paths"]) > 15 else "")
            return f"{tag}{n['text']}\n\n{paths}\n\nReply commit to commit exactly these files on the main checkout."
        if k == "setup":
            rows = "\n".join(f"- {r['title']}: {r['detail']}" + (f" (fix: {r['fix']['label']})" if r.get("auto") else "")
                             for r in n.get("rows") or [])
            return (f"{tag}{n['text']}\n\n{rows}\n\nReply fix all to apply the fixes shown, or not now to leave them. "
                    "Rows without a fix need the form in Settings > Testing.")
        if k == "no_tests":
            return (f"{tag}{n['text']}\nReply accept the risk to carry on without tests. To set a test command instead, "
                    "open Settings in the dashboard and fill in Test command.")
        if k == "batch_untracked":
            return (f"{tag}{n['text']}\nReply clear to clear them now, or always to also clear such files by "
                    "themselves from now on.")
        if k == "optimizer_offer":
            return f"{tag}{n['text']}\nReply turn it on, or not now."
        if k == "optimizer_suggestion":
            return f"{tag}{n['text']}\nReply apply or decline."
        if k == "upkeep_result":
            return f"{tag}{n['text']}\nReply plan this, or not now."
        if k == "model_trial_offer":
            return f"{tag}{n['text']}\nReply try it, or not now."
        if k == "batch_held" and n.get("dirty"):
            return f"{tag}{n['text']}\nReply commit to commit them on the main branch, or stash to set them aside."
        if k == "batch_held":
            return f"{tag}{n['text']}\nReply run to run a batch now, or not now."
        return f"{tag}{n['text']}"

    @staticmethod
    def _format_rule(p):
        """A rule proposal's change and size, or its trimmed result, cut to fit one message."""
        where = "the dashboard's Records tab"
        t = p["trim"] or {}
        if t.get("text"):
            return (f"The orchestrator folded it in. {t['size_text']}\n\n{cut_section(t['note'], 900, where)}\n\n"
                    f"What changes in the file (- out, + in):\n{cut_section(t['diff'], 1800, where)}\n\n"
                    "Reply write to write this version, or discard.")
        change = f"{cut_section(proposal_change(p), 2300, where)}\n\n{p['size_text']}"
        if p["trimming"]:
            return f"{change}\nThe orchestrator is folding it in; the result comes as a new message."
        return (change + (f"\nTrimming failed: {t['error']}." if t.get("error") else "")
                + f"\nReply {'approve, ' if p['applies'] else ''}trim (the orchestrator folds it into the rules within "
                  "budget and shows you the result first) or reject.")

    def _format_reply(self, eng, m):
        text = f"{self._repo_tag(eng)}Orchestrator:\n{m['text']}"
        pend = [a for a in m.get("actions", []) if a.get("status") == "pending"]
        if pend:
            text += "\n\nNot done yet. Reply with a number to do it, or no:\n" + "\n".join(
                f"{a['id'] + 1}. {a['label']}" for a in pend) + "\n(Tap a button, or reply with the number or yes.)"
        line = eng.feedback_line(m.get("fb"), bool(pend))
        return text + (f"\n\n{line}" if line else "")

    def _replies(self):
        """Orchestrator chat replies to messages sent from Telegram, oldest first."""
        out = []
        for eng in list(self.app.engines.values()):
            try:
                thread = eng._orch_chat()
            except Exception:
                continue
            for prev, m in zip(thread, thread[1:]):
                if m.get("who") == "orchestrator" and prev.get("who") == "you" and prev.get("source") == "telegram":
                    out.append((eng, m))
        return out

    def _push_loop(self):
        while not self._stop.wait(5):
            try:
                self._push()
            except Exception as e:                       # never let the bridge stop the app
                self.last_error = f"sending failed: {e}"

    def _push(self):
        c = self.cfg
        if not (c.get("token") and c.get("chat_id")):
            return
        sent = dict.fromkeys(c.get("sent") or [])         # in the order sent, oldest first
        waiting, replies = self._waiting(), self._replies()
        # What could be sent again if forgotten: these are never trimmed from the list.
        live = {f"{_owner_key(eng)}|{n['key']}" for eng, n in waiting} | {f"{eng.repo}|oc{m['ts']}" for eng, m in replies}
        changed = failed = False
        for eng, n in waiting:
            key, mark = f"{_owner_key(eng)}|{n['key']}", self._mark(n)
            shown = c.setdefault("shown", {})
            if key in sent:
                was = shown.get(key)
                if was and mark and was[1] != mark:       # a recommendation arrived, or the card says something else now
                    changed = True
                    if self._edit(was[0], self._format(eng, n), self._buttons(n)):
                        kept = (c.setdefault("msgs", {}).get(str(was[0])) or {}).get("photo")
                        c["msgs"][str(was[0])] = dict(self._msg_meta(eng, n), **({"photo": kept} if kept else {}))
                    shown[key] = [was[0], mark]           # tried once: an edit Telegram refuses is not repeated
                continue
            mid = self._send_card(eng, n, self._buttons(n))
            if not mid:
                failed = True                            # try again later; what did go out is still saved
                break
            sent[key] = None
            if mark:
                shown[key] = [mid, mark]
                for old in list(shown)[:-200]:
                    del shown[old]
            changed = True
        for eng, m in ([] if failed else replies):
            key = f"{eng.repo}|oc{m['ts']}"
            waits = c.setdefault("landing", {})             # sent replies whose feedback had not landed yet
            if key in sent:
                row = eng.store.get("feedback", m["fb"]) if key in waits else None
                if row and row["landed"] and self.send(f"{self._repo_tag(eng)}Feedback: {row['landed']}"):
                    del waits[key]
                    changed = True
                continue
            pend = [a for a in m.get("actions", []) if a.get("status") == "pending"]
            btns = [(a["label"], str(a["id"] + 1)) for a in pend] + ([("No", "no")] if pend else [])
            mid = self.send(self._format_reply(eng, m), buttons=btns)
            if not mid:
                break
            sent[key] = None
            row = eng.store.get("feedback", m.get("fb")) if m.get("fb") else None
            if row and not row["landed"] and not row["dropped"] and row["kind"] not in ("none", "answer"):
                waits[key] = m["ts"]
                for old in sorted(waits, key=waits.get)[:-50]:
                    del waits[old]
            c.setdefault("msgs", {})[str(mid)] = {"repo": eng.repo, "kind": "orch_reply", "ts": m["ts"]}
            changed = True
        if changed:
            # Forget the oldest beyond 500, never one that still waits: a forgotten waiting card is sent again.
            for old in [k for k in sent if k not in live][:max(0, len(sent) - 500)]:
                del sent[old]
            c["sent"] = list(sent)
            msgs = c.setdefault("msgs", {})
            for old in sorted(msgs, key=int)[:-300]:
                del msgs[old]
            self._save()

    # ------------------------------------------------------------------ incoming
    def _poll_loop(self):
        while not self._stop.is_set():
            if not self.cfg.get("token"):
                self._stop.wait(3)
                continue
            params = {"timeout": 25, "allowed_updates": ["message", "callback_query"]}
            if self._offset is not None:
                params["offset"] = self._offset
            try:
                ups = self._call("getUpdates", wait_s=35, **params)
            except Exception as e:
                self.last_error, ups = f"polling failed: {e}", None
            if ups is None:
                self._stop.wait(10)
                continue
            for u in ups:
                self._offset = u["update_id"] + 1
                try:
                    if u.get("callback_query"):
                        self._tap(u["callback_query"])
                    else:
                        self._handle(u.get("message") or {})
                except Exception as e:
                    self.last_error = f"handling a message failed: {e}"

    def _handle(self, msg):
        text = (msg.get("text") or msg.get("caption") or "").strip()
        chat = (msg.get("chat") or {}).get("id")
        user = (msg.get("from") or {}).get("id")
        pic = bool(msg.get("photo") or str((msg.get("document") or {}).get("mime_type") or "").startswith("image/"))
        if not (text or pic) or chat is None or user is None:
            return
        c = self.cfg
        # Telegram stamps every message with the sender's account id; it cannot be set by the sender.
        # Only a private chat counts (in a group, others could write in the same chat).
        private = (msg.get("chat") or {}).get("type", "private") == "private"
        if not c.get("chat_id"):
            # Unpaired: only a current pairing code is accepted; everything else gets no answer.
            code = re.sub(r"^/(start|pair)\s*", "", text).strip()
            if not (self.pair_code and time.time() < self.pair_until and private):
                return
            if code != self.pair_code:
                self._bad_tries += 1
                if self._bad_tries >= 5:                  # guessing: the code is void, make a new one
                    self.pair_code, self.last_error = None, "pairing cancelled after 5 wrong codes"
                return
            if code == self.pair_code:
                with self._lock:
                    c.update({"chat_id": chat, "user_id": user, "chat_name": (msg.get("from") or {}).get("first_name", ""),
                              "sent": [f"{_owner_key(e)}|{n['key']}" for e, n in self._waiting()], "msgs": {}})
                    self.pair_code = None
                    self._save()
                waiting = len(c["sent"])
                self.send("Paired with AOS. I will message you here when something needs you."
                          + (f" {waiting} thing(s) wait now: send /status to see them." if waiting else "")
                          + "\n\n" + HELP)
            return
        if chat != c["chat_id"] or user != c.get("user_id", user) or not private:
            self._stranger(msg)
            return
        if pic:                                          # only now, from you: a stranger's picture is never fetched
            text, why = self._picture_in(msg, text)
            if why:
                self.send(why, reply_to=msg.get("message_id"))
                return
        reply = self._dispatch(text, msg)
        if reply:
            self.send(reply, reply_to=msg.get("message_id"))

    def _tap(self, cq):
        """A tap on one of AOS's buttons: the same as replying to that message with the button's reply."""
        c, msg = self.cfg, cq.get("message") or {}
        chat = (msg.get("chat") or {}).get("id")
        user = (cq.get("from") or {}).get("id")
        if not c.get("chat_id") or chat != c["chat_id"] or user != c.get("user_id") \
                or (msg.get("chat") or {}).get("type", "private") != "private":
            self._call("answerCallbackQuery", callback_query_id=cq.get("id"), text="Only the paired account can use these.")
            return
        mid = msg.get("message_id")
        reply = self._dispatch(str(cq.get("data") or ""), {"message_id": mid, "reply_to_message": {"message_id": mid}})
        self._call("answerCallbackQuery", callback_query_id=cq.get("id"), text=(reply or "Sent.")[:190])
        # The buttons have done their job: take them off, so an old message cannot be tapped twice.
        self._call("editMessageReplyMarkup", chat_id=chat, message_id=mid, reply_markup={"inline_keyboard": []})
        if reply:
            self.send(reply, reply_to=mid)

    def _stranger(self, msg):
        """Someone else wrote to the bot: ignored, and you hear about it once per sender a day."""
        frm = msg.get("from") or {}
        key = str(frm.get("id"))
        if time.time() - self._strangers.get(key, 0) < 86400:
            return
        self._strangers[key] = time.time()
        who = " ".join(x for x in (frm.get("first_name"), frm.get("last_name")) if x) or "someone"
        handle = f" (@{frm['username']})" if frm.get("username") else ""
        self.send(f"Note: {who}{handle}, Telegram id {key}, messaged this bot. I ignored it; only you can "
                  "control AOS here. If you did not expect this, remove the token in Settings and "
                  "make a new bot with @BotFather.")

    def _dispatch(self, text, msg):
        low = text.lower().strip(" .!")
        if low in ("/help", "/start", "help"):
            return HELP
        if low == "/status":
            w, summary = self._waiting(), self._workspace_status()
            if not w:
                return f"{summary}\n\nNothing needs you right now." if summary else "Nothing needs you right now."
            if summary:
                self.send(summary)
            for eng, n in w:                              # resend each, so each can be replied to
                # Workspace cards keep their buttons; a repository's resent card goes as it always did.
                if n.get("picks"):                        # its sheet again, with its buttons
                    self._send_card(eng, n, self._buttons(n))
                    continue
                mid = self.send(self._format(eng, n), buttons=self._buttons(n) if _is_ws(eng) else None)
                if mid:
                    self.cfg.setdefault("msgs", {})[str(mid)] = self._msg_meta(eng, n)
            self._save()
            return None
        if low in ("/away", "/back"):
            on = self.app.set_away(low == "/away")
            return ("Working without you: the orchestrator decides for you in every repository. Trust, command "
                    "grants, protected files and sign-ins still wait. /back to stop." if on
                    else "Welcome back. Decisions wait for you again.")
        if low.startswith("/plan"):
            return self._plan(text[5:].strip())
        if low.startswith("/new"):
            eng, _ = self._pick(text[4:].strip(" :"))
            if isinstance(eng, str):
                return eng
            try:
                eng.reset_orchestrator()
            except ValueError as e:
                return f"Could not do that: {e}"
            return "Started a new orchestrator (a fresh conversation). Send your message."
        ref = (msg.get("reply_to_message") or {}).get("message_id")
        target = self.cfg.get("msgs", {}).get(str(ref)) if ref else None
        if not target:
            # Not a reply: a message to the orchestrator, as in the dashboard's chat. It sees what waits on
            # you and can suggest an answer to an item's question; to answer one directly, reply to it.
            eng, rest = self._pick(text)
            if isinstance(eng, str):
                return eng
            # A short "yes", "1" or the action's name right after the orchestrator suggested something
            # answers that suggestion, even when it is not sent as a reply.
            thread = eng._orch_chat()
            last = thread[-1] if thread else {}
            if last.get("who") == "orchestrator" and any(a.get("status") == "pending" for a in last.get("actions", [])) \
                    and len(rest.split()) <= 8:
                done = self._answer_suggestion(eng, last, rest.lower().strip(" .!"))
                if done:
                    return done
            return self._talk(eng, rest)
        if target.get("ws"):
            return self._act_ws(target, low)
        try:
            eng = self.app.get(target["repo"])
        except ValueError:
            return "That repository is no longer open in AOS."
        return self._act(eng, target, text, low)

    def _workspace_status(self):
        """For each open workspace: its name and each member's state ("" when none is open)."""
        out = []
        for ws in list(self.app.workspaces.values()):
            rows = []
            for m in ws.members:
                role = ws._role(m)
                if m["reference"]:
                    rows.append(f"- {role}: reference only")
                    continue
                eng = ws.engine_of(role)
                if not eng:
                    rows.append(f"- {role}: closed")
                    continue
                try:
                    waiting = len(eng.needs_you())
                except Exception:
                    waiting = 0
                rows.append(f"- {role}: {'working' if eng.busy() else 'idle'}"
                            + (f", {waiting} waiting for you" if waiting else ""))
            head = f"Workspace {ws.name}" + ("" if ws.trusted else " (its file is not trusted yet)") + ":"
            out.append("\n".join([head] + rows))
        return "\n\n".join(out)

    def _act_ws(self, t, low):
        """A tap or reply to a workspace card: the same setlanding.act call the dashboard's buttons make."""
        try:
            ws = self.app.workspace(t["ws"])
        except ValueError:
            return "That workspace is no longer open in AOS."
        cs = t["set"]
        what = WS_REPLIES.get(t["kind"], {}).get(low)
        if not what:
            return f"Reply {_or_join(WS_WORDS[t['kind']])}."
        try:
            res = setlanding.act(ws, cs, what)
        except ValueError as e:
            return f"Could not do that: {e}"
        push = ((res or {}).get("record") or {}).get("push") or {}
        if push.get("failed"):
            return f"The push of change set {cs} failed: {push.get('error', '')}"
        return WS_DONE[what].format(cs=cs)

    def _pick(self, text):
        """(engine, text) for a message, taking a leading "<repo>:" when several repos are open; or
        (an explanation, None) when it cannot tell which repo."""
        engines = list(self.app.engines.values())
        if not engines:
            return "No repository is open in AOS.", None
        m = re.match(r"^([\w .-]+?):\s*(.*)$", text, re.S)
        if m and len(engines) > 1:
            eng = next((e for e in engines if m.group(1).strip().lower() in _names(e)), None)
            if eng:
                return eng, m.group(2)
        if len(engines) == 1:
            return engines[0], text
        names = ", ".join(os.path.basename(e.repo) for e in engines)
        return f"Several repositories are open ({names}). Start the message with <repo>: so I know which.", None

    def _talk(self, eng, text):
        try:
            eng.talk(text, source="telegram")
        except ValueError as e:
            return f"Could not send it: {e}"
        return None                                        # its answer is pushed when it arrives

    def _answer_suggestion(self, eng, m, low):
        """Do or decline one of the orchestrator's pending suggestions from a short answer: its number,
        yes (when there is one), its name, or no. None when the answer is about something else."""
        pend = [a for a in m.get("actions", []) if a.get("status") == "pending"]
        pick = None
        if re.fullmatch(r"\d+", low):
            pick = next((a for a in pend if a["id"] == int(low) - 1), None)
            if not pick:
                return "Reply with one of the numbers shown, or no."
        elif low in YES or low in ("do it", "yes please", "please", "confirm", "go for it", "1 please"):
            if len(pend) > 1:
                return "There are several suggestions: reply with the number of the one you want, or no."
            pick = pend[0]
        elif low in ("no", "n", "none", "skip", "no thanks", "don't", "dont", "cancel that"):
            for a in pend:
                eng.talk_action(m["ts"], a["id"], False)
            return "Left as it is."
        else:
            named = [a for a in pend if low and (low == a["label"].lower() or (len(low) > 5 and low in a["label"].lower()))]
            pick = named[0] if len(named) == 1 else None
        if not pick:
            return None
        try:
            a = eng.talk_action(m["ts"], pick["id"], True)
        except ValueError as e:
            return f"Could not do that: {e}"
        return f"Done: {a['label']}" + (f" ({a['result']})." if a.get("result") else ".")

    def _act(self, eng, t, text, low):
        """Carry out a reply to a sent card. One that picks an option of a decision card counts only while the card still
        says what the message showed, and what was picked beside a recommendation is written down."""
        k, picks = t["kind"], t.get("picks") or {}
        word = "send back" if re.match(r"send\s*back\b", low) else SAME.get(low, low)
        pick = picks.get(word) or (picks and low in YES and MEANS_YES.get(k)) or ""
        if pick not in picks.values():
            return Telegram._act_kind(self, eng, t, text, low)
        try:
            card = eng.needs_card(t["key"], t["seen"])
            label = next(o["label"] for o in card["options"] if o["id"] == pick)
            if k in ("item_question", "orchestrator_questions") or k not in WORDS and k not in ("records_proposal", "batch_held"):
                eng.needs_act(t["key"], pick, t["seen"])
                return f"Done: {label}."
        except ValueError as e:
            return f"Could not do that: {e}. Send /status to see what waits now."
        said = Telegram._act_kind(self, eng, t, text, low)
        if not said.startswith("Could not do that"):
            eng.advice_chosen(card, pick)
        return said

    def _act_kind(self, eng, t, text, low):
        k, iid = t["kind"], t.get("item")
        item = eng.store.get("work_items", iid) if iid else None
        try:
            if k == "orch_reply":
                thread = eng._orch_chat()
                m = next((x for x in thread if x.get("who") == "orchestrator" and abs(x.get("ts", 0) - t["ts"]) < 1e-3), {})
                pend = [a for a in m.get("actions", []) if a.get("status") == "pending"]
                if not pend and m.get("actions") and (re.fullmatch(r"\d+", low) or low in YES or low in ("no", "n")):
                    return "Those suggestions are already done or declined."
                if pend:
                    done = self._answer_suggestion(eng, m, low)
                    if done:
                        return done
                return self._talk(eng, text)              # anything else carries the conversation on
            if k == "command_blocked":
                if low in YES or low in ("allow", "allow it"):
                    eng.item_action(iid, "allow_commands")
                    return f"Allowed. #{iid} carries on."
                if low in ("deny", "no", "don't", "dont", "do not allow"):
                    eng.item_action(iid, "deny_commands")
                    return f"Not allowed. #{iid} carries on without it."
                return "Reply allow or deny."
            if k == "item_question":
                if not item or item["status"] != "needs_input":
                    return f"#{iid} is no longer waiting for an answer (it is {item['status'] if item else 'gone'})."
                eng.item_action(iid, "answer", text)
                return f"Sent to #{iid}. It carries on with your answer."
            if k == "orchestrator_questions":
                eng.answer_orchestrator(text)
                return "Sent. The orchestrator is planning the rest."
            if k == "records_batch":
                ids = t.get("proposals") or []
                if low in YES or low in ("approve all", "approve them all"):
                    done = eng.decide_proposals(ids, True)
                    return (f"Approved {done} of {len(ids)} rule change(s)." if done == len(ids) else
                            f"Approved {done} of {len(ids)} rule change(s). The rest were decided already or do not "
                            "apply as they are: look at them in the dashboard's Records tab.")
                if low in ("reject", "decline all", "reject all", "no"):
                    return f"Rejected {eng.decide_proposals(ids, False)} rule change(s)."
                if low in ("review", "review them"):
                    return "Open the Records tab in the dashboard to read each change in full. Nothing is changed yet."
                return "Reply approve all, review or decline all."
            if k == "records_proposal":
                pid = t.get("proposal")
                if t.get("trim"):                         # the message showed a trimmed version
                    if low in ("write", "write it", "write this version") or low in YES:
                        eng.decide_proposal(pid, True, trim_ts=t["trim"])
                        return "Written to the project's rules."
                    if low in ("discard", "discard it", "no"):
                        eng.discard_trim(pid)
                        return "Discarded. The proposal still waits."
                    return "Reply write or discard."
                if low in ("trim", "trim and approve"):
                    eng.trim_proposal(pid)
                    return "The orchestrator is folding it in. You see the result before it is written."
                if low in ("reject", "no"):
                    eng.decide_proposal(pid, False)
                    return "Rejected."
                if low in YES:
                    eng.decide_proposal(pid, True)
                    return "Approved as proposed."
                return "Reply approve, trim or reject."
            if k == "rules_review":
                if low in YES or low in ("review", "review the rules"):
                    eng.decide_rules_review(True)
                    return "The orchestrator is reviewing the rules. Its findings come as proposals."
                if low in ("not now", "no"):
                    eng.decide_rules_review(False)
                    return "Left as they are."
                return "Reply review or not now."
            if k == "kept_rules":
                if low in YES or low == "adopt":
                    eng.decide_kept(True, t.get("keys") or [])
                    return "Adopted: each rule waits as a proposal for you to approve."
                if low in ("not now", "no"):
                    eng.decide_kept(False, t.get("keys") or [])
                    return "Set aside."
                return "Reply adopt or not now."
            if k == "goal_unmet":
                if low in ("another wave", "plan another wave"):
                    eng.goal_run_action("another", t.get("check"))
                    return "Planning another wave for it."
                if low in ("accept", "accept as it is"):
                    eng.goal_run_action("accept", t.get("check"))
                    return "Accepted as it is."
                return "Reply another wave or accept."
            if k == "goal_aside":
                if low in ("carry on", "carry on after the new goal"):
                    eng.goal_run_action("carry_aside", t.get("check"))
                    return "It carries on once the new goal is done."
                if low in ("drop", "drop it"):
                    eng.goal_run_action("drop_aside", t.get("check"))
                    return "Dropped."
                return "Reply carry on or drop."
            if k == "proposed":
                if low in YES:
                    shown = t.get("key", "")
                    return f"Approved {len(eng.approve_all([int(i) for i in shown[1:].split(',')] if shown else None))} proposed item(s)."
                return "Reply yes to approve them all; anything else, use the dashboard."
            if k == "item_failed":
                if low in ("retry", "try again", "again"):
                    new = eng.item_action(iid, "requeue")
                    return f"Retrying #{iid}" + (f" as #{new}." if new else ".")
                if low == "start clean":
                    new = eng.item_action(iid, "start_clean")
                    return f"Starting #{iid} clean" + (f" as #{new}." if new else ".")
                if low == "cancel":
                    eng.item_action(iid, "cancel")
                    return f"Cancelled #{iid}."
                return "Reply retry, start clean or cancel."
            if k == "review_stuck":
                if low in ("accept", "accepted") or low in YES:
                    eng.item_action(iid, "accept")
                    return f"Accepted #{iid}; it merges with the next batch."
                if low == "review again":
                    eng.item_action(iid, "rereview")
                    return f"Reviewing #{iid} again."
                m = re.match(r"(?is)send\s*back[:\s-]*(.*)", text)
                if m:
                    eng.item_action(iid, "send_back", m.group(1).strip() or "Sent back by you.")
                    return f"Sent #{iid} back."
                return "Reply accept, review again, or send back followed by what to fix."
            if k == "batch_held":
                if low in ("commit", "stash"):
                    return f"Done: changes {eng.settle_checkout(low)}. Automatic batches carry on."
                if low in ("run", "run a batch now", "retry"):
                    eng.run_batch_now()
                    return "Batch started."
                if low == "not now":
                    eng.dismiss_batch_hold()
                    return "Left as it is: automatic batches try again by themselves."
                return "Reply commit or stash (uncommitted changes), or run or not now."
            if k == "setup":
                if low in ("fix all", "fix"):
                    return "Project setup " + eng.setup_act("all", "fix") + "."
                if low in ("not now", "no"):
                    return "Project setup " + eng.setup_act("all", "decline") + "."
                return "Reply fix all, or not now."
            if k == "no_tests":
                if low in ("accept the risk", "accept"):
                    eng.accept_no_tests()
                    return ("Accepted: work merges without tests until a test command or batch check is set. "
                            "Set one in Settings in the dashboard (Test command).")
                return "Reply accept the risk, or set a test command in Settings in the dashboard."
            if k == "optimizer_offer":
                if low == "turn it on" or low in YES:
                    eng.optimizer_offer_answer("on")
                    return "Turned on: the optimizer runs by itself after enough items land."
                if low == "not now":
                    eng.optimizer_offer_answer("decline")
                    return "Left as it is: this card stays away."
                return "Reply turn it on, or not now."
            if k == "optimizer_suggestion":
                if low in ("apply", "decline"):
                    what = eng.optimizer_suggestion_answer(t.get("index"), t.get("analysis_ts"), low)
                    return f"Done: {what}."
                return "Reply apply or decline."
            if k == "upkeep_result":
                if low == "plan this" or low in YES:
                    eng.upkeep_answer(t.get("check", ""), "plan")
                    return "Planned: the upkeep result is a goal now."
                if low == "not now":
                    eng.upkeep_answer(t.get("check", ""), "decline")
                    return "Not now. The check runs again on its cadence."
                return "Reply plan this, or not now."
            if k == "model_trial_offer":
                if low == "try it" or low in YES:
                    return f"{eng.model_trial_answer(t.get('provider', ''), t.get('model', ''), 'try')}."
                if low == "not now":
                    return f"{eng.model_trial_answer(t.get('provider', ''), t.get('model', ''), 'decline')}."
                return "Reply try it, or not now."
            if k == "batch_untracked":
                if low == "always":
                    return f"Done: {eng.set_clear_untracked(True) or 'nothing was in the way'}. From now on batches clear such files by themselves."
                if low in ("clear", "clear and merge") or low in YES:
                    return f"Done: {eng.settle_checkout('clear')}. Automatic batches carry on."
                return "Reply clear, or always."
            if k == "vgac_commit":
                if low in ("commit", "commit them") or low in YES:
                    return f"Done: {eng.item_action(iid, 'commit_vgac')}. The items waiting for them can start."
                return "Reply commit to commit the files, or commit them yourself."
            if k == "effort_unset":
                eng.hide_effort_unset()
                return "Hidden until the list of unset efforts changes."
            if k in ("usage_limit", "guard_missing"):
                p = t.get("provider")
                if low in ("resume", "resume now"):
                    eng.resume_provider(p)
                    return f"{p} is tried again now."
                if low == "keep waiting":
                    eng.keep_waiting(p)
                    return f"Waiting for {p}. It carries on by itself."
                return "Reply resume or keep waiting."
            if k == "signed_out":
                if low in ("check", "done", "signed in", "i've signed in", "ive signed in") or low in YES:
                    p = t.get("provider")
                    return (f"{p} is signed in. Its work carries on." if eng.check_signin(p, force=True)
                            else f"{p} still says it is signed out. Sign in on the computer, then reply check.")
                return "Sign in on the computer, then reply check."
            if k == "plan_failed":
                return "Send /plan with the goal to try again."
            return "Nothing to do for that message."
        except ValueError as e:
            return f"Could not do that: {e}"

    def _plan(self, rest, plain=False):
        engines = list(self.app.engines.values())
        if not engines:
            return "No repository is open in AOS."
        eng = engines[0] if len(engines) == 1 else None
        m = re.match(r"^([\w .-]+?):\s+(.+)$", rest, re.S)
        if m and len(engines) > 1:
            name = m.group(1).strip().lower()
            eng = next((e for e in engines if name in _names(e)), None)
            rest = m.group(2)
        if not eng:
            names = ", ".join(os.path.basename(e.repo) for e in engines)
            how = "Start the message with <repo>: " if plain else "Send /plan <repo>: <goal>"
            return f"Several repositories are open ({names}). {how} so I know which one it is for."
        if not rest.strip():
            return "Send /plan followed by the goal."
        try:
            eng.owner_plan(rest.strip())
        except ValueError as e:
            return f"Could not plan: {e}"
        return f"The orchestrator is planning {os.path.basename(eng.repo)}. Its items wait for your approval."

    def stop(self):
        self._stop.set()
