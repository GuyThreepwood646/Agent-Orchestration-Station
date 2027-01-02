# Other machines

Send seat-free jobs to other computers on this network, such as a spare Linux desktop or laptop, so this PC
stays free for agents. Nothing of AOS is installed on them: AOS signs in over SSH and uses their own git, bash
and tools.

Back to the [README](../README.md).

The list of machines is one list for all of AOS, kept in this PC's app settings (`.aos-app.json`), so a machine
is added once and every project can use it. Each project picks what it sends to each machine (tests, Blender
renders, or nothing) and its own setup and test commands there.

## What goes there

Two kinds of job:

- **Tests**: the batch's `test_command`.
- **Blender renders**: the 3D review's pictures (the `render` set of `aos look views`). The review script uses
  Workbench, so the machine needs Blender but no graphics card.

Unity never goes to another machine (Unity Personal allows one computer), and neither do the other
`batch_checks`, Unity and Blender tool checks, item checks, or the tests whenever `dev_server.for_batch` is on
(they need the server this PC starts). Local Mode sends nothing. Secrets, `.env` files, `worktree_setup.env`,
the worktree's ports and untracked files are never sent.

## The Machines page

Settings, **Machines** (under Every project) shows one card per computer:

- **Connection**: online, not answering but can be woken, offline, or not checked yet, with how long ago it was
  read. The page never signs in on its own: it shows the reading AOS last took to place a job. **Check now**
  takes a fresh one (one short SSH call).
- **Now**: the AOS jobs there, from every project and computer (kind, project, batch or session, and what each
  reserves), or Idle, and its room: threads reserved, CPU in use and RAM free. Above this PC's busy line it says
  new jobs go elsewhere for now.
- **This project sends**: Tests and Blender renders, each on or off for the project open now, with what it means
  or why it is unavailable (no test command in this project, a test command that starts Unity or Blender, which
  always run here, or a tool or Blender not installed there). Settings > Testing > Project setup offers the fix.
- **Hours** and **Wake**: when it takes jobs, and whether it can be woken (and how to fix it when it cannot).
- The hardware, in one quiet line at the bottom. Only graphics cards are listed.

**Check setup** runs the full check below again. Edit, Remove and Wake are on the card.

## Finding machines

Settings, **Machines**, **Find machines** lists the computers on this PC's local networks that answer on SSH
port 22. It reads this PC's own networks (skipping VPN, virtual and link-local adapters), tries a short
connection to port 22 on each address of the surrounding /24, at most four networks and in parallel, then reads
the ARP table for each answer's MAC address and asks DNS for a name. It takes about ten seconds. Nothing signs
in and nothing is sent beyond that connection attempt. Addresses already kept show **Kept as** the machine's
name; **Add this machine** opens Add machine with the address, MAC and broadcast address filled in.

The MAC that Find shows is the one the machine answered with. On a machine that is on Wi-Fi, that is its Wi-Fi
card, which cannot wake it: the check below suggests the wired port's MAC when the cable is in.

## Adding a machine

Settings, **Machines**, **Add machine**. Give it a name, its fixed IP address, the SSH user, port and key file,
the work folder, what this project sends to it, optional hours (such as `18:00-08:00`; it may run past
midnight) and, if you want one, a cap on jobs at once (empty: none; its live room decides). For Wake-on-LAN give its MAC address and, if needed, the broadcast address. Then press
**Check**. It checks, in order, and lists each missing piece with the command that fixes it:

1. The address. A host name instead of an IP address gets a warning: on this network a short name once reached
   the wrong PC.
2. The machine answers on its SSH port.
3. SSH signs in with the key and no prompt.
4. git, bash, tar and base64 are there.
5. One check per job kind: for Blender renders, `blender --version`.
6. Whether it can stay awake during jobs (`systemd-inhibit`) and whether it can be woken.

The same check reads the machine's hardware, in one SSH call run in a login shell (as jobs run): the CPU model,
threads, total and free RAM, graphics cards (display controllers only), disks, free space in the work folder,
each network link (wired, Wi-Fi or VPN, whether it is up, its speed and MAC), battery or mains power, the
versions of dotnet, python3, node and blender, sleep support, and the time of one fixed short benchmark
(hashing 200 MB). Each version query stops after 20 seconds.

### Suggested roles

Under the check's results, AOS suggests which jobs this project should send to the machine, each with its
reason, and shows its room, followed by warnings:

- **Tests**, when every open project's test command finds its tool there: `dotnet` for `dotnet test ...`,
  `python3` for `python`, `pytest` or `uv`, `node` for `npm`, `npx`, `yarn` or `pnpm`, otherwise the command's
  first word. **Test command there**, when set, is what it checks.
- **Blender renders**, when Blender is installed. Renders use Workbench, so no graphics card is needed.
- **Room**: its threads and RAM, the RAM left after this PC's headroom, and about how many test runs (at the
  default reservation of 2 threads and 2 GB) or Blender renders fit while nobody else uses it. No count is set
  from this: jobs go there while its live readings show room.
- **Warnings**: on Wi-Fi only (pushes are slower), a VPN up (it can change routing), running on battery, less
  than 10 GB free in the work folder, and no Wake-on-LAN (it needs a wired connection), a MAC address that is
  not the wired port's, or Wake-on-LAN turned off on that port.

**Use these suggestions** sets what this project sends (and the MAC address to the wired port's, when
the row has none or the wrong one). Nothing changes until you press it, and you can still change every field.
**Keep this machine**, then **Save**. **Check setup** on a machine in the list reads the hardware again and
offers the suggestions for that row.

## How a job is placed

A job goes to a machine the way AOS admits work on this PC: by room. A machine qualifies when it is on, this
project sends it that kind of job, it is within its hours, and it has room:

- **Live readings**: one short SSH call reads its threads, total and available RAM, CPU use over half a second,
  and each NVIDIA card's used and total memory (`nvidia-smi`, when there is one). A reading is kept for about
  20 seconds and taken only when a job is waiting for a machine. A machine that does not answer has no room.
- **Reservations**: each job reserves threads, RAM and graphics memory. A Blender render reserves
  `tools.blender`'s `cpu`, `ram_gb` and `vram_gb`; a test reserves the project's **Each test job reserves**
  (`test_reservation`, 2 threads and 2 GB by default). On a machine with no NVIDIA card, graphics memory counts
  as RAM.
- **Room**: what is reserved there plus the job's need fits within its threads and its RAM less this PC's RAM
  headroom, the need fits in its available RAM less that headroom, its CPU use is not above this PC's busy line
  (100% less `limits.cpu_headroom_pct`), and the need fits on its roomiest card less `limits.vram_headroom_gb`.
  **Most jobs at once** (`slots`), when set, is a hard cap on top. Someone using the machine shows up in its
  readings and pushes work elsewhere.

Among the machines with room, the one with the most free threads, weighted by its benchmark, wins. When none has
room, a machine that did not answer and can be woken is woken; otherwise the job runs on this PC and the batch
log says why. Every job gets a row in the jobs table of `.aos\state.db` with its kind, batch, commit, machine,
state, times and deadline.

### The reservation ledger

What is reserved is kept on the machine itself, in `.aos-ledger` in its work folder, one line per job: when it
expires (the job's deadline, by the machine's clock), the threads, RAM and graphics memory it holds, an id and
who holds it (this PC's name, the project, the process and the job). The job's own SSH call takes the
reservation under a lock (`flock`, or a lock folder where there is none), checking the room again at that
moment, and gives it back when the job ends. Every project, session and render process on this PC, and a
second computer running AOS, sees the same reservations. A job that crashes leaves an entry that drops out once
it expires. A machine that has no room by the time the job starts is passed over for the next one.

- **Time limits** are this PC's, scaled by how much slower the machine ran the benchmark (never shorter than
  this PC's, at most four times it).
- **A machine that does not answer** is woken when it has a MAC address: AOS sends a Wake-on-LAN packet from
  this PC and waits once, up to `wake_wait_s`. A machine with no MAC address shows **cannot be woken**. If it
  still does not answer, or anything before the job starts fails (the push, checkout or setup), the job runs
  on this PC and the batch log says why.
- **A test that fails there** runs once more, on another machine with room or on this PC, before any item is
  blamed. The second result decides.
- **No result by the deadline**: AOS gives up on the machine and runs the job here. A result that arrives after
  that is dropped, and the log says so.
- **Awake while working**: each job runs under `systemd-inhibit --what=sleep:idle`, so the machine stays awake
  only while it works; its screen may still turn off.

## What comes back

Each job kind names the files it returns, copied back over the job's own SSH connection after its output:

- A test returns its output, and any of `junit*.xml`, `test-results/`, `TestResults/`, `coverage.xml` and
  `reports/` that the run wrote, into `.aos\logs\batch-<id>-results\job-<job id>`.
- A render returns its pictures and `manifest.json` into the review folder, as if Blender had run here.

## Tests on a machine

1. AOS pushes the commit under test to a bare repository there (`~/aos-remote/<project>-<id>.git`).
2. It checks the commit out into a folder kept between runs (`~/aos-remote/<project>-<id>`). Untracked files
   are removed; git-ignored ones, such as `node_modules`, `.venv` and caches, stay, so installs are not
   repeated.
3. It runs **Setup there**, if set, then the tests, under the time limit.

Only the tests' own exit code decides the batch. One batch at a time per project runs on one machine; a second
one waits for it.

## Settings

The machine list is `machines` in the app settings (`.aos-app.json`), one row per machine:

| Key | Default | |
|---|---|---|
| `name` | the address | unique |
| `address` | `""` | a fixed IP address |
| `user`, `port` | `""`, `22` | the SSH login |
| `identity_file` | `""` | private key; empty = ssh's default keys |
| `folder` | `~/aos-remote` | where AOS works there, kept between runs; holds the reservation ledger |
| `slots` | `0` | an optional hard cap on AOS jobs there at once, from all projects; `0` = none |
| `hours` | `""` | such as `18:00-08:00`; empty = any time |
| `mac`, `broadcast` | `""` | Wake-on-LAN; no MAC = cannot be woken; broadcast empty = `255.255.255.255` |
| `connect_timeout_s`, `wake_wait_s` | `5`, `90` | seconds |
| `enabled` | `true` | |
| `hardware` | `{}` | read by the check: CPU, RAM, graphics, disks, links, power, tool versions, free space |

The app list is this PC's own file, so it needs no repository trust. Each project's `.aos\config.json` keeps:

| Key | Default | |
|---|---|---|
| `machine_use` | `{}` | by machine name: `kinds` (`test`, `blender-render`), `setup_command` (tests: run there before each run, through `bash -lc`) and `test_command` (tests: the command there; empty = `test_command`). A machine not named sends nothing from this project |
| `test_reservation` | `{"cpu": 2, "ram_gb": 2.0, "vram_gb": 0.0}` | what one test job reserves on a machine |

`machine_use` is a trusted setting, like `test_command`: a repository's own config cannot set it until you trust
that config.

Before this list was app-wide, each project kept its own `machines` rows. When AOS opens a trusted project that
still has them, it merges them into the app list: the same name, or the same address, is one machine, and when
they differ the row with the newer hardware check wins (the project's event log says what was kept). The old
`slots` count is not carried over. The project keeps its kinds and commands from those rows, and its
`.aos\config.json` is not changed until you save its Settings, which writes `machine_use` in their place. An
older `remote_tests` setting (one test machine) becomes such a row first.

## Setting up a Linux laptop

On the laptop (Ubuntu), in a terminal:

```bash
sudo apt install -y openssh-server git
sudo systemctl enable --now ssh
hostname -I
```

The last line prints the laptop's address, such as `192.168.1.42`. Reserve that address for the laptop in
your router (often called a DHCP reservation), so it does not change.

### Keep it awake while plugged in, lid closed

```bash
sudo mkdir -p /etc/systemd/logind.conf.d
printf '[Login]\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n' | sudo tee /etc/systemd/logind.conf.d/aos-lid.conf
gsettings set org.gnome.settings-daemon.plugins.power sleep-inactive-ac-type 'nothing'
```

The first two lines stop a closed lid from suspending the laptop while it is on power; on battery it still
sleeps. The last stops the desktop's own idle suspend on power (Settings, Power, Automatic Suspend, "Plugged
In" off is the same). Restart the laptop once for the lid setting to take effect.

With full-disk encryption, a restarted laptop waits at its unlock screen until someone types the
passphrase there, and SSH is not up until then (unless the disk unlocks with the TPM). Until it is
unlocked, batches run their tests on this PC.

### Log in from this PC with a key

In PowerShell on this PC, make a key for AOS. Press Enter at both passphrase prompts, leaving it empty: AOS cannot type one.

```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\aos_laptop" -C aos-machine
```

Copy it to the laptop (each command asks for the laptop's password). Copy the file itself: piping it
from Windows PowerShell adds a byte-order mark that makes the laptop ignore the key.

```powershell
scp "$env:USERPROFILE\.ssh\aos_laptop.pub" user@192.168.1.42:aos_laptop.pub
```

```powershell
ssh user@192.168.1.42 "mkdir -p ~/.ssh && chmod 700 ~/.ssh && cat ~/aos_laptop.pub >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys && rm ~/aos_laptop.pub"
```

Then log in once with the key, and answer `yes` to the host key question:

```powershell
ssh -i "$env:USERPROFILE\.ssh\aos_laptop" user@192.168.1.42 "echo it works"
```

### Let AOS keep it awake and wake it

AOS runs each job under `systemd-inhibit`, which every systemd Linux has. For Wake-on-LAN, turn it on in the
machine's BIOS or UEFI settings and for its wired network card, then note the card's MAC address:

```bash
sudo apt install -y ethtool
ip link
sudo ethtool -s <card, such as enp3s0> wol g
```

`ethtool -s` lasts until the next restart; to keep it, add `ethernet.wake-on-lan magic` to the connection in
NetworkManager (`nmcli connection modify "<connection>" 802-3-ethernet.wake-on-lan magic`).

For Blender renders: `sudo apt install -y blender` (or `sudo snap install blender --classic`).

### In AOS

Settings, **Machines**, **Add machine**: set **IP address** to `192.168.1.42`, **User** to `user` and **Key file** to
`C:\Users\<you>\.ssh\aos_laptop`, tick the job kinds, then **Check**. Set **Setup there** to the project's install
(for example `python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`, or `npm ci`) and,
when the test command differs on Linux, **Test command there** (for example `.venv/bin/python -m pytest -q`).
**Keep this machine**, then Save.

The laptop needs whatever the tests need (Python, Node, .NET and so on). Programs that the commands find
only after your shell starts should be on the `PATH` in `~/.profile`, which `bash -lc` reads.
