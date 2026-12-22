# A test machine

Run each batch's tests on another computer, such as a Linux laptop, so this PC stays free for agents.

Back to the [README](../README.md).

## What it does

With Settings, **Test machine**, on, the batch's `test_command` runs on that machine over SSH:

1. AOS pushes the commit under test to a bare repository there (`~/aos-remote/<project>-<id>.git`).
2. It checks the commit out into a folder kept between runs (`~/aos-remote/<project>-<id>`). Untracked files
   are removed; git-ignored ones, such as `node_modules`, `.venv` and caches, stay, so installs are not
   repeated.
3. It runs **Setup there**, if set, then the tests, under the batch's time limit.

Only the tests' own exit code decides the batch. If the machine does not answer within
`connect_timeout_s`, or the push, checkout or setup fails, the tests run on this PC as before and the
batch log says why. One batch at a time per project runs there; a second one waits for it.

What stays on this PC: the other `batch_checks`, Unity and Blender checks, item checks, and the tests
whenever `dev_server.for_batch` is on (they need the server this PC starts). `worktree_setup.env` and the
worktree's ports are not sent.

| Config key | Default | |
|---|---|---|
| `remote_tests.enabled` | `false` | |
| `remote_tests.host` | `""` | `user@host`, or a `Host` from `~/.ssh/config` |
| `remote_tests.port` | `22` | |
| `remote_tests.identity_file` | `""` | private key; empty = ssh's default keys |
| `remote_tests.folder` | `~/aos-remote` | where projects go there |
| `remote_tests.setup_command` | `""` | run there before each test run, through `bash -lc` |
| `remote_tests.test_command` | `""` | the command there; empty = `test_command` |
| `remote_tests.connect_timeout_s` | `5` | |

`remote_tests` is a trusted setting, like `test_command`: a repository's own config cannot turn it on until
you trust that config.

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
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\aos_laptop" -C aos-test-machine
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

### In AOS

Settings, **Testing**, **Test machine**: tick **Use a test machine**, set **Host** to `user@192.168.1.42` and **Key file** to
`C:\Users\<you>\.ssh\aos_laptop`, then **Check connection**. Set **Setup there** to the project's install
(for example `python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt`, or `npm ci`) and,
when the test command differs on Linux, **Test command there** (for example `.venv/bin/python -m pytest -q`).
Save.

The laptop needs whatever the tests need (Python, Node, .NET and so on). Programs that the commands find
only after your shell starts should be on the `PATH` in `~/.profile`, which `bash -lc` reads.
