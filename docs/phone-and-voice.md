# Phone and voice

Answer agents from your phone through Telegram, hear questions read aloud, and dictate answers.

Back to the [README](../README.md).

## Phone (Telegram)

AOS can message you on Telegram when something needs you, and your replies go back to the agent
that asked. It is free (Telegram's Bot API has no charges), opens no port, and works while AOS
runs. Set up in Settings, Phone:

1. In Telegram, message @BotFather, send /newbot, and paste the token into "Bot token". The token is
   kept in `.aos-app.json` (git-ignored) and never logged. Treat it like a password: anyone with it
   can act as the bot. If it leaks, send /revoke to @BotFather and save the new one.
2. Click "Get a pairing code" and send the code to your bot in a private chat within 10 minutes.

A message that is not a reply goes to the orchestrator, the same conversation as the dashboard's
Chat: ask what is happening or what to do next. Its answer comes back to your phone with any
suggestions as tap buttons. Tap one to do it, or answer in words: its number, "yes" (when there is
one suggestion), its name, or "no". A short answer counts even if you do not use Telegram's reply.
With several repos open, start the message with "<repo>: ".

Other messages carry buttons too: Approve all for proposed items, Retry or Cancel for a failed item,
Allow and continue or Don't allow for a refused command, Accept for a stuck review, Commit them or
Stash them for a held batch, Clear and merge or Always clear for untracked files in a batch's way,
Commit them for VGAC files, Approve, Trim and approve or Reject for a proposed rule (then Write this version or
Discard it for the trimmed rules), and I've signed in for a signed-out provider. A tap is the same as replying with that word; the buttons go away once used. Only your
paired account's taps count.

Replies to AOS's other messages: to a question, your answer; to proposed items, yes; to a failed
item, retry or cancel; to a stuck review, accept or "send back ..."; to a refused command, allow or
deny; to a held batch, commit or stash; to untracked files, clear or always; to a sign-in, check.
Commands: /status (what waits on you), /plan <goal> (plan straight away), /away (work without me),
/back, /new (a fresh conversation with the orchestrator), /help.

Who can use it: only your Telegram account, in your private chat with the bot. Telegram stamps every
message with the sender's account id, which the sender cannot change, and AOS checks both the
account and the chat. The pairing code is 8 digits, lasts 10 minutes and is void after 5 wrong tries.
Anyone else who messages the bot is ignored, and you are told once a day per sender. To stop strangers
adding the bot to groups, send /setjoingroups to @BotFather and choose Disable.

### Workspaces

With a workspace open (several repositories, see the plan in docs/plan-multi-repo-workspaces.md), each card names its member, as "[web in Deck]",
and a workspace's own cards name the workspace, as "[workspace Deck]". Those cards are the held change set
cards (Retry, Revert all in Local Mode, Hold) and the push cards (Push or Retry, Dismiss). A tap or a reply
does what the dashboard's button does. /status first lists the workspace and each member: working, idle,
closed, or reference only, with how many cards wait for you. A message can start with the member's role,
as "web: ", as well as the folder name.

## Read aloud and dictation

In the chat window, "Read aloud" speaks each new question, and "Speak" dictates your
answer with the browser's speech recognition (Edge and Chrome; they send the audio to Microsoft or
Google to transcribe). Win+H, Windows dictation, works in any text box too.

### Cloned voices (optional)

Read aloud can use a copy of a real voice, yours or anyone's who
agrees, made on this PC with Chatterbox (MIT licence) from a recording. Nothing leaves this PC.
Set it up in Settings under "Read aloud voice":

1. **Install** the engine: a one-time download of about 8 GB into `voice\` (PyTorch with CUDA
   4.3 GB, the model 3 GB). It's quick with an NVIDIA graphics card, and works without one but
   slowly. It needs uv, or Python 3.10 to 3.12. It runs `voice\setup.ps1`, and you can run that
   yourself too.
2. **Add a voice:** give it a name, then **record** the line shown or **use a clip** (any audio
   file the browser can play, of any length). Pauses and silent stretches are closed up, and the
   first 20 seconds of speech are kept. Each voice is saved in `voice\voices\`.
3. **Hear a sample** of each voice, and remove any you don't want.

The chat then offers each voice, plus "Windows voice", and a speed (1.15x by default). Every
message has a Play button. AOS loads the engine when Read aloud is on (about 30 seconds) on the
graphics card with the most free memory. It needs 3 GB free and uses about 2.4 GB, because its
main model runs in bfloat16 (`AOS_VOICE_PRECISION=full` turns that off). The engine unloads after
20 quiet minutes or when AOS closes. Speech already made is kept in `voice\cache\` (up to
300 MB), so a replay is instant and never needs the engine. The voice you pick reads every message:
while the engine loads, the message waits for it (sending a chat message starts the load, so the reply
is ready to read). If it cannot load or is far too slow, a note says why and Play tries again; the
Windows voice reads only when you pick it. To compare several
recordings of one person, put them in `voice\reference` and run
`voice\.venv\Scripts\python.exe voice\samples.py`.
