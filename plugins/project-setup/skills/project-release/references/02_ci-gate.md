# The CI gate on GitHub

This page owns `gate.yml`: the checks a person runs with `fastgate run`, run by GitHub Actions on a clean machine for every pull request and every push of the default branch. What the gate holds and what green means: `project-setup/references/19_testing.md`, then the `fastgate` skill. The release workflows start only after this gate passes (`01_releases.md`).

`gate.yml` installs fastgate, runs `ctl setup`, then runs the gate on a fresh Ubuntu runner:

| Event | Runs |
|---|---|
| a pull request | `fastgate run --delta origin/<target branch>` |
| a push of the default branch | `fastgate run --delta <the commit before the push>` |
| a push whose base CI cannot find (a new branch, a force push), or a run by hand | `fastgate run` |

- It installs the fastgate version that `min-version` in `.fastgate/fastgate.yaml` names, from that release's own install script, so a new fastgate release never changes a run. Raise `min-version` to move CI. It must be 0.12.0 or newer, because in an older fastgate `fastgate run` takes the tests alone, and CI would be green without the lint and the types. The template ships `.fastgate/fastgate.yaml` as comments only, so CI fails until it is set up by the steps in those comments.
- `FASTGATE_GUARD=off`, because a runner has no user systemd for fastgate's memory guard. The runner's own memory is then the limit.
- `WORKTREE_ONLY=0`, because a CI clone is a main tree with no slots.
- A new push to a pull request cancels its older run. Every push of the default branch gets a group of its own, so its run is never cancelled or dropped from the queue, because each one decides whether its commit may release.
- The checkout has the whole history (`fetch-depth: 0`), because `--delta` needs its base.
- mise comes from `jdx/mise-action`, and `ctl setup` installs the tools. The action caches them, so the second run is fast. fastgate's stored passes are not cached, so every selected check runs.
- A private repository's runner has 2 cores and 8 GB, a public one's 4 cores and 16 GB. fastgate sizes its work to the machine. A Rust-heavy gate that still runs out of memory on 8 GB needs a larger runner (`06_github.md`).
- A pull request from a fork gets no secrets and a read-only token. The gate needs neither.

A repo with a GPUI desktop app uncomments the step that installs GPUI's Linux build packages (`07_desktop.md`), or its Rust target cannot compile. The gate builds for Linux only; the macOS and Windows builds first compile in `release-desktop.yml`.

Add it with `bash <skill folder>/scripts/add.sh gate`. Set `timeout-minutes` once a real run shows how long the gate takes. Costs and runner sizes: `06_github.md`.
