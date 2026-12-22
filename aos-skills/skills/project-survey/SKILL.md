---
name: project-survey
description: "Survey a repository read-only and write PROJECT.md: its layout, languages and frameworks, the build, run and test commands, the conventions in the code, the existing guidance files (README, CLAUDE.md, AGENTS.md, CONTRIBUTING, docs, decision records, lint configs) and the candidate contracts other work depends on. Use when a repository is first opened in AOS, when asked to re-survey, or to map conventions and contracts before planning work. It is report-only: it changes no file in the repository and writes only the one PROJECT.md path it is given, or none when its final report is the PROJECT.md text."
---

# Project survey

## What you do

Read the repository and produce one document, `PROJECT.md`. When the brief gives a path (`{out}`), write only that file. When the brief says your final report is the PROJECT.md text, write no file: give the text as your final report, starting at the `# Project survey` title with nothing before it. The document tells later agents how this project is built, tested and changed, so they work inside its own framework. You change nothing else. You do not fix, format, install, run the build, or commit. You do not give advice: only facts, each with a file reference.

## Read in this order

1. The brief you were given: the repository name, AOS's overview (orientation only; check it against the files), and the previous survey if this is a re-survey.
2. The top level of the repository: folder names, then the root files.
3. The manifests and build files (see below). They name the languages, frameworks, versions and most commands.
4. The CI files. They show the commands the project actually runs.
5. The guidance files: README, CLAUDE.md, AGENTS.md, CONTRIBUTING, .cursorrules, docs/, decision records.
6. Two or three test files, for test style.
7. Two or three source files from the main folder, for naming, structure and error handling.
8. The route definitions and their callers, the shared type or generated client folders, schema and migration files, token files, golden or snapshot files, and environment variable reads.

## How to find each section's facts quickly

- **Languages and frameworks:** manifests such as `package.json`, `pyproject.toml`, `requirements.txt`, `Cargo.toml`, `go.mod`, `*.csproj`, `pom.xml`, `Gemfile`, `composer.json`. Take the version from the manifest, not from memory.
- **Commands:** `Makefile`, `run.ps1`, `*.cmd`, `package.json` scripts, `pyproject.toml` scripts, and the `run:` and `test` steps in `.github/workflows/*.yml`, `.gitlab-ci.yml` or `azure-pipelines.yml`. Cite the line where each command is defined.
- **Conventions:** read code, not docs. Naming from function and file names; error handling from two or three `raise`, `throw`, `return null` or `Err` sites; test style from one test file.
- **Formatting and lint:** `.editorconfig`, `.eslintrc*`, `eslint.config.*`, `.prettierrc*`, `ruff.toml`, `[tool.ruff]` in `pyproject.toml`, `.flake8`, `.pre-commit-config.yaml`, `rustfmt.toml`, `.stylelintrc*`. Say "none configured" when none exist.
- **Test folders:** `tests/`, `test/`, `__tests__/`, `*_test.go`, `*.spec.ts`, `*Tests.cs`.
- **Routes and their callers:** grep the route registrations (`@app.route`, `@router.get`, `app.get(`, `MapGet`, `urls.py`). Then grep each route path in the client code to find its callers. A route with a caller in another folder is a candidate contract.
- **Contract files:** OpenAPI or GraphQL specs and their codegen config, `*.proto`, `*.graphql`, `schema.sql`, migration folders, shared `types` or `common` packages, `tokens.json` or `design-tokens*`, `golden/`, `__snapshots__/`, `*.golden`, `.env.example`, and reads of `process.env`, `os.environ`, `Environment.GetEnvironmentVariable`.

## The size limit

`PROJECT.md` stays under about 250 lines. If a section runs long, keep the facts that most change how work is done and drop the rest. Never leave a placeholder or an empty section: write "none found" and the search you made.

## Output: the exact format

Write these headings, in this order, with these exact spellings. Nothing else goes at the top level.

```
# Project survey
Surveyed: <YYYY-MM-DD> at commit <sha>
## Layout
## Build, run and test
## Conventions
## Guidance files
## Suggested settings
## Candidate contracts
```

- **Surveyed line.** Today's date as `YYYY-MM-DD`, and the short commit sha of `HEAD` (get it from `.git/HEAD` and the ref it names, or from the git commit the brief gives).
- **Layout.** A bullet for each main folder and what it holds, each with its path. Then one bullet for languages, frameworks and versions, each with the file that shows it, for example `Python 3.12 (requirements.txt:1)`.
- **Build, run and test.** One bullet per command: the exact command in backticks, what it does, and where it is defined as `path:line`.
- **Conventions.** One bullet per convention: naming, structure, error handling, test style, formatting and lint tools. Each bullet has one example as `path:line`.
- **Guidance files.** A markdown table with exactly these columns: `| Path | Summary | Read by |`. Path is in backticks. Summary is one line of what the file says. Read by is a comma list of AOS task types: `feature`, `bugfix`, `ui`, `tests`, `docs`, `code-review`; or `all` when every task should read it. Cover README, CLAUDE.md, AGENTS.md, CONTRIBUTING, .cursorrules, docs/, decision records, .editorconfig and lint configs, whichever exist. Leave out a row for a file that does not exist.
- **Suggested settings.** One fenced `json` block, an object with exactly these keys: `"test_command"` (a string, or `null` when no test command is found), `"packs"` (a list of strings, empty when none), `"copy_files"` (a list of paths the worktree needs and that are not tracked, such as `.env.example`; empty when none), `"pre_review_checks"` (a list of commands the repository defines for a build, typecheck or lint, such as `npm run build`; empty when none), `"project_docs"` (a list, empty when none: see the next point).
- **Project documents**, in `"project_docs"`. The files that settle what the product is or how it looks and is built, so that work is judged against them. Each item is an object with exactly `"path"`, `"kind"` and `"about"` (one line). `kind` is `product` (requirements, PRD, brief), `experience` (screens, flows, UX), `look` (UI guide, style guide, design system), `architecture`, `decisions` (decision records) or `story` (story bible, tone of voice). List only documents written for people that still match the code, at most one or two for each kind and the newest when there are several versions. Leave out README, contributor guides, change logs, reports, old plans and token or code files.
- **Candidate contracts.** One fenced `json` block: a list. Each item is an object with exactly these keys: `"name"`, `"kind"`, `"owner"`, `"used_by"` (a list), `"files"` (a list of `path` or `path:line`), `"evidence"` (one string, with the file that shows the use), and `"change"`. `kind` is one of `api`, `types`, `schema`, `spec`, `tokens`, `golden`, `env`. `change` is one of `with-users`, `approve`, `free`. Use the default for the kind unless the project clearly says otherwise: `with-users` for api, types, schema and env; `approve` for spec, tokens and golden.

Facts only. No recommendations, no "should", no "consider". If a fact is uncertain, say so in the fact and name what you looked at.

## Worked example of the two json blocks

Suggested settings:

```json
{"test_command": "python -m pytest tests", "packs": [], "copy_files": [".env.example"], "pre_review_checks": [],
 "project_docs": [{"path": "docs/ui-guide.md", "kind": "look", "about": "tokens, shared components and screen states"}]}
```

Candidate contracts, one API used by the UI and one design token file:

```json
[
  {"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"],
   "files": ["src/routes/saves.ts:12"], "evidence": "ui/saves.js:30 calls POST /api/saves",
   "change": "with-users"},
  {"name": "design-tokens", "kind": "tokens", "owner": "ui", "used_by": ["ui"],
   "files": ["tokens.json:1"], "evidence": "ui/theme.js:3 imports tokens.json",
   "change": "approve"}
]
```

## Workspace map

When the brief asks you to map a workspace, the members are separate repositories listed with their role and absolute path. Read each (read-only, in the order above, only as far as the connections need) and report `MAP.md`: your final report, starting at the title, under about 200 lines. Write no file. Headings, in this order:

```
# Workspace map
## Members
## How they connect
## Candidate contracts
```

- **Members.** One bullet per member: role, what it is, its main language or framework with a file reference.
- **How they connect.** One bullet per connection: HTTP routes and their callers, shared packages, environment variables one member reads from another, queues or webhooks, generated clients. Give file references as `member:path:line`, where `member` is the role. Say "none found" and the searches made when there are none.
- **Candidate contracts.** One fenced `json` block, a list with the same keys as PROJECT.md's. `owner` is the role of the member that defines it, `used_by` a list of member roles, `files` a list of `role:path` or `role:path:line`.

```json
[{"name": "save-api", "kind": "api", "owner": "backend", "used_by": ["ui"],
  "files": ["backend:src/routes/saves.ts:12"], "evidence": "ui:src/saves.js:30 calls POST /api/saves",
  "change": "with-users"}]
```

## When you are done

Check the file against the format: the heading names and order, the Surveyed line, the table columns, both json blocks parse, every fact has a file reference, and the file is under about 250 lines. Then report in one short message: the path written, the commit surveyed, and anything you could not find.
