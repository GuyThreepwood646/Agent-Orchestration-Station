# Other machines

Send seat-free jobs to other computers on this network, such as a spare Linux desktop or laptop, so this PC
stays free for agents. Nothing of AOS is installed on them: AOS signs in over SSH and uses their own git, bash
and tools.

Back to the [README](../README.md).

## What goes there

Two kinds of job:

- **Tests**: the batch's `test_command`.
- **Blender renders**: the 3D review's pictures (the `render` set of `aos look views`). The review script uses
  Workbench, so the machine needs Blender but no graphics card.

Unity never goes to another machine (Unity Personal allows one computer), and neither do the other
`batch_checks`, Unity and Blender tool checks, item checks, or the tests whenever `dev_server.for_batch` is on
(they need the server this PC starts). Local Mode sends nothing. Secrets, `.env` files, `worktree_setup.env`,
the worktree's ports and untracked files are never sent.

## Adding a machine

Settings, **Machines**, **Add machine**. Give it a name, its fixed IP address, the SSH user, port and key file,
the work folder, the job kinds it takes, how many jobs at once, and optional hours (such as `18:00-08:00`; it
may run past midnight). For Wake-on-LAN give its MAC address and, if needed, the broadcast address. Then press
**Check**. It checks, in order, and lists each missing piece with the command that fixes it:

1. The address. A host name instead of an IP address gets a warning: on this network a short name once reached
   the wrong PC.
2. The machine answers on its SSH port.
3. SSH signs in with the key and no prompt.
4. git, bash, tar and base64 are there.
5. One check per job kind: for Blender renders, `blender --version`.
6. Whether it can stay awake during jobs (`systemd-inhibit`) and whether it can be woken.

The same check reads the machine's hardware: threads, RAM, graphics cards, disks, sleep support, and the time
of one fixed short benchmark (hashing 200 MB). **Keep this machine**, then **Save**. **Check again** on a
machine in the list reads the hardware again.

## How a job is placed

A job goes to a machine that is on, takes its kind, is within its hours and has a free slot: the least loaded
first, then the fastest by its benchmark. When none qualifies, the job runs on this PC. Every job gets a row in
the jobs table of `.aos\state.db` with its kind, batch, commit, machine, state, times and deadline.

- **Time limits** are this PC's, scaled by how much slower the machine ran the benchmark (never shorter than
  this PC's, at most four times it).
- **A machine that does not answer** is woken when it has a MAC address: AOS sends a Wake-on-LAN packet from
  this PC and waits once, up to `wake_wait_s`. A machine with no MAC address shows **cannot be woken**. If it
  still does not answer, or anything before the job starts fails (the push, checkout or setup), the job runs
  on this PC and the batch log says why.
- **A test that fails there** runs once more, on another free machine or on this PC, before any item is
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

`machines` is a list, one row per machine:

| Key | Default | |
|---|---|---|
| `name` | the address | unique |
| `address` | `""` | a fixed IP address |
| `user`, `port` | `""`, `22` | the SSH login |
| `identity_file` | `""` | private key; empty = ssh's default keys |
| `folder` | `~/aos-remote` | where AOS works there, kept between runs |
| `kinds` | `["test"]` | `test`, `blender-render` |
| `slots` | `1` | jobs at once |
| `hours` | `""` | such as `18:00-08:00`; empty = any time |
| `mac`, `broadcast` | `""` | Wake-on-LAN; no MAC = cannot be woken; broadcast empty = `255.255.255.255` |
| `setup_command` | `""` | tests: run there before each run, through `bash -lc` |
| `test_command` | `""` | tests: the command there; empty = `test_command` |
| `connect_timeout_s`, `wake_wait_s` | `5`, `90` | seconds |
| `enabled` | `true` | |
| `hardware` | `{}` | read by the check |

`machines` is a trusted setting, like `test_command`: a repository's own config cannot set it until you trust
that config. An older `remote_tests` setting (one test machine) becomes the first row when AOS loads it.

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
