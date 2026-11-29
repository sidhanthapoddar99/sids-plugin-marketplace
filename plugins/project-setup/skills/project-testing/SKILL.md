---
name: project-testing
description: >-
  Use this skill to write, place, run or speed up tests, and to decide whether work is green, in a repo made from the project-setup template. It owns ctl gate, including focused test runs, the four-rung floor (lint, typecheck, test, check) and the opt-in rungs (dead, audit, build, e2e, fuzz, perf, clones), the rung contract, linters and complexity thresholds, layer rules as lint config, where unit, integration and end-to-end tests live, the throwaway PostgreSQL a database suite gets, database test workers, gate modes (changed, --delta, --all) and what a changed-only run selects, gate receipts, the gate lock and the memory lid, the TESTING and RUST settings in .env, Rust test-build size, the CI gate command, git hooks, the browser suite, the review passes a person or a second model runs (adversarial, frozen-build, security, licence, instruction), and implicit state machines: phases hidden in flags, optional fields, status columns, timers, call order or files on disk, found by a scan and converted to an enum with one move function, a typestate or a table of allowed moves, with a test for every move. Use when writing or fixing a test, when a gate is red, slow, flaky, waiting or killed for memory, when choosing what to run before handing work over, when adding a rung, a hook or a suite, when a stage closes and a review is due, and when code keeps state between calls, a status or lifecycle bug keeps coming back, or someone asks to find or convert state machines. Repo shape, other ctl verbs and the template belong to project-setup.
---

# project-testing

This skill decides whether a change is green and how a repo proves it. It owns the ladder that `ctl gate` runs, the suites that `ctl gate test` runs, how fast and how heavy a run may be, the review passes a second party runs, and how hidden state machines are found and made explicit. The rules live in the five pages under `references/`. This file is the workflow and the map.

## The sibling skill

This skill and `project-setup` are one system in one plugin. `ctl`, `scripts/gate/`, `scripts/test/` and the template come from project-setup. This skill says how to use them.

- The `project-setup` folder sits beside this skill's folder, under the plugin's `skills/`. A path that starts with `project-setup/` is in that folder.
- A path that starts with `references/` is in this skill's folder. Any other path, such as `scripts/gate/all.sh`, is in the project.
- Every runnable file comes from `project-setup/template/`. Load project-setup before you change `ctl`, `scripts/gate/`, `scripts/test/` or `scripts/common/`. Change them only as `project-setup/SKILL.md` § Before anything allows, because `template.sh verify` compares the shared helpers with the template and the next audit reports a rewrite as drift.

## Before anything

1. Read `AGENTS.md` at the repo root when it exists. Its `Gate ladder` row lists the rungs this repo runs. Its § Review passes gives each pass a standing rule: the cadence at which the user has already approved it.
2. Treat a rung, hook, suite or pass the repo never added as no finding, because each one joins on the user's word and its absence is a choice.
3. Find the page below that owns the question. Read that page, not the set, because each page owns one question.

## The pages

| Question | Page |
|---|---|
| What is green; the ladder; the rung contract; linters and complexity; layer rules; the CI command; git hooks | `references/01_static-checks.md` |
| Which kinds of test exist; where tests live; the rules every suite follows; the throwaway PostgreSQL and database test workers; the browser suite | `references/02_dynamic-tests.md` |
| How fast a run is and what it may use: the TESTING settings, gate modes and what they select, gate receipts, the gate lock and the memory lid, Rust test builds, the rules for fast verification | `references/03_test-speed-and-resources.md` |
| What a second party reviews, and when to offer each pass; how to review a change to `ctl` itself | `references/04_review.md` |
| Implicit state machines: what counts as one, checking a change for a new one, scanning a code base, the explicit forms, converting one machine and its tests | `references/05_state-machines.md` |

## Principles

The fallback for a question no page covers. Each line points at the page that owns the rule.

1. **Green means a `ctl gate` run passed over the whole change** (`references/01_static-checks.md` § Rules).
2. **A check exits 0 only when the rule was proved** (`references/01_static-checks.md` § The rung contract), so green never means "nothing ran".
3. **The selection fails toward running more** (`references/03_test-speed-and-resources.md` § What a gate run checks). A path that no owner rule names widens the run, because a skipped check that looks green is a wrong answer that looks right. An owner rule maps a changed path to the apps and rungs it reaches.
4. **One run per tree** (`references/03_test-speed-and-resources.md` § One run per tree). A tree that already passed is green without a second run.
5. **One implementation** (`references/01_static-checks.md` § The rung contract). The ladder and standalone test runs share the same suite worker so their checks stay in sync.
6. **The floor is four rungs** (`references/01_static-checks.md` § The floor and the rest). Every other rung, a hook, and an integration, e2e, fuzz or perf suite join on the user's word, because a prototype pays for each on every commit. A review pass runs on the user's approval too, because it spends a second party's time (`references/04_review.md` § Who starts a pass).
7. **A suite meets real engines and owns what it makes** (`references/02_dynamic-tests.md` § Rules). It waits for a state, never for a time, because a sleep that passes on an idle machine fails under a gate that shares it.

## Before you hand work over

Follow `references/03_test-speed-and-resources.md` § What a gate run checks, the list "How to use the modes". In short: run focused checks while you work, then one gate over the whole change when someone else takes the work. When you land the work yourself, run `ctl merge <branch>` and no gate before it, because the merge gates the merged tree once and a gate before it pays twice.

## When a gate is red, slow or stuck

- Red: the failing rung names the file and the line. Fix it and run the gate again. Rungs that already passed on the same tree print `already green on this tree` and run nothing.
- Could not run, exit 3: a rung could not run all of its checks, and the output names what is missing, such as a checkout `.env` does not name. The other rungs ran. The run is not green and keeps no receipt, and `ctl merge` lands nothing on it. Give it what it names and run the gate again. Never report it as green.
- Partial: the closing line names every rung and target the run skipped. Report a partial run as partial, because a reader takes an unqualified green as a full run.
- Waiting: another run holds the gate lock, one per user, and the message names its command and checkout (`references/03_test-speed-and-resources.md` § One run at a time, under a memory lid).
- Killed with exit 137: the run reached its memory lid. Raise `TEST_MEMORY`, or lower `TEST_BUILD_JOBS` or `TEST_DB_WORKERS`, as the message says.
- Flaky: check the waits and the shared data against `references/02_dynamic-tests.md` § Rules.
- Slow: walk `references/03_test-speed-and-resources.md` § Rules for fast verification. Measure one variable at a time.

## When you run this skill

- Decide and keep going: the kind of test, where its file goes, its name, which focused check to run, the fix for a red rung, and the state-machine check on a change that adds state kept between calls (`references/05_state-machines.md` § Checking one change).
- Decide and record: a narrower owner rule in `scripts/gate/_changed.sh`, as a row of `AGENTS.md` § Recorded choices. An unrecorded choice reads as drift at the next audit.
- Decide and record: the command that turns on a heavy test kept behind a switch, in the by-name rung or the `AGENTS.md` verb that runs it, because a test behind a switch that nothing turns on never runs.
- Never on your own: a rung beyond `lint typecheck test check`, git hooks, the browser suite, an integration, e2e, fuzz or perf suite, a changed lint threshold, or a review pass whose standing rule is `on request`. Recommend one with its reason, then wait for the user's yes.
- Stop and ask: the version of a tool a new rung needs, dropping a rung, the questions before a state-machine scan, the explicit form a repo uses, and a conversion that changes device output, a saved format, live data or an app boundary (`references/05_state-machines.md`). Do not guess a version, because a version from memory is a guess that installs.

## Out of scope

Repo layout, the env contract outside its TESTING and RUST sections, compose, the other `ctl` verbs, versions and the template itself: the `project-setup` skill. The CI workflow that runs the gate on GitHub, and publishing: the `project-release` skill. Instruction wording: the `instruction-writing` skill.
