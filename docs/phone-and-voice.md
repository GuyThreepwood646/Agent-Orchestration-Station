# Phone and voice

Answer agents from your phone in two ways. Telegram sends you alerts and takes short replies. The full
dashboard on your phone, over NordVPN Meshnet, shows the same dashboard as the PC, except folder
pickers and the phone settings. You can also hear questions read aloud and dictate answers.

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

Pictures go both ways. A card that names pictures (a question about a screenshot, a stuck review's
evidence) is followed by up to 4 of them as photos, each a reply to the card; replying to a photo answers
the card. Send a photo, with or without a caption, to show it to the orchestrator, or as a reply to a
question to answer with it. AOS keeps it in the project, as a picture pasted in the dashboard, and adds
its path to the message. Pictures from anyone but your paired account are never fetched.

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

With a workspace open (several repositories, see [workspaces](workspaces.md)), each card names its member, as "[web in Deck]",
and a workspace's own cards name the workspace, as "[workspace Deck]". Those cards are the held change set
cards (Retry, Revert all in Local Mode, Hold) and the push cards (Push or Retry, Dismiss). A tap or a reply
does what the dashboard's button does. /status first lists the workspace and each member: working, idle,
closed, or reference only, with how many cards wait for you. A message can start with the member's role,
as "web: ", as well as the folder name.

## Dashboard on your phone (NordVPN Meshnet)

You can open the full AOS dashboard on your phone, so you can follow and answer agents when you are
out. The phone reaches the PC over NordVPN Meshnet, a private link between your own devices. It is
off by default. Follow the steps in order.

### What you get and what it needs

1. You need a NordVPN account, with the NordVPN app on the PC and on the phone, both signed in to the
   same account. Your own devices on one account connect automatically, up to 10 devices.
2. Meshnet must be turned on in both apps. The steps are below.
3. The PC must be awake, with AOS running. When AOS is closed or the PC sleeps, the phone cannot
   connect.
4. The phone shows the same dashboard as the PC. What opens a window on the PC (folder and file
   pickers, signing in to a provider, opening VGAC) and the settings for the phone work only on the PC.
5. The address starts with http, not https. The browser may say the page is "not secure". That is
   expected: there is no HTTPS, but Meshnet encrypts the traffic between your two devices. That holds only
   while Meshnet is on. **Open the address only with Meshnet on, and close the AOS tab before you turn
   Meshnet off.** Without Meshnet the phone would look for the address on whatever network it is on, and
   a hostile network could answer with a page of its own.
6. Dictation with "Speak", the copy buttons and browser alerts do not work on the phone. Use the
   keyboard's own dictation instead, and keep Telegram for alerts.
7. A paired phone has full control of AOS, and AOS runs commands on the PC. Keep a screen lock on
   the phone.

### On the PC: Meshnet

1. Open NordVPN and sign in if asked.
2. Click "Devices in Meshnet" in the left menu.
3. Turn on the "Meshnet" switch.
4. Find this PC's Meshnet address on the "This device" card. It looks like `100.64.0.10`. You will
   enter it in AOS.
5. When the phone is on Meshnet, it appears under "Personal devices". Open its three-dot menu and
   choose "Manage device". Then set its permissions:
   1. "Remote access to your device": keep it on. It lets the phone connect to this PC. It is on by
      default.
   2. Traffic routing: turn it off. This stops the phone sending its internet traffic through this PC.
   3. "Access to your local network when routing traffic through your device": turn it off.
   4. "Receiving files from linked device" (under "File sharing permissions"): turn it off.

### On the phone: Meshnet

Android:

1. Open NordVPN, sign in, tap "Products", then "Meshnet".
2. Turn on the "Meshnet" switch. If asked to set up a VPN connection, accept it.
3. Your phone's Nord name and Meshnet IP appear. Keep the IP. You will enter it in AOS.

iPhone:

1. Open NordVPN, sign in, tap "Products" at the bottom, then "Meshnet".
2. Tap "Turn on". If asked for permission to add VPN configurations, tap "Allow", then tap "Turn on"
   again if needed.
3. A "Meshnet is on!" sheet shows your device's Nord name and Meshnet IP. To see the IP later, go to
   "Manage devices", then "Your devices".

To copy the PC's address to the phone on Android, go to "Products", "Meshnet", "Manage devices",
open the three-dot menu next to the PC, and choose "Copy device's IP address".

### On the PC: AOS settings

1. In AOS, open a repository if none is open (Settings shows only then), and go to Settings, Phone. Find the group "Dashboard on your phone".
2. Pick this PC's Meshnet address in the list. It shows the Meshnet addresses found on this PC.
3. Type the phone's Meshnet address, for example `100.64.0.20`.
4. Click "Save". Leave the switch off for now.

### Windows Firewall

AOS makes the firewall rule for you to run. It never runs it itself.

1. In the same group, AOS shows a firewall command. Click "Copy".
2. Open PowerShell as administrator: click Start, type PowerShell, right-click "Windows PowerShell",
   and choose "Run as administrator".
3. Paste the command and press Enter. With the example addresses, it looks like this:

   ```text
   New-NetFirewallRule -DisplayName "AOS phone dashboard" -Direction Inbound -Action Allow -Protocol TCP -LocalAddress 100.64.0.10 -LocalPort 8877 -RemoteAddress 100.64.0.20
   ```

4. The rule lets only the phone's address reach port 8877 on the PC's Meshnet address.
5. Run it before you turn the switch on. The first time AOS listens, Windows may ask about Python.
   Do not press Cancel. Cancel can create a Block rule for Python, and a Block rule wins over the
   Allow rule above. Allowing Python in that prompt is wider than needed, because it is not limited
   to your phone.
6. If the phone still cannot connect, look for a Block rule for Python. Open Windows Defender
   Firewall with Advanced Security, click "Inbound Rules", and find the rules named python. If one
   has the Action "Block", right-click it and choose "Disable Rule".
7. If either Meshnet address changes, save the new address in AOS, pair the phone again, and replace
   the rule. In PowerShell as administrator, run this, then run the new command AOS shows:

   ```text
   Remove-NetFirewallRule -DisplayName "AOS phone dashboard"
   ```

### Pair the phone

1. In Settings, Phone, turn on "Serve the dashboard to my phone". The status should say "On. No phone
   paired yet."
2. Click "Get a pairing code". An 8-digit code shows on the PC. It is good for 10 minutes.
3. On the phone, open a browser (Chrome on Android, Safari on iPhone) and go to
   `http://100.64.0.10:8877`. Type http, not https.
4. Type the code. Spaces are accepted. You have 5 tries. After 5 wrong tries the code is void, so
   click "Get a pairing code" again. When the code is right, the dashboard opens.
5. Only one phone can be paired at a time. Pairing a new phone replaces the old one.

### Check it is private

1. From another device that is not on your Meshnet, such as a laptop on another network, open
   `http://100.64.0.10:8877`. It must not load.
2. On your home Wi-Fi, close the AOS tab, turn Meshnet off on the phone, and open the address in a private
   (incognito) tab. It must not load. The private tab keeps the pairing out of this test.
3. Close the private tab and turn Meshnet back on. The dashboard loads again.

### How it looks on a phone

On a narrow screen the dashboard has the same functions in a different arrangement:

1. A sentence at the top says how many agents work, what waits, and how many things need you.
2. The project's other controls (Repositories, Work without me, Merge and test, Clear finished, Restart AOS and
   the rest) are under "More", each with a line saying what it does.
3. Needs you comes first, each card under a plain heading. Suggestions you can ignore are folded under
   "Show optional suggestions".
4. Tables are lists of cards. "Details" or "All figures" opens the rest of a row, "Filter this list" shows the
   filters, and "Show all" lists every row.
5. Settings pages are picked from a list, and each setting's explanation is written under it.

### Add it to your home screen

Use the browser's own option. In Chrome on Android, open the menu and choose "Add to Home screen".
In Safari on iPhone, tap the Share button and choose "Add to Home Screen".

### If it does not work

1. The page does not load at all:
   1. Check that Meshnet is on in the NordVPN app on both devices.
   2. Check that the PC is awake and AOS is running.
   3. Check that the address in the browser is the PC's Meshnet address from Settings, with port
      8877, and that it starts with http.
   4. Check that the firewall rule ran, and look for a Block rule for Python (see Windows Firewall).
2. The page says "not paired", or the pairing page shows again: the phone was unpaired, another phone
   was paired since, the code was used or has expired, or the browser does not keep cookies. Get a
   new code and pair again.
3. Settings says the address is not on this PC: NordVPN is not started or Meshnet is off on the PC.
   Start NordVPN on the PC and turn on Meshnet. AOS checks again every few seconds, so wait a minute,
   then reload the page.
4. It works on Wi-Fi but not on mobile data: check that Meshnet is on in the phone's NordVPN app
   while on mobile data, and that NordVPN is still on at the PC.

### Turning it off or losing the phone

1. To stop phone access, turn off "Serve the dashboard to my phone" in Settings, Phone. The phone
   can no longer connect.
2. If the phone is lost or sold, in Settings, Phone, press "Unpair". The phone loses access on its
   next request.
3. Then, in NordVPN on the PC, open "Devices in Meshnet", open the phone's three-dot menu, and choose
   "Unlink this device".

## Read aloud and dictation

In the chat window, "Read aloud" speaks each new question, and "Speak" dictates your
answer with the browser's speech recognition (Edge and Chrome; they send the audio to Microsoft or
Google to transcribe). Win+H, Windows dictation, works in any text box too.

### Cloned voices (optional)

Read aloud can use a copy of a real voice, yours or anyone's who
agrees, made on this PC with Chatterbox (MIT licence) from a recording. Nothing leaves this PC.
Set it up in Settings, Voice:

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
