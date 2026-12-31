# Third-party notices

Every package that ships with Agent Orchestration Station, with its licence. AOS is written in
Python using its standard library, and its dashboard is a single HTML page with no outside
libraries except three.js in the 3D review tab. Each package carries its own full licence text (in its folder or on its project page).
Keep this file with the app when you share it. This is information, not legal advice.

## Python packages

Installed from `requirements.txt` into `.venv` by `run.ps1`.

| Package | Version tested | Licence |
|---|---|---|
| psutil | 7.2.2 | BSD-3-Clause |
| Pillow | 13.0.0 | MIT-CMU (HPND) |
| yt-dlp | 2026.12.12 | Unlicense |

## Shipped with AOS: three.js, for the 3D review tab

In `aos/static/vendor/three`, unchanged from the npm package `three` 0.188.0
(https://registry.npmjs.org/three/-/three-0.188.0.tgz): the core module, `OrbitControls`, `GLTFLoader`
and the two utility files it imports. Its licence is in `aos/static/vendor/three/LICENSE`.

| Package | Version | Licence |
|---|---|---|
| three (three.js) | 0.188.0 | MIT |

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

## Shipped with AOS: planning guides from BMAD

The New project wizard hands its planning sessions guides from two projects of BMad Code, LLC. They are in
`aos-planning/refs`, unchanged; `aos-planning/manifest.json` lists each file with its source and hash.

| Source | Version | Licence |
|---|---|---|
| BMAD-METHOD (https://github.com/bmad-code-org/BMAD-METHOD), in `refs/bmod` | v7.2.1, commit 5b9138e610fb5f9d16e302b4be3f5f031f440864 | MIT |
| BMad Game Dev Studio (https://github.com/bmad-code-org/bmad-module-game-dev-studio), in `refs/gds` | commit 1bea732e987ecf8d9c1b82695daf8b8c1954edf5 | MIT |

BMad, BMad Method, BMad Core, BMAD-CORE and BMAD-METHOD are trademarks of BMad Code, LLC. The licences below
do not cover them, and AOS is not made or endorsed by BMad Code, LLC.

### Licence of BMAD-METHOD

```
MIT License

Copyright (c) 2025 BMad Code, LLC

This project incorporates contributions from the open source community.
See [CONTRIBUTORS.md](CONTRIBUTORS.md) for contributor attribution.

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

TRADEMARK NOTICE:
BMad(TM), BMad Method(TM), and BMad Core(TM) are trademarks of BMad Code, LLC, covering all
casings and variations (including BMAD, bmad, BMadMethod, BMAD-METHOD, etc.). The use of
these trademarks in this software does not grant any rights to use the trademarks
for any other purpose. See [TRADEMARK.md](TRADEMARK.md) for detailed guidelines.
```

### Licence of BMad Game Dev Studio

```
MIT License

Copyright (c) 2026 BMad Code, LLC

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

TRADEMARK NOTICE:
BMad(TM) , BMAD-CORE(TM) and BMAD-METHOD(TM) are trademarks of BMad Code, LLC. The use of these
trademarks in this software does not grant any rights to use the trademarks
for any other purpose.
```

Contributors to BMAD-METHOD are listed at https://github.com/bmad-code-org/BMAD-METHOD/blob/main/CONTRIBUTORS.md.
