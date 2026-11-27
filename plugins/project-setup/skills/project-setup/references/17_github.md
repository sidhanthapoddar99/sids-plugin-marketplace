# GitHub — the CI gate, releases and publishing

This page owns what a repo runs on GitHub Actions. That covers the CI gate, and publishing a part to npm, crates.io, PyPI or a container registry, or as files on a GitHub Release. It also says what counts as a release, and what GitHub allows and charges. How a version is numbered and moved is `15_releases.md`. How a server deploys is `10_production.md`.

## The rule in one line

`ctl merge` sets a version, a person pushes the default branch, the gate passes in CI, and a release workflow publishes each part whose version is new. Only then does it create the part's git tag and its GitHub Release. So a tag always names something people can get.

## Versions, tags and releases

| Word | What it is | Who makes it |
|---|---|---|
| version | the number in a part's manifest, moved when work lands (`15_releases.md`) | `ctl merge` |
| release | a version that leaves the repo: in a registry, or as files on a GitHub Release | a release workflow |
| tag | the git tag of a release: `v<x.y.z>` when the repo has one part, `<part>/v<x.y.z>` when it has several | the release workflow, after it publishes |
| GitHub Release | the release's page on GitHub: the changelog section, and the files when the part ships files | the same workflow, with the tag |

- Every version of a part that has a release workflow is released, because the workflow runs on every push of the default branch. Several merges pushed at once release only the newest version. The versions between them are never published, and that is fine, because nobody received them.
- A part that only deploys from source, such as a backend the server builds (`10_production.md`), has versions and no releases. It gets no tag, because its version is in the `Release:` commit that `ctl merge` made, and `git log --grep '^Release:'` finds it.
- A `tag:` part, such as a Go module, is the exception: its version is the tag, so `ctl merge` creates the tag, and the person pushes it with `git push --follow-tags`. Go needs nothing more, because the Go proxy reads the tag. A Go CLI with binaries also takes `release-files.yml`, which then finds the tag and adds the GitHub Release.
- The tag goes on the commit the gate passed, named by `RELEASE_SHA` in the job, because GitHub sets `GITHUB_SHA` itself, and under `workflow_run` that is the newest commit, not the one being released.
- The tag name comes from `scripts/release/versions.sh --tag <part>`. A repo that grows a second part changes its tag names from `v1.2.3` to `<part>/v1.2.4`. The old tags keep their names.

Why the workflow tags, and not `ctl merge`:

- A tag made before publishing names a version that may never reach the registry, when the publish fails. A tag made after it never does.
- GitHub starts no workflow for tags when more than three are pushed at once, so a tag-triggered release can silently not happen. A push of the default branch always starts the gate.
- `ctl` never pushes and never holds a registry token, and publishing needs both.

## Does this need a ctl verb

No. Publishing runs in CI, where the registries trust the workflow itself (trusted publishing), so no token lives on a laptop and every published file traces back to one commit and one run. `ctl merge` already does the local half: it sets the versions. A person decides when to release by pushing the default branch, or by running a release workflow by hand (`gh workflow run release-<part>.yml`).

The workflows call three scripts in `scripts/release/`, so they read versions the way `ctl merge` does, and each script runs on a laptop too:

| Script | Does |
|---|---|
| `versions.sh --current <part>` / `--tag <part>` | the part's version, and its tag name |
| `published.sh <kind> <name> <version>` | `published` or `new`, from the registry's HTTP status: 200 is published, 404 is new, and any other answer stops the run |
| `notes.sh <version> [<changelog>]` | the version's section of the changelog |
| `github-release.sh <part> [--changelog <file>] [--not-latest] [<file>…]` | the tag and the GitHub Release, once; a rerun changes nothing |

## The workflow files

They live in `github/workflows/` in this skill folder. A project takes one on the user's word, like a git hook, because CI spends minutes in a private repository. Copy the file to `.github/workflows/`, fill every `[ADAPT]` value, and record it in the `CI and releases` row of `AGENTS.md`.

| File | For | Copy as |
|---|---|---|
| `gate.yml` | every repo on GitHub that wants CI | `.github/workflows/gate.yml` |
| `release-npm.yml` | a JS or TS package | `.github/workflows/release-<part>.yml` |
| `release-crate.yml` | a Rust crate | the same |
| `release-pypi.yml` | a Python package | the same |
| `release-image.yml` | a container image other people run | the same |
| `release-files.yml` | files on a GitHub Release: CLI binaries, an installer, a WASM bundle | the same |

Every release workflow has the same shape:

1. **When.** It runs after `gate` passes on a push of the default branch (`workflow_run`), or by hand on the default branch. A release workflow without `gate.yml` never starts. A repo that wants releases without CI changes the trigger to `push` on the default branch, and the plan job's `if` with it, because that `if` reads the gate's result and would otherwise skip every run.
2. **plan.** It reads the part's version with `versions.sh --current`, and asks the registry with `published.sh` whether it has it.
3. **publish.** Only for a new version. It checks out the commit the gate passed, builds, and publishes.
4. **release.** It runs `github-release.sh`, which creates the tag and the GitHub Release when they are missing.

A rerun at any point is safe, because each step first asks whether its work is done. A version that exists in the registry is never published again, so a version always means the same bytes.

## The CI gate

`gate.yml` runs `ctl setup`, then `ctl gate`, on a fresh Ubuntu runner, with `WORKTREE_ONLY=0` (`project-testing/references/01_static-checks.md` § Rules):

| Event | Runs |
|---|---|
| a pull request | `ctl gate --delta origin/<target branch>` |
| a push of the default branch | `ctl gate --delta <the commit before the push>` |
| a push whose base CI cannot find (a new branch, a force push), or a run by hand | `ctl gate --all` |

- A new push to a pull request cancels its older run. Every push of the default branch gets a group of its own, so its run is never cancelled or dropped from the queue, because each one decides whether its commit may release.
- The checkout has the whole history (`fetch-depth: 0`), because `--delta` needs its base.
- mise comes from `jdx/mise-action`, and `ctl setup` installs the tools. The action caches them, so the second run is fast.
- A private repository's runner has 2 cores and 8 GB, a public one's 4 cores and 16 GB. The gate takes 80 % of the memory it finds when `TEST_MEMORY` is empty. A Rust-heavy gate that is killed for memory on 8 GB needs `TEST_BUILD_JOBS=1` in the job's `env`.
- Where the runner cannot run `systemd-run --user`, the gate runs without its memory lid and says so on one line. The runner's own memory is then the limit.
- A pull request from a fork gets no secrets and a read-only token. The gate needs neither.

## npm

`release-npm.yml` builds with Bun and publishes with npm, because only the npm CLI does trusted publishing, and `bun publish` does not.

One-time setup:

1. Publish the first version by hand (`npm publish --access public` with a granular token), because a trusted publisher can be set only on a package that exists.
2. On npmjs.com, open the package's settings, add a trusted publisher: GitHub Actions, the owner, the repository, the workflow file name, and the environment if the workflow names one.
3. Allow direct publishing on that trusted publisher. A new one stages each version by default, so a person must approve it on npmjs.com with 2FA, and until then `published.sh` sees no version. A repo that wants that approval switches the publish step to `npm stage publish` and approves each version.
4. Delete the token from step 1.

Rules:

- npm 11.5.1 or later, because older npm cannot publish by trusted publishing. Node 24 brings it; Node 22 brings npm 10, so the workflow stops on it.
- `repository.url` in `package.json` names this repository, because npmjs.com checks the provenance against it and refuses the publish otherwise.
- Packages on npmjs.com are public here. The release check asks npmjs.com without a token, and a private package there answers 404, so it would look new on every run. A private package goes to GitHub Packages.
- A public package from a public repository gets provenance, a signed record of the commit and the run that built it. A private repository's package gets none.
- A token that publishes is the fallback, not the default. Granular tokens can no longer publish directly from January 2027, and classic tokens are gone.
- A published package names its dependencies by version, never by `link:` or `workspace:`, because a consumer cannot resolve a path in this repo.

**GitHub Packages** holds private npm packages. Set `NPM_REGISTRY` to `https://npm.pkg.github.com`. The package must be scoped to the repository's owner (`@owner/name`), and its `repository` field must name this repository. The workflow publishes with its own `GITHUB_TOKEN`; no setup is needed.

## crates.io

`release-crate.yml` gets a token that lives 30 minutes from `rust-lang/crates-io-auth-action`, which crates.io gives only to this workflow, and the action revokes it when the job ends.

1. Publish the first version by hand with an API token, because crates.io needs the crate to exist first.
2. On crates.io, open the crate's settings, and add a trusted publisher: the owner, the repository, the workflow file name, and the environment if the workflow names one.
3. Delete the API token.

The plan checks that `CRATE` under `DIR` holds the part's version before it asks crates.io, so a wrong name stops the run instead of tagging a release that never happened. `cargo publish --locked` builds from `Cargo.lock`. A crate that never leaves the repo says `publish = false` (`15_releases.md` § Packages), and run `cargo semver-checks` before choosing the version (`15_releases.md`).

## PyPI

`release-pypi.yml` builds with `uv build` and uploads with `pypa/gh-action-pypi-publish`, which also signs each file with an attestation. The build and the upload are separate jobs, so the build's code never runs where a publish token can be minted. The plan checks that `DIR`'s `pyproject.toml` names `PROJECT` at the part's version, and the upload skips a file PyPI already has, because PyPI's cache can answer 404 just after an upload.

1. On pypi.org, add a trusted publisher: the owner, the repository, the workflow file name, and the environment if the workflow names one. For a project that does not exist yet, add it as a pending publisher, and the first upload creates the project. A pending publisher does not reserve the name; someone who registers it first takes it.
2. There is no step 2. PyPI needs no token at any point.

GitHub Packages has no Python registry. A private Python package stays a source-only package (`11_conventions.md`), or goes to a private index outside GitHub.

## Files on a GitHub Release

`release-files.yml` builds the files on one runner per target, uploads them to the release with a `SHA256SUMS` file, and creates the release. The GitHub Release is the publish, so `published.sh github-release` asks whether the release exists. Its build step is an `[ADAPT]` example for a Rust CLI. Each file's name carries the part, the version and the target.

Turn on immutable releases in the repository settings. Once a release is published, its tag cannot move, its files cannot change, and the tag name can never be used again. `github-release.sh` creates the release in one call. gh uploads the files to a draft and publishes it after, which is how immutable releases expect it.

## Container images

A project publishes an image only for other people to run, such as a tool image or a migration image. Its own deploy still builds from source on the server and pulls nothing (`10_production.md` § The deploy), because a deploy that builds from the checkout cannot run an image that differs from its commit. `release-image.yml` is the shape this skill's own migration image uses (`06_backend.md` § Migrations):

- Each platform builds on its own native runner (`ubuntu-24.04`, `ubuntu-24.04-arm`), because a compiled image built under emulation takes many times longer. The build jobs push untagged images by digest, and one job joins them under the version tag.
- `<version>` never moves. The moving tags in `MOVING`, such as `<major>.<minor>` and `latest`, follow the newest version. Only the newest commit on the default branch moves them, so a slow or re-run job never moves them back.
- A version already in the registry is never built again. A Dockerfile change ships only with a new version.
- A consumer pins `<image>:<version>@sha256:<digest>`. The digest is what runs; the tag says which version it is. A moving tag alone drifts between machines, because compose pulls only a missing image.
- The first publish creates the package on ghcr.io, and a new package can start private. Check its visibility once in the package's settings.

## Rules for every workflow

| Rule | Why |
|---|---|
| Pin every action to a full commit, with the version in a comment | A tag can be moved to other code; a commit cannot |
| `permissions: contents: read` at the top; each job asks for more by name | A job gets only what it uses, so a hijacked step can do little |
| `persist-credentials: false` on every checkout | The token does not stay on disk for later steps to read |
| No secret in a workflow that runs on `pull_request` | A fork's pull request runs code nobody has reviewed |
| `workflow_run` releases check `event == 'push'` | A gate run for a pull request never releases |
| One concurrency group per release workflow, never cancelled; a run that will skip waits in a group of its own | Two runs never publish at once, a run in the middle of publishing is never killed, and GitHub, which keeps one queued run per group, never drops a run that releases for one that does nothing |
| An environment only where the plan allows it | GitHub Free allows environments in public repositories only. Pro and Team allow them in private repositories too, but required reviewers stay public-only on those plans |
| `actionlint` passes | It catches a wrong expression or permission before GitHub does |

The workflow files in this skill pass `actionlint`, and `tests/ctl/test_release.py` checks the pins, the permissions and the scripts each one runs. The registries' setup steps above cannot be tested without publishing, so test a new release workflow once with a throwaway version before trusting it.

## GitHub limits

Checked on 2026-11-28 against GitHub's billing and Actions pages. Check them again before a decision that depends on them, because GitHub changes them.

| | Public repository | Private repository |
|---|---|---|
| Actions minutes, standard runners | free | included per month: Free $12, Pro $18, Team $18, Enterprise Cloud $300 of runner time. Then $0.006 a minute on Linux x64, $0.005 on Linux arm64, rounded up per job |
| Linux runner | 4 cores, 16 GB, 14 GB disk, x64 and arm64 | 2 cores, 8 GB, 14 GB disk, x64 and arm64 (arm64 since 2026-01-29) |
| Jobs at once | Free 20, Pro 40, Team 60, Enterprise 500 | the same |
| One job | at most 6 hours | the same |
| Cache | 10 GB per repository | the same |
| Artifact storage | free | Free 500 MB, Pro 1 GB, Team 2 GB, shared with GitHub Packages storage |
| GitHub Packages (npm, Maven, NuGet, RubyGems) | free | storage: Free 500 MB, Pro and Team 2 GB, Enterprise Cloud 50 GB. Transfer out per month: Free 1 GB, Pro and Team 10 GB, Enterprise Cloud 100 GB. A workflow that reads with its `GITHUB_TOKEN` transfers for free |
| Container registry (ghcr.io) | free | storage and transfer currently free; GitHub promises a month's notice before it charges |
| Environments | every plan | Pro, Team and Enterprise only |

At $12, GitHub Free's private allowance buys about 2,000 Linux x64 minutes a month. A gate that takes 10 minutes allows about 200 runs. A public repository pays nothing for any of it, which is one more reason the skill's own image builds in its public repository.

Sources: [included usage](https://docs.github.com/en/billing/reference/product-usage-included), [runner prices](https://docs.github.com/en/billing/reference/actions-runner-pricing), [Packages billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages), [Actions limits](https://docs.github.com/en/actions/reference/limits), [runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), [events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), [npm trusted publishing](https://docs.npmjs.com/trusted-publishers), [crates.io trusted publishing](https://crates.io/docs/trusted-publishing), [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/), [immutable releases](https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/immutable-releases).

## Not covered

- Pre-releases (`1.4.0-rc.1`) and npm dist-tags other than `latest`. The version step makes only `x.y.z`.
- A server that deploys by pulling published images instead of building. `ctl up` builds from source and refuses to pull a built service.
- CI on another host, such as GitLab or a self-hosted runner. The scripts run anywhere; the workflow files are GitHub's.
- Private Python and Rust registries.
