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
