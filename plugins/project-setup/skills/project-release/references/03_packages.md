# Packages — npm, crates.io and PyPI

This page owns publishing a package by trusted publishing: the registry trusts one workflow file in one repository, so no token is stored anywhere. Each workflow follows the shape in `01_releases.md` § Adding a workflow. Where a package lives in the repo and how it is built: `project-setup/references/01_layout.md` and `project-setup/references/05_frontend.md` § Published package or SDK.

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

The plan reads the version of the crate named `CRATE` under `DIR` before it asks crates.io, so a wrong name stops the run instead of tagging a release that never happened. `cargo publish --locked` builds from `Cargo.lock`. A crate that never leaves the repo says `publish = false` (`project-setup/references/15_releases.md` § Packages), and run `cargo semver-checks` before choosing the version (`project-setup/references/15_releases.md`).

## PyPI

`release-pypi.yml` builds with `uv build` and uploads with `pypa/gh-action-pypi-publish`, which also signs each file with an attestation. The build and the upload are separate jobs, so the build's code never runs where a publish token can be minted. The plan checks that `DIR`'s `pyproject.toml` names `PROJECT` and reads the version there, and the upload skips a file PyPI already has, because PyPI's cache can answer 404 just after an upload.

1. On pypi.org, add a trusted publisher: the owner, the repository, the workflow file name, and the environment if the workflow names one. For a project that does not exist yet, add it as a pending publisher, and the first upload creates the project. A pending publisher does not reserve the name; someone who registers it first takes it.
2. There is no step 2. PyPI needs no token at any point.

GitHub Packages has no Python registry. A private Python package stays a source-only package (`project-setup/references/11_conventions.md`), or goes to a private index outside GitHub.
