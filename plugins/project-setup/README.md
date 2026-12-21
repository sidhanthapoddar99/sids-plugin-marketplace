# project-setup

Two skills. `project-setup` is how a repo is shaped, from the first commit to a production line that ships releases. It answers a bootstrap ("set up this project"), an audit ("does this repo follow the rules"), and a single question mid-task ("where does this go"). The same rules serve all three, so the answer does not depend on which one you asked.  `project-release` is how the repo ships on GitHub: the CI gate workflow, publishing a package, an image or binaries by trusted publishing, tags and GitHub Releases, and a curl installer, each an add-on taken on the user's word. It uses `project-setup`'s template and `ctl`, so the two ship together. How a repo proves a change green, with tests, linters, gates and review passes, is the `fastgate` plugin, which this one installs on Claude Code. On Codex, install it beside this one.

The skill is opinionated on purpose. One repo tree, one entrypoint (`ctl`), one origin, one file per kind of value. A convention that is written once and checked by a script beats a fresh decision on every task, because an agent reads the file cold and the check does not. So the practices live in commands: fastgate runs only the tests a change reaches, a merge sets the versions, and `ctl check` fails a brief that grows too long.

## Contents

| Path | What it is |
|---|---|
| `skills/project-setup/SKILL.md` | The workflow for each mode, the page table, and the pointers into the template |
| `skills/project-setup/scripts/template.sh` | Copies `template/` into a repo, and verifies a repo's `ctl` and shared helpers against it. Runs the same on Claude Code and Codex |
| `skills/project-setup/references/00_bootstrapping.md` to `19_testing.md` | Twenty pages. Each owns one question: bootstrapping, layout, env, routing, stack, frontend, backend, security, `ctl`, the compose model of `ctl up`, production, conventions and audit order, HTTP and TLS, worktrees, development sign-in, versions and how work lands, Rust and WASM production builds, desktop apps (GPUI by default), logs, and what testing means here |
| `skills/project-setup/template/` | The floor of the tree. `ctl`, `scripts/`, `docker/`, the env template, `AGENTS.md` and `CLAUDE.md` are real and run. The app folders are shape only |
| `skills/project-release/SKILL.md` | The workflow for CI and publishing on GitHub, the page table, and what the agent decides alone |
| `skills/project-release/references/01_releases.md` to `08_changelog-and-notes.md` | Eight pages: what counts as a release and who tags, the CI gate, packages (npm, GitHub Packages, crates.io, PyPI), binaries for Linux, macOS and Windows with the curl installer, images, the workflow rules with GitHub's limits and prices, signed desktop apps, and the changelog and release notes |
| `skills/project-release/template/` and `scripts/add.sh` | The add-ons at the paths they take in a project: `gate.yml`, `release-npm`, `release-crate`, `release-pypi`, `release-image`, `release-files` and `release-desktop` workflows, and `install.sh`. `add.sh` copies one, with its values filled, on the user's word |
| `../../evals/project-setup/` | The test prompts and fixtures used to check the skill with skill-creator. Kept outside the plugin so installs do not carry them |

## What the template gives you

- `ctl`: one entrypoint, copied from the template and never rewritten. `ctl setup`, `ctl setup env`, `ctl check`, `ctl dev`, `ctl dev db`, `ctl dev stop`, `ctl stop`, `ctl clean rust`, `ctl up [--config c] +modifier`, `ctl up preset <name>`, `ctl db migrate`, `ctl worktree create|list|remove|trim`. Run `template/ctl --help` for the list.
- `fastgate.toml`: the steps to set fastgate up from its own skill, which then runs the linters, type checks, tests and `ctl check`. `ctl check` fails until it is set up. `fastgate gate` checks what a change reaches, and `ctl --help` lists the other common commands. `ctl setup` says when fastgate is missing or too old.
- `ctl worktree`: every git worktree lives at `.worktrees/<name>`, on a pool of warm slots that keep their builds, ports and data across branches.
- `AUTH_ENABLED=FALSE` lets development and tests run without sign-in, as a reserved `default` user, on this machine only. Containers always run `TRUE`.
- `scripts/release/landing.sh`: what this repo adds to `fastgate merge <branch>`, the one way a branch lands. The merge brings the default branch in, sets the versions the branch changed, gates the merged tree once and moves the default branch. It never pushes. `VERSION_PARTS` in `scripts/release/versions.sh` lists each versioned part and where its version lives: `package.json`, `pyproject.toml`, `Cargo.toml`, a `VERSION` file, or a git tag for a Go module. A repo with no version leaves the list empty, and the step sets none.
- `ctl check`: the repo contract. It runs every rule, prints every failure, and exits 0 only when all of them passed. fastgate runs it on every gate. Besides the env, layout, compose and pin rules, it fails a brief over 200 lines or 32 KiB in total, a dated brief, an `AGENTS.md` without its `CLAUDE.md`, code that names a skill page or tracker issue, an edit to a migration already on the default branch, a migration file SQLx cannot read or whose version another file has, and a new migration that sorts before one already on the default branch. It warns, without failing, about a source file over 500 lines.
- One ignored root `.env` and committed `.env.template`, grouped by kind with two-line hash headers. Backends select values through `config.yaml`; frontend dev processes inherit the environment, while browser constants and Docker service keys are explicitly selected.
- `docker/compose.base.yaml` defines the whole stack without published ports. Modifiers add exposure; `docker/presets.yaml` selects saved combinations. The dev preset selects only the engines from base with loopback database ports. `ctl dev` reuses a running data core, never restarts it, and migrates on every launch.
- `AGENTS.md`: the brief. Every chosen variant and exception is recorded there, as current facts, and an audit compares the repo against it. Deferrals go in the tracker. `CLAUDE.md` beside it holds only `@AGENTS.md`, so Claude Code and Codex read one text.
- Rust release builds: the release profile (`opt-level = 3`, fat LTO, one codegen unit), `wasm-opt -O3` with a pinned binaryen, parallel image stages and bounded build caches, with measured sizes and times in `16_rust-production.md`.

## What stays out

Docs-site content is the `agent-ks` plugin. Training loops, remote GPUs and model serving are decided per project and recorded in `AGENTS.md`. Host proxies and TLS live outside the repo.

## Install

```
/plugin install project-setup@sids-plugin-marketplace
codex plugin add project-setup@sids-plugin-marketplace
```

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for release history.

## License

[PolyForm Noncommercial License 1.0.0](LICENSE). Any noncommercial use is permitted: personal projects, study, hobby work, education, public research, charitable and public-interest organisations. Commercial use is not permitted. For commercial-use licensing, contact `developer@neuralabs.org`.
