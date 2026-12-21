---
name: project-release
description: >-
  Use this skill to set up CI and to publish from a repo made from the project-setup template, on GitHub Actions. It owns what counts as a release (a version that leaves the repo) and when a git tag is made (by the release workflow, after it publishes), the releases rule of ctl check, and the add-on files it copies with scripts/add.sh: the CI gate workflow (gate.yml); release workflows that publish one part by trusted publishing to npm (or GitHub Packages), crates.io or PyPI, a container image to ghcr.io for amd64 and arm64 with digest pins and moving tags, Rust and Go binaries for Linux, macOS and Windows as files on a GitHub Release with SHA256SUMS, or a GPUI desktop app as a signed and notarized macOS .dmg, a Windows .zip and Linux archives; and the curl | sh installer that installs those binaries. It owns what a release says: CHANGELOG.md, the GitHub release notes, the product's v<x.y.z> tag and the release pull request. It also holds the one-time registry setup, the rules every workflow follows, and GitHub's limits and prices. Use when adding CI or a workflow, writing a changelog or release notes, opening a release pull request, publishing a package, an image, a CLI or a desktop app, signing or notarizing, writing an install script, cutting or checking a release or a tag, when a release workflow fails or skips, or when asking what GitHub allows or charges. How a version is numbered and raised in a release commit belongs to project-setup (15_releases.md); what the gate checks belongs to the fastgate skill.
---

# project-release

This skill takes a repo from "the work landed" to "people can get it". It owns the GitHub Actions files a project adds one at a time, and what counts as a release. The rules live in the eight pages under `references/`. This file is the workflow and the map.

## The other skills

This skill and `project-setup` are one system in one plugin. Its folder sits beside this one, under the plugin's `skills/`.

- A path that starts with `project-setup/` is in that skill's folder. A path that starts with `references/`, `template/` or `scripts/add.sh` is in this skill's folder. Any other path, such as `scripts/release/plan.sh`, is in the project.
- `project-setup` owns `ctl`, the template and versions: a version is raised in a release commit (`project-setup/references/15_releases.md`), and `scripts/release/` in its template holds the helpers every workflow here calls. Load it before you change `ctl` or `scripts/`.
- The `fastgate` skill, from its own plugin, owns what the gate checks. `gate.yml` only runs that gate in CI.
- `template/` here is not copied whole. It holds add-ons at the paths they take in a project. `scripts/add.sh` copies one at a time, on the user's word.

## Before anything

1. Read `AGENTS.md` at the repo root. Its `CI and releases` row lists the workflows the repo has and the part each one publishes. A workflow the repo never added is no finding, because each joins on the user's word.
2. Run `ctl check`; its `releases` rule names a workflow whose values are missing or wrong. `gh release list` shows what is released, and `bash scripts/release/published.sh <kind> <name> <version>` asks a registry about one version.
3. Find the page below that owns the question, and read that page, not the set.

## The pages

| Question | Page |
|---|---|
| What counts as a release; who makes a tag; what `ctl` does; adding a workflow with `scripts/add.sh`; the shape every release workflow shares | `references/01_releases.md` |
| The CI gate on pull requests and pushes | `references/02_ci-gate.md` |
| npm, GitHub Packages, crates.io, PyPI: trusted publishing and the one-time setup | `references/03_packages.md` |
| Rust and Go binaries for Linux, macOS and Windows; the curl installer | `references/04_binaries.md` |
| A container image for other people to run | `references/05_images.md` |
| A desktop app: the signed `.dmg`, `.zip` and Linux archives, Apple and Windows signing, updates | `references/07_desktop.md` |
| The rules every workflow follows; GitHub's limits and prices; what is not covered | `references/06_github.md` |
| The changelog, the GitHub Release text, the tag people see, and the release pull request | `references/08_changelog-and-notes.md` |

## Principles

1. **A tag names something people can get** (`references/01_releases.md`). The release workflow tags after it publishes, never before, so a failed publish leaves no tag.
2. **Publishing runs in CI, never on a laptop** (`references/01_releases.md` § What ctl does). The registries trust the workflow, so no token is stored, and every published file traces back to one commit and one run.
3. **A version is published once** (`references/01_releases.md`). Each workflow asks the registry first, so a rerun finishes what is missing and never overwrites. `<version>` always means the same bytes.
4. **The gate passes before anything ships** (`references/02_ci-gate.md`). A release workflow starts only after `gate` passes on a push of the default branch.
5. **Each workflow reads its own part's version** (`references/01_releases.md` § Adding a workflow). One step of its plan reads the part's manifest, and every later job takes the version from that plan, so no second list of versions can disagree with the manifest.
6. **Pin by commit, grant by job** (`references/06_github.md`). Every action is pinned to a full commit, and each job asks for the permissions it uses.
7. **Every release lands through a pull request** (`references/08_changelog-and-notes.md`). The pull request and the release it makes are the public record people follow, so a release never comes from a push straight to the default branch.

## When you run this skill

- Decide and keep going: which page answers, the values `scripts/add.sh` fills, a matrix row a part does not need, the wording of a changelog section.
- Decide and record in `AGENTS.md`: each workflow added, in the `CI and releases` row, with the part and where it publishes.
- Never on your own: adding any workflow or the installer, pushing, opening or merging a pull request, running a release workflow, a first publish by hand, or a change on a registry's or GitHub's settings page. Recommend one with its reason, then wait for the user's yes, because each spends money or publishes something that cannot be taken back.
- Stop and ask: a tool version a workflow pins (`node-version`), whether a package is public or private, the image's licence, a desktop app's name and bundle id, anything a registry's or Apple's setup page asks, and whether to pay for signing.

## Out of scope

Versions and the release commit: `project-setup/references/15_releases.md`. What the gate checks and how fast it runs: the `fastgate` skill. How a server deploys, which builds from source and pulls no published image: `project-setup/references/10_production.md`. Kubernetes, cloud deploy targets and CI hosts other than GitHub.
