# The CI gate on GitHub

This page owns `gate.yml`: the ladder a person runs with `ctl gate`, run by GitHub Actions on a clean machine for every pull request and every push of the default branch. What the ladder holds and what green means: `project-testing/references/01_static-checks.md`. The release workflows start only after this gate passes (`01_releases.md`).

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

A repo with a GPUI desktop app uncomments the step that installs GPUI's Linux build packages (`07_desktop.md`), or its Rust row cannot compile. The gate builds for Linux only; the macOS and Windows builds first compile in `release-desktop.yml`.

Add it with `bash <skill folder>/scripts/add.sh gate`. Set `timeout-minutes` once a real run shows how long the gate takes. Costs and runner sizes: `06_github.md`.
