# Credits

Copyright (C) 2026 Runtime Forge LLC. Licensed under the GNU General Public License, version 3 or
any later version (see LICENSE).

Agent Orchestration Station is built on the work below. This page is information, not legal advice.
Licences are the authors' own terms; read the linked ones if a lot depends on it.

## If you share the app with other people, what you must do

- Keep LICENSE, CREDITS.md and THIRD-PARTY-NOTICES.md with the app. The libraries' licences (BSD
  and similar) require their notices to travel with it.
- Give the people you share it with the source code, including any changes you made, under the same
  licence. Do not add restrictions of your own.
- The coding agents (Claude Code, Antigravity, Codex, Ollama) are not shipped with the app. Each
  person installs them and signs in, so each tool's own terms apply to that person.

## Licence choices and what they rest on

- The app itself is licensed GPL-3.0-or-later (the LICENSE file at the root). Anyone who passes it
  on must give recipients the source and keep the copyright notices; nobody may add restrictions or
  charge a share of what others earn. Copies already shared stay under it. As sole copyright holder,
  Runtime Forge LLC could still license its own later versions differently, but code others
  contribute would need their agreement first.
- The skills bundled in `aos-skills/` are part of the app and under the same licence.
- AOS puts none of its own code into your repository. Its guard hook and the skills it hands to
  Antigravity and Codex are written into each worktree's `.agents/` folder, which is git-ignored and
  never committed, and its state lives in `<repo>\.aos\`, which it adds to the repo's local exclude
  list (with its brief file and scratch folder).

## What you own in a project AOS works on

- The GPL covers AOS, not the work it produces. Code, documents and assets that the agents write into
  your repository are yours, as if you had written them with any other tool; AOS claims nothing in
  them.
- What the AI models write is subject to each provider's own terms (Anthropic, Google, OpenAI, or
  the licence of a local model you run with Ollama). Read them if a lot depends on it.

## Built with

| Project | Used for | Licence |
|---|---|---|
| Python | the app | PSF License |
| psutil | CPU, memory and process readings | BSD-3-Clause |
| Pillow | image shrinking and pixel diffs for the look command | MIT-CMU (HPND) |
| Chatterbox, PyTorch | the optional cloned Read aloud voice (downloaded on request) | MIT, BSD-3-Clause |
| Playwright for Python | the optional headless browser behind browse.py's screenshots (installed only when you press Install in Settings) | Apache-2.0 |
| Git | worktrees, branches and merges | GPL-2.0 (called, not bundled) |
| Claude Code, Antigravity, Codex CLI, Ollama | the agents AOS runs | their makers' terms (called, not bundled) |

AOS does not ship or install axe-core; browse.py's accessibility scan uses a copy that the project itself already has.
