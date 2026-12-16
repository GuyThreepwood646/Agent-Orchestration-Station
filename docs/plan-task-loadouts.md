# Plan: task loadouts

Date: 2026-12-16. Status: built; see docs/configuration.md, Task loadouts.

## Why

A project's routing lives in many places in Settings: each task type's default tier, its three tiers
(provider, model, effort), its skills, the orchestrator's and the reviewer's provider, model and effort,
and which task types plans may use. Moving between kinds of work (a cheap bug-bash, a careful design
phase, a game art push) means editing dozens of fields by hand, and moving back means remembering what
they were. A loadout is a named snapshot of those fields that the user can save, apply, update, export
and import in one step.

## What a loadout holds

Only routing, never project facts. Included:

1. `task_types.<name>`: `default_tier`, `tiers` (each tier's `provider`, `model`, `effort`), `skills`.
2. `orchestrator`: `provider`, `model`, `effort`.
3. `review`: `enabled`, `provider`, `model`, `effort`.
4. `plan_types`: `include`, `exclude`.

Left out on purpose: packs, providers, commands, worktree and test settings, resources (`cpu`, `ram_gb`,
`vram_gb`), `about` text, report flags and anything else that describes the project rather than how work
is routed. A task type's resources describe the machine, not the workflow.

## Storage

In the repo's own AOS config, beside the rest of Settings, so it follows the trust gate that already
guards that file:

```json
"loadouts": {
  "Bug bash": {"about": "Cheap tiers, low effort", "saved": "2026-12-16T10:00:00Z",
               "settings": {"task_types": {...}, "orchestrator": {...}, "review": {...}, "plan_types": {...}}}
},
"loadout_active": "Bug bash"
```

`loadout_active` is the last one applied or saved, or "" for none. Cross-project use is by export and
import (JSON text), not a shared file, so one repository's config never changes another's.

## Built-in loadouts

Computed in code from `DEFAULTS`, never stored, read-only (they can be applied, and saved under a new
name, but not updated, renamed or deleted). Their names start with "AOS: " and user names may not.

1. `AOS: Defaults` - the shipped routing.
2. `AOS: Budget` - every task type starts on its `cheap` tier, effort `low` where a tier sets one, review
   on the defaults' model.
3. `AOS: Quality` - every task type starts on at least `mid`, effort `high`.

## Behaviour

1. **Apply** builds the new config from the current one plus the loadout's settings and goes through
   `Config.update` (so `_merge`, `normalize_task_types`, `tidy` and the `_base_rev` stale check all apply).
   Before it writes, it saves a backup with the existing backup mechanism.
2. A task type in the loadout that the project does not have is skipped and reported. A task type the
   project has that the loadout does not mention keeps its current routing.
3. A skill in the loadout that is not installed is dropped from that type and reported; a provider that is
   not configured leaves that tier unchanged and is reported. Apply never fails on these; it returns a
   list of warnings.
4. **Preview** (dry run) returns the field-by-field changes apply would make, plus the warnings, and
   writes nothing.
5. Items already running keep the routing they started with. Queued items pick up the new routing when
   they start (check that `route()` is read at start time; if anything caches it earlier, say so).
6. **Modified** flag: the state the dashboard sees says whether the current settings still match the
   active loadout's (compare the captured fields only).
7. Names: 1 to 40 characters, trimmed, no control characters, unique case-insensitively, not starting
   with "AOS: ".

## API

All POST, all take `_base_rev` like `/api/config`, all refuse on an untrusted config.

| Route | Body | Returns |
|---|---|---|
| `/api/loadouts/save` | `name`, `about`, `overwrite` (bool) | `{ok, name}`; refuses an existing name unless `overwrite` |
| `/api/loadouts/apply` | `name`, `dry_run` (bool) | `{ok, changes: [{path, before, after}], warnings: [str], backup}` |
| `/api/loadouts/rename` | `name`, `new_name` | `{ok}` |
| `/api/loadouts/delete` | `name` | `{ok}` |
| `/api/loadouts/import` | `loadout` (object as exported), `name` (optional), `overwrite` | `{ok, name, warnings}` |

Export needs no route: the dashboard already has the config, and an exported loadout is
`{"aos_loadout": 1, "name", "about", "settings"}`. Import validates that shape and keeps only the
included fields, so pasted JSON cannot set anything else.

The list for the dashboard (user loadouts plus built-ins, each with `name`, `about`, `saved`,
`builtin`) and `loadout_active` and `loadout_modified` come with the state or config payload the Settings
page already loads.

## Dashboard

1. A **Loadouts** section at the top of Settings: a picker of loadouts (built-ins after user ones), the
   active one marked, and "changed since applied" when modified. Buttons: Apply (shows the preview, then
   Confirm), Save current as..., Update (saves the current settings over the selected user loadout),
   Rename, Delete (asks first), Export (copies JSON), Import (paste JSON).
2. A small chip in the top bar showing the active loadout (and "changed"), which opens the section.
3. Unsaved Settings edits: Apply refuses while the Settings form has unsaved changes, and says so.

## Docs

A "Task loadouts" section in `docs/configuration.md`, and one line in the README's feature list.

## Work packages

| Id | Package | Files | Depends on |
|---|---|---|---|
| L1 | Backend: `aos/loadouts.py` (capture, apply, diff, built-ins, validation, import shape), `Config` methods, server routes, state fields, tests | `aos/loadouts.py` (new), `aos/config.py`, `aos/server.py`, `aos/engine.py` (state payload only), `tests/test_loadouts.py` (new) | this plan |
| L2 | Dashboard: Loadouts section, top-bar chip, preview dialog, import and export | `aos/static/index.html` | the API table above; merged after L1 |
| L3 | Docs | `docs/configuration.md`, `README.md` | L1 and L2 merged |

L1 and L2 run in parallel against the API table; L2 is tested against L1 once L1 is merged into it.

## Differences from the plan

As built, the code wins where they differ:

1. Built-in effort is set only on providers that take an effort setting (`aos/loadouts.py:93`, `:100`). The plan did not say so.
