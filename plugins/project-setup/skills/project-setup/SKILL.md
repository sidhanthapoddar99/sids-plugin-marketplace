---
name: project-setup
description: >-
  Use this skill to bootstrap, audit or restructure a repo, to grow it into a production line, or to answer where code and configuration belong mid-task. It owns apps/, apps/packages/, data/, logs/, one ignored root .env and committed .env.template grouped by kind, backend config.yaml, single-origin routing, Docker Compose configs and modifiers, services and presets, and ctl (dev, up, db migrate, manage, worktree), copied from the template, never rewritten. Covers stack choices, frontend and backend folder shapes, desktop apps (GPUI by default, Tauri, Electron), tokens.css and typography rules, schema ownership, security, development sign-in (AUTH_ENABLED), production, versions set at merge, Rust and WASM release builds (profile, wasm-opt, image caches, binary size), worktrees in .worktrees/, and the AGENTS.md and CLAUDE.md contract. Use when adding a frontend, a backend, a desktop app or a ctl verb, changing ctl, scripts/ or these boundaries, when merges feel slow, or when shipping, versioning or slimming a build. Skip tests, linters, gates and review passes (fastgate), CI workflows, publishing, tags and install scripts (project-release), implementation inside one file, migration SQL, docs content (agent-ks), instruction wording (instruction-writing), Kubernetes and cloud deploy targets.
---

# project-setup

One repo shape, one entrypoint, one origin. This skill decides where things go and how they connect, from the first commit to a production line that ships releases. It answers three kinds of request with the same rules: a bootstrap, an audit, and a single question mid-task. The rules live in the twenty pages under `references/`. This file is the workflow and the map.

Two other skills own the neighbouring work. Tests, linters, gates, test speed and review passes belong to the `fastgate` skill, which comes from its own plugin, `fastgate` in this marketplace. When it is not installed, say so and name that plugin. CI on GitHub, publishing a package, an image or binaries, tags, GitHub Releases and the curl installer belong to `project-release`. Its folder sits beside this skill's folder, and a path that starts with `project-release/` is in that folder.

## Stages

A repo meets the pages in this order. Each stage adds to the one before and replaces nothing.

| Stage | What joins | Pages |
|---|---|---|
| Prototype | the template copy, the first `fastgate gate`, `ctl dev` | `00`–`09`, `11`, `19` |
| Parallel work | worktrees on warm slots, `fastgate merge` | `13`, `15` |
| First deploy | the production checklist, the security review, the audit and image-build checks | `10`, `07`, `12` |
| Production line | versions set at merge, a version log, release builds that are small and fast, CI and publishing on GitHub | `15`, `16`; `project-release` `01`–`08` |

The process lives in `ctl` and fastgate, not in the brief. When a habit keeps coming back, such as a gate run three times or a version raised in every commit, the fix is a step a command runs or a `ctl check` rule, because a rule an agent must remember drifts and a rule a command runs does not.

## Before anything

1. Read `AGENTS.md` at the repo root when it exists. It records the choices this repo has already made, and a recorded choice is never a finding.
2. In an existing target repo, inspect the root and the directory hierarchy of paths in scope for `CLAUDE.md`. Handle any found file under `references/11_conventions.md` § The agent brief.
3. Find the page that owns the question in the table below. Read that page, not the set, because each page owns one question and the set is about 2,500 lines.
4. Find the skill folder, the folder that holds this `SKILL.md`, because every runnable file comes from its `template/`, and its `scripts/template.sh` copies and checks them. Below, `<skill folder>` stands for its path. Claude Code prints the folder on the first line of the loaded skill, as `Base directory for this skill: <path>`. Codex lists each skill with the path of its `SKILL.md`. When that path starts with an alias such as `r3/`, replace the alias with the folder the skills catalogue maps it to. On another host, take the folder of the `SKILL.md` file you opened. `test -f <skill folder>/template/ctl` confirms the folder. If you cannot find it, stop and ask the user for the path.
5. In an existing repo, run `bash <skill folder>/scripts/template.sh verify .` once before you add an app or a verb, or change `ctl` or `scripts/`. A hand-made `ctl` looks like the template's from outside, and each change to it spreads the drift this skill prevents. The first line of the output is the verdict.
   - `green`: `ctl` and its shared helpers, the files in `scripts/common/`, are the template's. Extend them as `references/08_ctl.md` § Extending the copied router says.
   - `red — not from the template`: tell the user so in one line. Offer to adopt the template (`references/08_ctl.md` § Adopt an existing repo), and adopt it only when the user says yes. Until then, do the parts of the task that need no change to `ctl`. Ask before you add a verb to the hand-made `ctl`, because each verb added there is one more to port later.
   - Any other `red`: the repo is a template copy, but its shared helpers differ from this skill's. Report the line, and offer the step that `references/08_ctl.md` § Verify gives for that verdict. Take the step only when the user says yes, because it replaces helpers that every verb runs. Meanwhile, extend the router as § Extending the copied router says.
   - A repo with `scripts/gate/` comes from a template older than fastgate, so it is red too. It still tests with its own `ctl gate` and lands with its own `ctl merge`: use those there, and follow its `AGENTS.md`. Offer the move once (`references/08_ctl.md` § Moving a repo from `ctl gate` to fastgate), and make it only when the user says yes. Do not replace its helpers on their own, because the old gate needs the old ones.
6. Get `ctl` and `scripts/` only as a copy of `template/`. Change the copy only by deletion, at an `[ADAPT]` point (a knob the template marks with a `# [ADAPT]` comment), or with a new worker for a new verb. Never write `ctl` or a shared helper yourself, because the helpers carry env loading, process ownership, locks and failure handling, and a smaller rewrite still passes every app test. `ctl check` compares `scripts/common/` with the template, so a rewrite turns the gate red.
7. Treat git hooks, a browser suite and any check beyond the four of `19_testing.md` as opt-in. The `fastgate` skill says when each is usually earned. Add one only when the user asks. Recommend one with its reason, then wait.
8. Load the `fastgate` skill as well, and follow it, when the task runs `fastgate`, writes or fixes a test, adds, renames or removes an app, or reaches a review pass. A bootstrap runs the gate, and an audit checks what the gate holds. How a boundary file is written and when each review pass is offered live in that skill, so this one alone leaves them out.
9. Load the `project-release` skill as well, and follow it, when the task adds CI or a GitHub workflow, publishes a package, an image or a program, writes an install script, makes or checks a tag or a GitHub Release, or runs `ctl release status`. What counts as a release, the registries' setup and the workflow files live in that skill; the version step of `fastgate merge` stays here.

## The pages

| Question | Page |
|---|---|
| Start a new repo: the questions, the template copy, what to delete | `references/00_bootstrapping.md` |
| Where does it go | `references/01_layout.md` |
| How is it configured | `references/02_env.md` |
| How does traffic reach it | `references/03_routing.md` |
| Add a second backend | `references/03_routing.md`, case 5 |
| Add a second or third frontend | `references/03_routing.md`, case 3 |
| What do we pick | `references/04_stack.md` |
| How a desktop app is built: GPUI, Tauri or Electron, its shape, settings, the backend, sign-in, dev loop and tests | `references/17_desktop.md`; shipping it is the `project-release` skill |
| How is a frontend built | `references/05_frontend.md` |
| How is a backend built | `references/06_backend.md` |
| What must be safe | `references/07_security.md` |
| How development runs without sign-in: `AUTH_ENABLED` and the reserved `default` user | `references/14_development-sign-in.md` |
| What do I type | `references/08_ctl.md` |
| Move an older repo from `ctl gate` to fastgate | `references/08_ctl.md` § Moving a repo from `ctl gate` to fastgate |
| How `ctl up` assembles a stack: configs, modifiers, services, presets, include | `references/09_ctl_docker.md` |
| Where worktrees live; warm slots, `ctl worktree`, a slot's `.env`, the trim, disk wear | `references/13_worktree.md` |
| What makes it prod | `references/10_production.md` |
| Where do logs go: `logs/` and `data/`, one folder per kind of log, retention, the container log archive | `references/18_logs.md` |
| How HTTP exposure and TLS are configured | `references/12_http-and-tls.md` |
| What testing means here, and what fastgate is | `references/19_testing.md` |
| Is it green: tests, linters, gates, test speed, review passes | the `fastgate` skill |
| How versions move and work lands: numbering, `fastgate merge`, the version step, packages, the version log | `references/15_releases.md` |
| How a Rust server or WASM module ships small and fast: the release profile, `wasm-opt`, image stages and caches, disk wear | `references/16_rust-production.md` |
| What runs on GitHub, and what ships: the CI gate, publishing a package, an image or binaries, tags and GitHub Releases, the curl installer, `ctl release status`, GitHub's limits | the `project-release` skill, `project-release/SKILL.md` |
| What holds everywhere; the audit order | `references/11_conventions.md` |
| Example of a collaborative editor with shared browser/server WASM and intent synchronization | `references/examples/shared-wasm-document-engine.md` (optional example, not a prescribed stack) |

`template/` is the floor of the tree. `ctl`, `scripts/`, `docker/`, the env template and `AGENTS.md` are real and run. The app folders under `apps/` are shape only: each file's comment states what it holds, and the code is written per project. A page may name a file the template does not carry, such as `gunicorn.conf.py` or `lib/theme.ts`. Those are written per project too. `template/ctl --help` is the verb list.

For changes to ctl’s environment loader, run the [ctl tooling tests](tests/ctl/README.md).

## Principles

The fallback for a question no page covers. Each line points at the page that owns the rule, so the rule has one home and this list stays short.

1. **One tree for every repo** (`01_layout.md`). A repo with one app and one with five look the same from the root, so nothing is re-decided when the second app arrives.
2. **One entrypoint, `ctl`** (`08_ctl.md`). A worker is a script under `scripts/` that one verb runs. `ctl` runs, builds and migrates; fastgate tests and checks, with `ctl check` as one of its targets.
3. **Same-origin routing** (`03_routing.md`). Production uses one origin. Each frontend's development server proxies backend prefixes, so browser API calls stay relative without CORS. Cross-frontend development flows needing a shared origin require an explicit gateway.
4. **One environment contract, grouped by kind** (`02_env.md`). Root `.env` settings use the grouped `.env.template` contract; backend defaults live in `config.yaml`. See the page for loading and exposure boundaries.
5. **Base is prod** (`09_ctl_docker.md`, `10_production.md`). A config (`compose.<name>.yaml`, `base` is the whole stack) has no ports and modifiers add exposure, because compose lists only union, so exposure can only be added, never removed.
6. **Promote when shared, never before** (`11_conventions.md`). A thing moves up a scope at its second consumer, because a premature package is a second manifest to keep green for nothing.
7. **Convergence is the design** (`05_frontend.md`). Tokens and a typography allowlist in `AGENTS.md` override `frontend-design` once they exist, because a bold new look on every page is drift, not design.
8. **Green means a `fastgate gate` passed over the whole change** (`19_testing.md`). Its four kinds of check cost seconds. Every further one is the user's call, because a prototype pays for each on every commit.
9. **Tool versions are `<version>` until resolved with the user** (`04_stack.md`). A version from memory is a guess that installs, so `ctl check` names every placeholder and `ctl setup` refuses to install while one remains. The few versions the template writes out, such as the migration image's Rust image and `sqlx-cli`, were current when the template was last updated, not a requirement: when you copy or update the template, move each to the current stable release from a live source without asking, and record the move.
10. **The brief is the contract** (`11_conventions.md`). Every chosen variant and exception is recorded in `AGENTS.md`, because the skill is not always loaded and the brief is, and an audit compares against the brief. The brief holds current facts only, under the size `ctl check` enforces; plans and deferrals go in the tracker. `CLAUDE.md` beside it holds `@AGENTS.md`, so Claude Code and Codex read one text.
11. **One gate per merge, versions at merge** (`15_releases.md`). `fastgate merge` lands a branch: it sets the versions the branch changed, gates the merged tree once and moves the default branch. A branch commit leaves versions alone, because people receive a merge, not a commit.

## When you run this skill

- Decide and keep going: which page answers, the wording of a finding, the order in which you delete and rename.
- Decide and record in `AGENTS.md`: a structural choice a page leaves open, any exception to the tree, and a shared helper you change on purpose. The helper gets a `template-core <path>` line under `## Exceptions to the standard layout`, as `08_ctl.md` § The template core in every repo shows. An unrecorded choice reads as drift at the next audit.
- Never on your own: the opt-in pieces of step 7 above, or the move of an older repo to fastgate.
- Stop and ask: a bootstrap question (`00_bootstrapping.md`) whose answer is not in the prompt, a version, a change to a recorded choice, the skill folder when you cannot find it, or a tool that `ctl setup` cannot install. Do not guess these, because a wrong guess costs a restructure later. When the prompt already answers every question, do not ask again.

A missing tool is installed, never coded around (`11_conventions.md` § A missing tool is installed, never coded around, gives the reason). When a worker stops on a missing tool, its message names the install step: declare the tool in `.mise.toml`, resolve its version with the user, then run `ctl setup`. A tool that resolves to a mise shim and cannot run is missing in the same way. When mise cannot provide the tool, give the user the exact install command. Then stop.

## Bootstrapping

To start a repo, read `references/00_bootstrapping.md` and follow it: two batches of questions, one confirmation with the versions, then ten steps from the template copy to the closing `ctl --help`. Ask every batch question the prompt does not answer, because each answer changes the tree.

## Auditing

1. Read `AGENTS.md`. A recorded choice, or a deferral recorded in the tracker, is not a finding. An optional check, hook or suite the repo never added is not a finding either; an installed one that drifted is.
2. Run `./ctl check` from the repo root, on its own line and not through a pipe, because a pipe returns the last command's exit code and not the check's. Put its exit code and every red line in the report. It proves the mechanical rules and nothing else does. A report that says what the check "would" find is not an audit. Then run `bash <skill folder>/scripts/template.sh verify .`, because `ctl check` compares the helpers with the repo's own manifest and only `verify` compares them with this skill's.
3. Walk the layers in the order `11_conventions.md` § Audit order gives, lowest first. Report every layer. Order the table by layer, so the reader fixes the lowest first. Do not stop at the first failing layer, because a finding hidden behind a lower one sends the reader back for a second audit.
4. Read `.env.template` when auditing. Do not read a filled `.env` or other local env file, because it may hold live secrets.
5. Report a table: file, rule broken, fix. The first row is the `ctl check` result, with the `verify` verdict beside it.

## A single question mid-task

Find the page from the table above. Answer from it, and point at the template path that shows the answer. If the answer changes a recorded choice, say so and record it. If no page covers it, resolve from the principles and write the decision into `AGENTS.md`. Never improvise a pattern inline, because an inline pattern has no home and the next agent cannot find it.

## Out of scope

Training loops, remote GPUs and model serving: decide per project and record in `AGENTS.md`. Tests, gates and review passes: the `fastgate` skill. CI workflows, publishing, tags and the curl installer: the `project-release` skill. Docs-site content: the `agent-ks` skill. Instruction wording in `AGENTS.md` or `CLAUDE.md`: the `instruction-writing` skill. Host proxies and TLS, Kubernetes and cloud deploy targets: outside the repo, mentioned only where the edge meets them.
