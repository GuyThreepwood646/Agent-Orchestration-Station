---
name: model-router-media
description: Add-on to the model-router skill for projects that generate or process images, video, audio or 3D (local GPU pipelines, render and picture checks). Read when a project's training document names it.
disable-model-invocation: true
---

# Model Router: media pipeline add-on

Read after the model-router skill when the project's training document names this add-on. These rules add to the skill; where they differ, the stricter one applies. Section numbers refer to the skill and its `references/review-and-trials.md`.

## 1. GPUs and job queues

- **One heavy job per GPU,** and one runner per shared queue, after checking none is already running. Name the GPU or queue each helper may use in its brief; the rest are off limits.
- **Time limits.** Give each job one. When exceeded, look for passive signs of progress first (a progress counter, output files still growing, the GPU still busy on that job). Progressing: allow one more limit and report. No progress: confirm the running job is the helper's own, interrupt it once (or remove it if still pending), record the item as stuck, skip it and report. Never interrupt a job that is not its own: a queue-wide interrupt stops another party's work.
- **Heavy work inside the product** goes through its job queue or scheduler, never a loose thread or a side effect of opening a page, so the product's safety checks can see it.
- **Scratch instances** (a second engine or server for trials) get their own configuration, data and port, and the same models, versions and settings as the main instance, with every difference listed. The helper stops them when done.
- **Memory.** State a free-memory floor and a worker-thread cap in every brief that runs local generation; parallel heavy runs can freeze the machine.

## 2. Picture briefs

A brief that makes pictures, renders or clips also gives: the lighting, camera and background rules; how outputs are named and labelled; the reference images to match; and where outputs go (outside any worktree that will be cleaned, or returned by path).

## 3. Picture and render reviews

Extends "UI and visual reviews" in `references/review-and-trials.md`.

- Makers misjudge their own renders (an invented detail, an invisible band, the wrong pose measured), so the reviewer is never the maker.
- Planted bad items must be proven visible in the rendered output itself, measured on the image, not by arithmetic on the input: a plant that moves the wrong thing proves nothing.
- Picture reviews usually need a strong reviewer (an art-director-type agent on an Opus-class model); cheap labellers miss planted faults.
- The reviewer gets an exact file list and returns a text verdict per file. Keep images out of the orchestrator's context unless maker and reviewer disagree, the reviewer is unsure, or a ship decision rests on the picture.

## 4. Measures for generated output

Adds to the trustworthy test rules.

- **Ground truth** comes from outside the pipeline under test: hand-marked regions, renders from known poses or cameras, authored reference images. Never the old pipeline's own output, camera or masks: that measures self-agreement.
- **Compare like with like:** the same surface points across versions, not the same pixel positions across different texture or UV layouts.
- **Seeds:** fix seeds for comparisons; add seeds only when a result is borderline.
- **Use the product's own stages** (its renderer, its scorer), not a home-made proxy.
- **Standard subjects:** keep one list of current test assets and their versions; trials use only those as baselines and subjects, and the list is updated when a winning change is loaded.

## 5. How media measures have lied before (one line each)

- A coverage count included what the buggy code itself reached; the true figure was far lower.
- A stretch measure read one frozen pose for days, and three packages were gated on it.
- A test named for crossing a ridge passed without ever crossing one.
- A paint score used the same camera the code under test paints from: self-agreement.
- A comparison matched pixel positions across two different texture layouts.
- A trial used its own overlap score, its own renderer and one seed, and nearly closed a good candidate.
- A "fail" of over a minute was 0.1 s on a quiet back-to-back pair.
- A "failed on all four measures" verdict came from a blurred reference picture; two of the measures worked.
