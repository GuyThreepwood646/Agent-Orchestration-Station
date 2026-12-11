# Third-party notices

Every package that ships with Agent Orchestration Station, with its licence. AOS is written in
Python using its standard library, and its dashboard is a single HTML page with no outside
libraries. Each package carries its own full licence text (in its folder or on its project page).
Keep this file with the app when you share it. This is information, not legal advice.

## Python packages

Installed from `requirements.txt` into `.venv` by `run.ps1`.

| Package | Version tested | Licence |
|---|---|---|
| psutil | 7.2.2 | BSD-3-Clause |
| Pillow | 13.0.0 | MIT-CMU (HPND) |

## Downloaded on request: the Read aloud voice

Only if you install it (Settings, "Read aloud voice", or `voice\setup.ps1`), into `voice\.venv` and
`voice\models`. Nothing here is shipped with AOS; each package keeps its own licence in `voice\.venv`.

| Package | Licence |
|---|---|
| Chatterbox (`chatterbox_tts`) and its model | MIT |
| PyTorch and torchaudio | BSD-3-Clause |
| Everything else, pinned in `voice\requirements-lock.txt` | each package's own (mostly MIT, BSD and Apache-2.0) |

## Installed only when you press Install: Playwright for the web pack

Only if you press **Install** on a Playwright row in Settings, Requirements. It is not in
`requirements.txt` and nothing is installed or downloaded before then. AOS installs the `playwright`
Python package into `.venv` and Chromium into the folder you choose. Neither is shipped with AOS; each
keeps its own licence in that folder.

| Package | Version tested | Licence |
|---|---|---|
| playwright (Playwright for Python) | 1.66.0 | Apache-2.0 |
| Chromium, downloaded by Playwright when you press Install (not shipped with AOS) | not pinned | The Chromium project's BSD-style licence; third-party parts under their own terms |

## Not shipped: programs AOS starts

AOS runs these command-line tools if you install them. It does not include or redistribute them;
each comes from its maker under its own terms, and you agree to those terms when you install it.

| Tool | Command | Terms |
|---|---|---|
| Claude Code | `claude` | Anthropic's terms for Claude Code |
| Antigravity | `agy` | Google's terms for Antigravity |
| Codex CLI (ChatGPT) | `codex` | OpenAI's terms; the CLI itself is open source (Apache-2.0) |
| Ollama | `ollama` | MIT; each model you pull has its own licence |
| Unity | `Unity.exe` | Unity's licence (Personal or Pro) |
| Blender | `blender` | GPL |
| Git | `git` | GPL-2.0 |
| Video Game Asset Creator (VGAC) | local app, by default on port 8765 (`vgac.url`) | its maker's terms |
| uv (optional, for the voice setup) | `uv` | MIT or Apache-2.0 |
