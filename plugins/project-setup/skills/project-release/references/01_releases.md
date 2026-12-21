# Releases — versions, tags and what CI publishes

This page owns what counts as a release, who makes a tag, and how a project adds a workflow. How a version is numbered and raised is `project-setup/references/15_releases.md`. Each kind of release has its own page: packages `03`, binaries and the curl installer `04`, images `05`, desktop apps `07`. What a release says, its changelog, its notes and its pull request, is `08_changelog-and-notes.md`.

## The rule in one line

A release commit raises a version, the release pull request merges into the default branch, the gate passes in CI, and a release workflow publishes each part whose version is new. Only then does it create the part's git tag and its GitHub Release. So a tag always names something people can get.

## Versions, tags and releases

| Word | What it is | Who makes it |
|---|---|---|
| version | the number in a part's manifest (`project-setup/references/15_releases.md`) | a release commit |
| release | a version that leaves the repo: in a registry, or as files on a GitHub Release | a release workflow |
| tag | the git tag of a release: its workflow's `TAG_PREFIX` and the version, `v<x.y.z>` for the product and `<part>/v<x.y.z>` for every other part (`08_changelog-and-notes.md` § The tag) | the release workflow, after it publishes |
| GitHub Release | the release's page on GitHub: the changelog section, GitHub's "What's Changed" list and compare link, and the files when the part ships files | the same workflow, with the tag |

- Every version of a part that has a release workflow is released, because the workflow runs on every push of the default branch. Several versions pushed at once release only the newest. The versions between them are never published. Releases never go back: a run whose version is lower than one the part has tagged already, because its gate finished late or was re-run, is `superseded` and publishes nothing.
- A part that only deploys from source, such as a backend the server builds (`project-setup/references/10_production.md`), has versions and no releases. It gets no tag, because its version is in its release commit, and `git log --grep '^Release '` finds it.
- A Go module is the exception: its version is the tag, so the tag is made by hand on the landed release commit, and pushed with `git push --follow-tags`. Go needs nothing more, because the Go proxy reads the tag. A Go CLI with binaries also takes `release-files.yml`, which then finds the tag and adds the GitHub Release. Before the first tag it releases nothing.
- The tag goes on the commit the gate passed, named by `RELEASE_SHA` in the job, because GitHub sets `GITHUB_SHA` itself, and under `workflow_run` that is the newest commit, not the one being released.
- `TAG_PREFIX` in the workflow's env is what stands before the version in the tag. `scripts/add.sh` sets it to `<part>/v`; give `TAG_PREFIX=v` for the product. Never change it after the first release, because the next run would see the released version as new under its new name and release it again. Two workflows that publish the same part give the same prefix, and two parts never share one.

Why the workflow tags, and not a person:

- A tag made before publishing names a version that may never reach the registry, when the publish fails. A tag made after it never does.
- GitHub starts no workflow for tags when more than three are pushed at once, so a tag-triggered release can silently not happen. A push of the default branch always starts the gate.
- `ctl` never pushes and never holds a registry token, and publishing needs both.

## What ctl does, and what it does not

No `ctl` verb publishes. Publishing runs in CI, where the registries trust the workflow itself (trusted publishing), so no token lives on a laptop and every published file traces back to one commit and one run. A person decides when to release by merging the release pull request (`08_changelog-and-notes.md`), or by running a release workflow by hand (`gh workflow run release-<part>.yml`).

| Verb | Does |
|---|---|
| `ctl check` | its `releases` rule: each release workflow names a `PART`, a `TAG_PREFIX` and a `RELEASE` kind, with no `<placeholder>` left in its env and a `DIR` that exists, and every action in `.github/workflows/` is pinned to a full commit |

The workflows call the scripts in `scripts/release/`, which ship with every copy of the project-setup template:

| Script | Does |
|---|---|
| `plan.sh <tag prefix> <version> <kind> [<name>]` | the plan every release workflow runs: the commit to build, the version, its tag, and `new`, `published` or `superseded` |
| `published.sh <kind> <name> <version>` | `published` or `new`, from the registry's HTTP status: 200 is published, 404 is new, and any other answer stops the run |
| `notes.sh <version> [<changelog>]` | the version's section of the changelog |
| `github-release.sh <part> <tag prefix> <version> [--changelog <file>] [--not-latest] [<file>…]` | the tag and the GitHub Release, once, on the commit `RELEASE_SHA` names, with the text `08_changelog-and-notes.md` § The GitHub Release describes; a rerun changes nothing. A version lower than one already tagged never takes the Latest badge, and when the workflows publish several parts it reads a changelog only when `--changelog` names one |
| `_workflows.sh` | lists the release workflows, reads a key of one's env, and lists the versions a tag prefix has, for the scripts above and `ctl check` |

A repo whose `scripts/release/` is missing or holds `versions.sh` comes from an older template. It takes `scripts/release/` from the project-setup template first, without that file, and takes each release workflow again with `scripts/add.sh`, because the scripts' arguments go with the workflows. `scripts/add.sh` refuses until then.

## Adding a workflow

Each file is an add-on, taken on the user's word, because CI spends minutes in a private repository. `scripts/add.sh` in this skill's folder copies one into the repo with its values filled:

```sh
bash <skill folder>/scripts/add.sh gate
bash <skill folder>/scripts/add.sh npm ui DIR=apps/packages/ui
bash <skill folder>/scripts/add.sh files cli TOOL=go BIN=acme DIR=apps/cli TAG_PREFIX=apps/cli/v
bash <skill folder>/scripts/add.sh install cli BIN=acme
```

| Kind | Writes | For |
|---|---|---|
| `gate` | `.github/workflows/gate.yml` | every repo on GitHub that wants CI (`02_ci-gate.md`) |
| `npm`, `crate`, `pypi` | `.github/workflows/release-<part>.yml` | a package (`03_packages.md`) |
| `files` | the same | binaries on a GitHub Release (`04_binaries.md`) |
| `install` | `scripts/release/install-<part>.sh` | the curl installer of those binaries (`04_binaries.md`) |
| `image` | `.github/workflows/release-<part>.yml` | a container image other people run (`05_images.md`) |
| `desktop` | the same | a GPUI desktop app, signed, on a GitHub Release (`07_desktop.md`) |

It refuses a file that exists, sets the default branch from the repo, and prints every `[ADAPT]` value still left. Fill those, do the registry's one-time setup on its page, run `ctl check`, and record the file in the `CI and releases` row of `AGENTS.md`.

Every release workflow has the same shape:

1. **When.** It runs after `gate` passes on a push of the default branch (`workflow_run`), or by hand on the default branch. A release workflow without `gate.yml` never starts. A repo that wants releases without CI changes the trigger to `push` on the default branch, and the plan job's `if` with it, because that `if` reads the gate's result and would otherwise skip every run.
2. **plan.** One step reads the part's version, then `plan.sh` answers `new`, `published` (the registry has it) or `superseded` (a higher version is tagged). It names the commit to build: the commit the version's tag names when the tag exists, else the one the gate passed.
3. **publish.** Only for a new version. It checks out that commit, asks `plan.sh` again, then builds and publishes. It asks again because GitHub's "Re-run failed jobs" keeps the plan job's old answer, and a re-run must act on what is true now: a version a failed run already uploaded is not uploaded twice, and a superseded one not at all.
4. **release.** Only for a published version. It runs `github-release.sh`, which creates the tag and the GitHub Release when they are missing.

Where the plan reads the version:

| Kind | Reads |
|---|---|
| `npm` | `version` in `DIR/package.json` |
| `pypi` | `[project] version` in `DIR/pyproject.toml` |
| `crate` | the crate named `CRATE` under `DIR`, asked of `cargo metadata`, because a member may take its version from the workspace |
| `files` (Rust), `desktop` | the crate under `DIR` that builds `BIN`, the same way |
| `files` (Go) | the newest tag of `TAG_PREFIX` that the commit holds |
| `image` | the file `MANIFEST` names: `package.json`, `pyproject.toml`, `Cargo.toml` or a `VERSION` file |

A version that is not `x.y.z` stops the plan before it asks the registry.

A rerun at any point is safe, "Re-run all jobs" and "Re-run failed jobs" alike, because each step first asks whether its work is done. A version that exists in the registry is never published again, so a version always means the same bytes. Each workflow file is named for its part (`release-<part>`), and runs one at a time in a queue of its own, keyed on the file, so two parts of one kind never cancel each other.

The registries' setup cannot be tested without publishing, so run a new release workflow once with a throwaway version before trusting it.

## When a release is bad

A published version is never replaced, so the fix is always a new version. Land the fix with a release commit that raises the patch number, and release it. Then mark the bad version, so nobody new installs it:

| Where | Do | Effect |
|---|---|---|
| npm | `npm deprecate <name>@<version> "<why>; use <fixed>"` | installs still work, with a warning. `npm unpublish` works only within 72 hours and frees nothing: the version can never be published again |
| crates.io | `cargo yank --version <version> <crate>` | new lockfiles skip it; existing ones keep it |
| PyPI | yank the release on pypi.org, with the reason | installs skip it unless the version is pinned exactly |
| ghcr.io | point the moving tags at the fixed version by releasing it; delete the bad version in the package's settings only when it is harmful | a pinned digest keeps working until deleted |
| GitHub Release | edit the release notes to say it is bad and name the fixed one. With immutable releases the files cannot change, and the release can be deleted, but its tag name can never be used again | the curl installer takes the newest release, so the fixed version replaces it at once |

A bad version that leaked a secret is a different problem: revoke the secret first, because a yanked or deprecated version can still be downloaded.
