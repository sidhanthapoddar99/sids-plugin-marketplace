# GitHub — the rules every workflow follows, and what GitHub allows and charges

## Rules for every workflow

| Rule | Why |
|---|---|
| Pin every action to a full commit, with the version in a comment | A tag can be moved to other code; a commit cannot |
| `permissions: contents: read` at the top; each job asks for more by name | A job gets only what it uses, so a hijacked step can do little |
| `persist-credentials: false` on every checkout | The token does not stay on disk for later steps to read |
| No secret in a workflow that runs on `pull_request` | A fork's pull request runs code nobody has reviewed |
| `workflow_run` releases check `event == 'push'` | A gate run for a pull request never releases |
| One concurrency group per release workflow file (`github.workflow_ref`, not the name), never cancelled; a run that will skip waits in a group of its own | Two runs never publish at once, a run in the middle of publishing is never killed, and GitHub, which keeps one queued run per group, never drops a run that releases for one that does nothing |
| An environment only where the plan allows it | GitHub Free allows environments in public repositories only. Pro and Team allow them in private repositories too, but required reviewers stay public-only on those plans |
| `actionlint` passes, with `shellcheck` installed | It catches a wrong expression or permission before GitHub does, and with `shellcheck` it checks each `run:` script too; without it, actionlint skips the scripts silently |
| Something keeps the pins current | A pin never moves by itself, so a pinned action never gets its security fixes unless something proposes the new commit |

To keep the pins current, add `.github/dependabot.yml` on the user's word. Dependabot opens a pull request that moves each pin and its version comment, and the gate checks it like any other change:

```yaml
version: 2
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: monthly
    groups:
      actions:
        patterns: ["*"]
```

The workflow files in this skill pass `actionlint` with `shellcheck`, and this skill's `tests/test_project_release.py` checks the pins, the permissions and the scripts each one runs. `ctl check` refuses an action that is not pinned to a full commit. The registries' setup steps above cannot be tested without publishing, so test a new release workflow once with a throwaway version before trusting it.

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

At $12, GitHub Free's private allowance buys about 2,000 Linux x64 minutes a month. A gate that takes 10 minutes allows about 200 runs. A public repository pays nothing for any of it, which is one more reason the project-setup skill's own image builds in its public repository.

Sources: [included usage](https://docs.github.com/en/billing/reference/product-usage-included), [runner prices](https://docs.github.com/en/billing/reference/actions-runner-pricing), [Packages billing](https://docs.github.com/en/billing/concepts/product-billing/github-packages), [Actions limits](https://docs.github.com/en/actions/reference/limits), [runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), [environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments), [events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows), [npm trusted publishing](https://docs.npmjs.com/trusted-publishers), [crates.io trusted publishing](https://crates.io/docs/trusted-publishing), [PyPI trusted publishing](https://docs.pypi.org/trusted-publishers/), [immutable releases](https://docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/immutable-releases).

## Not covered

- Pre-releases (`1.4.0-rc.1`) and npm dist-tags other than `latest`. The version step makes only `x.y.z`.
- A server that deploys by pulling published images instead of building. `ctl up` builds from source and refuses to pull a built service.
- CI on another host, such as GitLab or a self-hosted runner. The scripts run anywhere; the workflow files are GitHub's.
- Private Python and Rust registries.
