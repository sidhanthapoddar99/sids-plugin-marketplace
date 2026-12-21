# Releases — versions, landing work, and what each release records

A version tells people what an update risks. This page owns how a repo numbers its releases, when the number moves, and how work lands. The gate that `fastgate merge` runs is the `fastgate` skill's; the image it ships is `10_production.md`'s. Which versions become releases, and how CI publishes them, is the `project-release` skill.

## The rule in one line

A version is raised in a release commit, and CI publishes it. No other commit and no merge raises one, because a version names what people receive, and people receive a release.

## Numbering

A version is `<major>.<minor>.<patch>`, written bare in its manifest and shown to people as `v<major>.<minor>.<patch>`, because npm, Cargo and Python tooling refuse a leading `v`. The product's release tag is `v<major>.<minor>.<patch>` too (`project-release/references/08_changelog-and-notes.md` § The tag).

| Part | Goes up when an update | Example |
|---|---|---|
| major | breaks existing data, links or workflows | a saved file needs a conversion to open |
| minor | adds something and keeps everything working | a new tool |
| patch | fixes something and keeps everything working | a bug fix, a faster build of the same behavior |

Every part to the right of the raised one becomes 0, as `1.4.2` becomes `1.5.0`, because readers compare versions part by part.

When to release, and which number goes up, is the person's call, because only a person knows whether an update adds or breaks. Propose the number from the table and the changelog's `## [Unreleased]` bullets.

## `fastgate merge <branch>`

The one way work reaches the default branch, a release commit included. Run it from any checkout of the repo. In the worktree that holds `<branch>` it merges the default branch into `<branch>`, gates the merged tree, and moves the default branch forward to the commit that passed. A conflict, a red gate or exit 3 lands nothing. It never pushes, never rewrites a commit, and sets no version. Its settings, refusals and exit codes: the `fastgate` skill.

Two branches that each passed the gate can still break each other, so the gate must run on the merged tree. Running it there once means the default branch holds exactly the tree that passed. A gate before the merge and another after it is the same check twice.

## Where a version lives

A part is something people receive with its own version: a product, a service, a package, a CLI, a WASM module. Its version lives in one place, its own manifest, and nothing lists the versions a second time, because a second list drifts.

| The part | Its version |
|---|---|
| a JavaScript package or app | `"version"` at the top level of its `package.json` |
| a Python package or app | `version` under `[project]` in its `pyproject.toml` |
| a Rust crate or workspace | `version` under `[package]` or `[workspace.package]` in its `Cargo.toml` |
| anything else | a `VERSION` file that holds only `x.y.z` |
| a Go module | its newest git tag, `<folder>/v<x.y.z>`, because the Go proxy reads the tag |

When several manifests carry one product's version, raise them all in the same release commit. A part with a release workflow has its version read by that workflow, from the manifest the workflow names (`project-release/references/01_releases.md` § Adding a workflow).

## The release commit

Make it when the person asks for a release, on a branch that lands through `fastgate merge` like any other work:

1. Raise the version in the part's manifest.
2. Update the lock file that records it, because a locked install refuses a lock that disagrees: `cargo update --workspace --offline` for `Cargo.lock`, `uv lock --offline` for `uv.lock`, `npm install --package-lock-only --ignore-scripts --offline` for `package-lock.json`. `bun.lock` records no workspace version, so Bun needs none.
3. Give the version its section in the changelog (§ What each release records).
4. Commit all of it as `Release <x.y.z>`, or `Release <part> <x.y.z>` in a repo with several parts, so `git log --grep '^Release '` finds each one.

A Go module has no manifest to raise. Its release commit holds the changelog section. Once that commit has landed, tag it by hand, such as `git tag -a apps/cli/v1.4.0 -m 'cli 1.4.0'`. The tag reaches GitHub with `git push --follow-tags`, when the person asks for the push.

In a repo with release workflows, a release then goes through a pull request and is never pushed straight to the default branch. `project-release/references/08_changelog-and-notes.md` § The flow has the steps.

## Packages

- Keep one version per workspace, and list the workspace as one part. A Rust workspace sets `version` once in `[workspace.package]`, and members say `version.workspace = true`. A crate that never leaves the repo sets `publish = false`.
- Pin shared dependencies once in `[workspace.dependencies]`, and in a JS group every manifest names the same version (`04_stack.md`).
- Commit every lockfile: `Cargo.lock`, `bun.lock`, `uv.lock`, `package-lock.json`, `go.sum`. A release builds from the lock, so two builds of one commit get the same dependencies.
- A published crate runs `cargo semver-checks` before its release commit, because it reads the public API and says whether the change is major. Raise the major number when it says so.
- A source-only package (`11_conventions.md`) carries no version of its own; the product's version covers it.

## Releases

A version becomes a release when it leaves the repo: a registry has it, or a GitHub Release carries its files. A release workflow on GitHub does that after the push, and only then creates the part's tag, so a tag always names something people can get. A part with no release workflow has versions and no releases. `ctl` has no publish verb, because publishing needs registry trust that only CI holds. The whole flow, the workflow files, the curl installer and GitHub's limits: the `project-release` skill.

## What each release records

- A changelog entry per new version: what changed for people, and, for a speed or size change, the measured number with the commit that measured it. A released part writes it in `CHANGELOG.md` in the shape `project-release/references/08_changelog-and-notes.md` sets, because its GitHub Release is copied from it. A part that only deploys may keep a version log in the docs repo instead, as the brief records.
- A tooling change that ships no version, such as test speed or build disk use, gets its own entry in the same log, so the effort is visible.
- A released version never changes meaning: its ledger entries, fixtures and tags stay as they were released.

## Industry names

The same ideas, under the names other tools use, so a reader can look them up:

| Here | Industry name | Tools |
|---|---|---|
| one gate on the merged tree, then fast-forward | merge queue, the "not rocket science" rule | GitHub merge queue, bors |
| a release commit raises the version, and CI publishes it | release pull request, release automation | release-please, changesets, release-plz (Rust) |
| skip a tree that already passed | build or test result caching keyed by inputs | Bazel, Nx, Turborepo |
| the API check before a published crate's version | semver linting | cargo-semver-checks |
| CI publishes with no stored token; the registry trusts the workflow | trusted publishing (OIDC) | npm, crates.io, PyPI trusted publishers |
