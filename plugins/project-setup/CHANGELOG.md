# Changelog

## 0.39.0

**Breaking: the template needs fastgate 0.12.0, where one command checks everything: `fastgate run`.** `fastgate gate`, `fastgate lint` and `fastgate typecheck` check nothing any more. They exit 2 and name the new call.

- `gate.yml`, the template's `AGENTS.md`, README and `ctl --help`, and the skill's pages use `fastgate run`.
- `ctl check` asks for `min-version: 0.12.0` or newer. In an older fastgate `fastgate run` takes the tests alone, so a CI with the new call and an old version would be green without the lint and the types.

### Moving a repo made from 0.38.3

1. Run `fastgate update`, so that `fastgate --version` says 0.12.0 or newer.
2. Set `min-version: 0.12.0` in `.fastgate/fastgate.yaml`, in the same commit as the next steps.
3. Replace the old calls in `.github/workflows/`, `AGENTS.md`, the README, the hooks and `ctl`'s help:

   | Old | New |
   |---|---|
   | `fastgate gate` | `fastgate run --delta HEAD` |
   | `fastgate gate --delta <base>` | `fastgate run --delta <base>` |
   | `fastgate gate --all` | `fastgate run` |
   | `fastgate lint <check>`, `fastgate typecheck <check>` | `fastgate run <check>` |

4. Take `scripts/config/_fastgate-rules.sh` and the two rows `fastgate run` of `ctl` from the template.
5. Run `./ctl check` and `fastgate run`.

## 0.38.3

**The template's `AGENTS.md` and `ctl --help` say to name all checks in one `fastgate run`.** They showed one check, and agents ran ten checks as ten commands, one after another. That left most cores idle.

### Moving a repo made from 0.38.2

1. In `AGENTS.md`, take the line "Test what you change with one command …" from the template. Remove lines that say to run one check at a time.
2. In `ctl`, take the row `fastgate run [check …] [--filter <text>]` from the template.

## 0.38.1

**The release check tries again when a registry is busy, on every curl.** `scripts/release/published.sh` sends the answer's body to a file. Before, it went to `/dev/null`, and curl 8.5.0, the one on Ubuntu 24.04 and its GitHub runner, cannot retry with that: a single 429 or 5xx answer stopped the release with `answered HTTP 000`. Nothing was ever published twice.

- The workflows pin `jdx/mise-action` v5.7.0 and `actions/setup-node` v7.2.0.
- Small wording changes in two pages and in older sections of this changelog.

### Moving a repo made from 0.38.0

1. Take `scripts/release/published.sh` from the template, if the repo has it.
2. In `.github/workflows/`, take the two pins from the add-on workflows. On GitHub's Windows runners, `mise-action` now keeps its data on the workspace drive.

## 0.38.0

**Breaking: the template now targets fastgate 0.9.2 and its config folder `.fastgate/`.**

- **`.fastgate/fastgate.yaml` is the template's fastgate setup guide**, comments only, written for fastgate 0.9.2: `fastgate init`, the fastgate skill's templates (`templates/starter/.fastgate/`, `templates/apps-stack/.fastgate/`), services with `run`, `ready`, `refresh`, `cleanup`, `reads`, `request`, `env` and `export`, and `pg.sh` for PostgreSQL.
- **`ctl check`, `ctl setup`, `ctl status` and `gate.yml`** read `min-version` from `.fastgate/fastgate.yaml` (YAML syntax, quoted or unquoted, with optional comments). `ctl check` accepts `0.9.2` or newer.
- **Skill pages, `template/AGENTS.md` and `template/apps/example-api-python/` match fastgate 0.9.2**: `fastgate vulnerabilities` replaces `cargo-audit` and `pip-audit`, `custom` checks run a project's own commands, and the API example's `tests/conftest.py` clones `start_data` per pytest-xdist worker from `DATABASE_URL` (`{ADMIN_URL}` from `pg.sh`) instead of reading `TEST_WORKER_DATABASE_URLS`.

### Moving a repo made from 0.37.1 or older

1. Ask the user before you run `fastgate update` to 0.9.2 or newer, because every project on the machine shares the program.
2. Set fastgate up in `.fastgate/` with the fastgate skill's setup page (`references/05_setup.md`), and set `min-version: 0.9.2` (or newer) in `.fastgate/fastgate.yaml`.
3. Take `scripts/common/` (with `template-core.sha256`), `scripts/config/_fastgate-rules.sh`, `scripts/config/check.sh` and `scripts/config/setup.sh` from the template. If the repo has `.github/workflows/gate.yml`, update its `Install fastgate` step to read `.fastgate/fastgate.yaml`.
4. If the repo uses the API example's pytest database fixture, update `tests/conftest.py` from `template/apps/example-api-python/tests/conftest.py` and configure `database.postgres` with `pg.sh` and `env: { DATABASE_URL: "{ADMIN_URL}" }`.
5. Run `fastgate check` and `./ctl check`.

## 0.37.1

**A restart under `ctl dev --build` no longer compiles.** The Rust example now starts the program its build wrote. Before, it started with `cargo run`, which compiled again after the old app was stopped. An edit made in between went in unasked, and one that did not compile left the app down.

**`ctl check` fails on a merge conflict marker.** A new rule names each line that starts with `<<<<<<< ` or `>>>>>>> ` in any text file git sees. Before, a half-resolved merge in `AGENTS.md` passed.

- `ctl dev --build` on an app without a build step no longer says that the app reloads its own source. Some apps build in their start command instead.

### Moving a repo made from 0.37.0 or older

A repo still on 0.36.5 or older does the steps of 0.37.0 as well.

1. Only for a Rust app under `ctl dev`: in `scripts/dev/_apps.sh`, let `app_cmd` start the binary, `<target folder>/debug/<binary name>`, in place of `cargo run`. Keep the program's arguments and variables. Give `app_build_cmd` the same binary with `--bin` and the same folder with `--target-dir`, as the template's `engine_target` does, and the same `--features`. If the app reads a `CARGO_*` variable at run time, set it in `app_cmd`.
2. In `scripts/dev/dev.sh`, take the new text of the "has no build step" refusal.
3. Take `scripts/config/check.sh` from the template, or copy its `conflict markers` step and help row. Then run `./ctl check`. Record a file that holds a marker on purpose as `conflict-marker <path>` under the exceptions in `AGENTS.md`.

## 0.37.0

**Corrected above, in 0.37.1:** `app_cmd` starts the built program, not `cargo run`.

**An edit no longer starts a Rust build.** `ctl dev` builds a Rust app once, before it starts. After the edits, `ctl dev --build` builds once more and restarts it. Before, a watcher ran a build after every edit. An AI makes dozens of edits before a change can be used, so those builds compiled half-finished work and wore the disk: in a test, 50 edits with 50 builds wrote 4.8 GB, and with one build 0.1 GB.

- **`ctl dev --build [app…]`** builds before it stops anything, so a failed build leaves the running app as it is. It refuses an app that a foreground `ctl dev` runs, and a port that a process `ctl` did not start holds.
- `scripts/dev/rust-watch.ts`, `scripts/dev/rust-watch.config.ts` and the `watchexec` tool are gone. The Rust example no longer needs Bun.
- `uvicorn --reload` and the frontends' hot reload stay, because they compile nothing to disk.
- `AGENTS.md` tells agents to finish the edits and then build once.

### Moving a repo made from 0.36.5 or older

Only a repo with a Rust app under `ctl dev` needs this.

1. Run `ctl dev stop` first, so no old watcher keeps running.
2. Delete `scripts/dev/rust-watch.ts` and `scripts/dev/rust-watch.config.ts`, and remove `watchexec` from `.mise.toml`.
3. In `scripts/dev/_apps.sh`, let `app_cmd` start the built program (0.37.1, step 1), add `app_build_cmd`, and drop `bun` and `watchexec` from that app's `app_tools`. Carry over any build command from `rust-watch.config.ts`.
4. In `scripts/dev/_controllers.sh`, remove the Rust app's entry.
5. Take `scripts/dev/dev.sh` and the `dev --build` help row in `ctl` from the template. A repo that keeps its own `dev.sh` copies the `--build` parts.
6. Copy the paragraph on Rust builds into `AGENTS.md`.

## 0.36.5

**`ctl check` asks for `min-version` 0.7.0 or newer** in `fastgate.toml`. Before, it took 0.5.0, so a new project could start on an old fastgate.

### Moving a repo made from 0.36.4 or older

A repo keeps its own copy of the check, so nothing changes until you take the new one.

1. Ask the user before you run `fastgate update`, because every project on the machine shares the program.
2. Set `min-version` in `fastgate.toml` to 0.7.0 or newer. CI installs the version it names.
3. Take `scripts/config/_fastgate-rules.sh` from the template, then run `./ctl check`.

## 0.36.4

**`ctl check` is much faster, with the same rules and messages.** On one developer machine, a copy of the template with 10,500 files went from about 60 s to 1.2 s, and the plain template with a filled `.env` from 3.2 s to 0.9 s.

- The source size and doc pointer rules read all files with one `wc` and one `grep`. Before, they started several processes for each file.
- Each Compose config, and each modifier on a config, is rendered once. Before, one call validated it and a second one read it.
- **A source file the check cannot read is now named and fails it**, and the later rules still run. Before, such a file stopped the check halfway.

**mise installs rustfmt and Clippy with Rust on every machine.** The template's `.mise.toml` names both. Before, a machine whose rustup uses the `minimal` profile got neither, so the lint could not run there. A `rust-toolchain.toml` that names them did not help, because mise sets `RUSTUP_TOOLCHAIN`, which goes first.

**Corrected below, in 0.36.3:** fastgate 0.5.0 does not make you move a `[database.<name>]` into a resource file.

### Moving a repo made from 0.36.3 or older

1. Take `scripts/config/check.sh` from the template, and keep the repo's own rules.
2. With a Rust app, write the Rust line of `.mise.toml` as `rust = { version = "<your version>", components = "clippy,rustfmt" }`. Then run `./ctl setup` and `./ctl check`.

## 0.36.3

**Breaking: the template needs fastgate 0.5.0.** From that version a database, or any other service a test uses, is a resource file with the project's own commands.

- **`fastgate.toml`'s comments have a step for resources**: one file per resource in `.fastgate/resources/`, what `inputs`, `prepare`, `start`, `ready`, `stop` and `release` are for, helper scripts in `.fastgate/resources/scripts/`, tools called directly and never through a wrapper such as `ctl`, and no read of `.env`. The fastgate skill has the exact keys and the recipes. The advice on `build-template` is gone.
- **`ctl check` asks for `min-version` 0.5.0 or newer**, the first fastgate with resource files.
- The API example's tests read `TEST_WORKER_DATABASE_URLS` as before. The project's resource file sets it, and puts the search path in each URL.

### Moving a repo made from 0.36.2 or older

1. Ask the user before you run `fastgate update`, because every project on the machine shares the program. Then follow the fastgate skill's notes on updating to 0.5.0. A `[database.<name>]` still works there, and nothing in it has to move.
2. Check each resource file against step 5 of the template's `fastgate.toml`, and set `min-version` to 0.5.0 or newer. CI installs the version it names.
3. Take `scripts/config/` from the template. Then run `fastgate check` and `./ctl check`.

## 0.36.2

**Breaking: a version is raised in a release commit, and CI publishes it.** A merge sets no version any more, and testing needs nothing from `ctl`.

- **Removed: `scripts/release/landing.sh` and `scripts/release/versions.sh`**, with `VERSION_PARTS`, `PRODUCT_PART`, `--minor` and `--major`. `fastgate merge` needs no hook. `15_releases.md` § The release commit has the steps that replace them.
- **Each release workflow reads its part's version from the part's own manifest**, in one step of its plan: `package.json`, `pyproject.toml`, the crate as Cargo reads it, a Go module's newest tag, or for an image the file its new `MANIFEST` names. `TAG_PREFIX` in its env says what stands before the version in the tag: `<part>/v`, or `v` for the product. `plan.sh` and `github-release.sh` take the tag prefix and the version as arguments. A Go part with no tag yet releases nothing, where it was version `0.0.0` before.
- **Removed: `ctl release status`.** It would need a second copy of what each workflow reads, and the two could disagree. `gh release list` shows what is released, `published.sh <kind> <name> <version>` asks a registry about one version, and `project-release/references/08_changelog-and-notes.md` § The flow has the steps of a release.
- **Removed: `scripts/db/migrate-test.sh`.** A project with database tests names its own migration command in fastgate's config, as the fastgate skill shows. `ctl db migrate` stays. The oldest `min-version` stays 0.4.4, because the API example's tests need the search path that fastgate puts in each worker's URL from that version on.
- **`ctl check`'s `releases` rule** asks each release workflow for a `PART`, a `TAG_PREFIX` and a `DIR` that exists, and no longer reads a list of parts.

### Moving a repo made from 0.36.1 or older

1. Delete `scripts/release/landing.sh`, `scripts/release/versions.sh`, `scripts/release/status.sh` and `scripts/db/migrate-test.sh`. Note what `PRODUCT_PART` and each `tag:` line said first.
2. Take `ctl`, `scripts/release/` and `scripts/config/` from the template, and keep the repo's own verbs.
3. In `fastgate.toml`, remove `version` and `after` under `[merge]`. Under `[database.<name>]`, name the project's own migration command in `build-template`.
4. Take each release workflow again with `scripts/add.sh`, and fill its values from the old file. Give `TAG_PREFIX=v` for the old `PRODUCT_PART`, and the old `tag:` prefix for a Go part, because a new prefix would release a released version again.
5. Take the version rule under `## Working rules` from the template's `AGENTS.md`. Then run `./ctl check`.

## 0.36.1

**The template carries `fastgate.toml` as a guide only.** fastgate's config belongs to the fastgate skill, so a copy here drifted from it.

- **`fastgate.toml` holds comments only**, no table: what the file is, how to install fastgate, how to get the fastgate skill (Claude Code, Codex, `npx skills`, or `fastgate --skill`), how to set it up from the skill's setup page and its starter or templates, and fastgate's GitHub. It also names this template's own hooks to wire, `scripts/release/landing.sh` for `[merge]` and `scripts/db/migrate-test.sh` as a database's build step, and that `min-version` must be at least 0.4.4.
- **`.fastgate/` is gone from the template.** The bootstrap sets fastgate up by following those comments and the fastgate skill, and never copies a config from this skill.
- **`ctl check` fails on a file that is not set up**, with one line: `fastgate.toml is not set up yet: follow the steps in its comments`. `ctl setup` and `ctl status` show it as a warning, because setup is how a new repo starts. Once set up, `ctl check` asks only for `min-version` 0.4.4 or newer: the config's shape is fastgate's, and `fastgate check` proves it. The fastgate rules moved to `scripts/config/_fastgate-rules.sh`.
- **No workarounds for fastgate 0.4.3 left.** A database suite needs fastgate 0.4.4: `scripts/db/migrate-test.sh` joins the server's network through `DATABASE_CONTAINER = "{container}"` instead of finding the server by its port, and no longer creates extensions first, because the build signs in as a superuser. The API example's `conftest.py` no longer looks up the copy's schema, because each worker URL carries its search path. `landing.sh landed` prints the next step, which fastgate 0.4.4 shows.
- `gate.yml` says to set `fastgate.toml` up when it holds no `min-version`.
- The page on moving an older repo is gone from `08_ctl.md` and `SKILL.md`; the note below replaces it.

### Moving a repo made before 0.36.0

For the agent that moves a repo which still has `ctl gate` and `ctl merge`:

1. Delete `scripts/gate/`, `scripts/test/test.sh`, `scripts/test/_test-database.sh`, `scripts/release/merge.sh`, `scripts/common/_test-settings.sh`, and the TESTING section of `.env.template`.
2. Take `ctl`, `scripts/common/`, `scripts/worktree/`, `scripts/config/`, and `scripts/release/` from the template. Keep the repo's own verbs and workers and its `[ADAPT]` blocks. For its release workflows, follow 0.36.2 § Moving a repo made from 0.36.1 or older.
3. Copy the template's `fastgate.toml` and set it up by the steps in its comments. Turn each row of the old `scripts/gate/_targets.sh` into part of fastgate's config, as the fastgate skill says.
4. Replace `ctl gate` and `ctl merge` with `fastgate gate` and `fastgate merge` in `AGENTS.md`, the README, the hooks and the CI workflow. The template's `AGENTS.md` has the text.
5. Run `./ctl check` and `fastgate gate --all`, then land the move with one `fastgate merge`.

## 0.36.0

**Breaking: fastgate now runs a repo's tests, linters, type checks and merges.** `ctl gate`, `ctl merge` and the `project-testing` skill are gone. The `fastgate` plugin, in this marketplace, owns everything they did. A repo made from an older template keeps working as it is; 0.36.1 § Moving a repo made before 0.36.0 has the steps to move it.

- **The template ships `fastgate.toml` and `.fastgate/`.** They need fastgate 0.4.3. The one boundary they hold runs `ctl check`; each app adds its own. `ctl check` fails a repo whose apps hold code while `[gate] without` still leaves out lint or type checks, so no app passes unchecked.
- **`fastgate merge <branch>` lands work.** `scripts/release/landing.sh` gives it this repo's two steps: the version step before the gate, and the tags of `tag:` parts once the branch has landed. `ctl release status` now prints the steps of a release, which `ctl merge` printed before.
- **A database suite runs on servers fastgate starts.** `scripts/db/migrate-test.sh` builds the test database with the migration image production runs. The API example's `tests/conftest.py` gives each pytest-xdist worker its own database from `TEST_WORKER_DATABASE_URLS`.
- **`ctl` names a missing or old fastgate** in `ctl setup` and `ctl status`, with the command to run. It installs nothing, because every project of the user shares that program. `ctl --help` lists the common fastgate commands.
- **`ctl worktree` sees a running fastgate.** A slot where one works counts as busy.
- **Removed from the template:** `scripts/gate/`, `scripts/test/test.sh`, `scripts/test/_test-database.sh`, `scripts/release/merge.sh`, `scripts/common/_test-settings.sh`, and the TESTING section of `.env.template` (`TEST_CPUS`, `TEST_BUILD_JOBS`, `TEST_MEMORY`, `TEST_DB_WORKERS`). The browser suite's stack stays, as `bash scripts/test/e2e.sh`.
- **One basic page on testing, `19_testing.md`:** what each kind of check proves, and what fastgate is. How to use it is the fastgate skill's.
- **`gate.yml` runs `fastgate gate`** with the fastgate version `min-version` names.
- On Claude Code this plugin now installs the `fastgate` plugin with it. On Codex, install it beside this one.

## 0.35.0

- **What a release says has a page: `project-release/references/08_changelog-and-notes.md`.** It sets the `CHANGELOG.md` shape (Keep a Changelog: `## [x.y.z] - date`, the sections Added, Changed, Deprecated, Removed, Fixed and Security, compare links), one line per bullet because a GitHub Release shows every newline, outcome-first wording with issue links, the release pull request's title and body, and why every release lands through a pull request. `01_releases.md`, `15_releases.md` and both `SKILL.md` files point to it.
- **The product's tag can be plain `v<x.y.z>`.** `PRODUCT_PART` in `scripts/release/versions.sh` names the part whose tags drop its name; every other part keeps `<part>/v<x.y.z>`. Empty, the default, changes nothing. `versions.sh` refuses a product part that has `<part>/v` tags already, because the next push would release its versions again under the new name, and a `tag:` part.
- **A GitHub Release carries the changelog section and GitHub's notes.** `github-release.sh` writes the section, a `---` line, then GitHub's "What's Changed" list and compare link, both starting at the part's previous tag from the new `versions.sh --previous`, so they never cover another part. Before, a section replaced GitHub's notes.
- **`ctl merge` names the release pull request.** In a repo with release workflows, a merge that moves a version prints the three steps (rename `## [Unreleased]`, push the branch and `gh pr create` with the `Release <version>` title, merge with a merge commit) instead of a push of the default branch. Without release workflows it still says to push.

## 0.34.0

- **SQLx is the only migration runner.** The template and its reference pages no longer mention Flyway. The rule that let a project keep Flyway is gone from `06_backend.md`, with the steps for moving one to SQLx; those stay in the 0.24.0 entry below. `10_production.md`, `03_test-speed-and-resources.md` and the template's comments follow.
- **`ctl check` accepts no rename of an applied migration.** It allowed one, `V<n>__<name>.sql` to `<n>_<name>.sql` with the same bytes, for the move from Flyway. A project that has not merged that move yet should merge it before it takes this version's `scripts/config/check.sh`.

## 0.33.1

- **The old worktree name-link clean-up is gone.** An older `ctl` named each slot with a link, `.worktrees/<branch> -> slot-<n>`, and `ctl worktree create`, `remove` and `trim` deleted any such link they found, while `list` named it. Every repo has long since dropped those links, so the clean-up only cost a walk of `.worktrees/` on every command. Removed from `scripts/worktree/_pool.sh` (`WT_OLD_LINKS`, `wt_drop_old_links`) and `scripts/worktree/worktree.sh` (the calls and the `list` notice), with its test in `tests/ctl/worktree.test.ts` and its paragraph in `13_worktree.md`. A link left over now just sits in `.worktrees/`, which no command reads; delete it by hand.

## 0.33.0

- **Container logs survive a deploy.** Docker deletes a container's log with the container, and `ctl up` recreates every changed service, so a deploy lost the old containers' last lines, often the error that prompted it. `ctl up`, `ctl down` and `ctl clean` now copy each container's log first, to `$LOGS_DIR/containers/<UTC YYYYmmdd-HHMMSS>/<service>.log.gz`, with Docker's timestamps. The helper is `container_logs_archive <project>` in the new template-core file `scripts/common/_container-logs.sh`.
  - **Every container of the project**, running or stopped, an exited `migrate` too. `ctl up` copies after the build and before the schema one-shots and the `up` recreate anything.
  - **Only new lines.** A container archived before gives only the lines from its last archived one on, by the timestamp Docker wrote (`containers/.since/<id>`), so a running PostgreSQL is not copied again on every deploy. The read is inclusive: a line can land in two archives, never in none.
  - **Never fails a deploy.** Each problem is a warning naming what was not kept.
  - **Retention:** `CONTAINER_LOGS_KEEP_DAYS` in `.env`, empty is 60 days, `0` keeps all. `ctl check` names a value that is not a whole number, because such a value deletes nothing.
  - `ctl setup env` also creates `logs/deploy/` and `logs/containers/`.
- **A logs page, `18_logs.md`,** owns the topic: `logs/` against `data/`, `LOGS_DIR` and its `.gitignore`, one `$LOGS_DIR/<kind>/` folder for each kind of log (`dev`, `run`, `deploy`, `containers`, `test_build`, `perf`, `backups`, and `<service>/` for a service that writes files, such as nginx), what each holds, how long it is kept, and the archive. `SKILL.md` has a "Where do logs go" row, and `01_layout.md`, `02_env.md`, `08_ctl.md`, `09_ctl_docker.md` and `10_production.md` point to it.

## 0.32.1

- **SQLx's history stays in `public`.** SQLx names `_sqlx_migrations` without a schema, and PostgreSQL's default search path puts a schema named like the role first. In a repo whose first migration creates a schema with the role's name, the second run made a new, empty history there and applied every file again, failing at the first one. The `migrate` service's `DATABASE_URL`, and the test database's migration, now end in `?options=-c%20search_path%3Dpublic%2C%22%24user%22`, which puts `public` first, as Flyway's `defaultSchema=public` did. Checked against the pinned migration image: without the option the second run fails, with it the second run applies nothing. No new image: the option is part of the address. `06_backend.md` says why, and that a Flyway move inserts its rows in `public._sqlx_migrations`.

## 0.32.0

- **Exit 3 means "could not run", and it is never green.** A check that could not run, such as a suite whose outside checkout `.env` does not name, read as red before: the ladder stopped there and named no missing input. The template's gate, test and merge scripts now treat it as its own outcome, carried over from a product made from the template.
  - **`worker` rows in `scripts/gate/_targets.sh`.** A row marked `worker` runs its project worker, `scripts/test/<name>.sh`, instead of the ecosystem's runner. Exit 0 passed, 3 could not run, any other code failed. `ctl gate test` names each suite that could not run and exits 3. A `worker` row takes no test name filter, and a missing script stops the run before any suite.
  - **`ctl gate` runs the rest of the ladder after a rung exits 3**, keeps no receipt for that rung or the run, and ends with exit 3 and `gate NOT green`.
  - **`ctl merge` lands nothing when the gate exits 3**, and says the gate could not run all of its checks, not that it is red.
  - `project-testing` (`01`, `02`, `03`, `SKILL.md`), `08_ctl.md`, `15_releases.md` and the template's `AGENTS.md` say so. The gate tests that used exit 3 for a red rung now use exit 1.

## 0.31.0

- **Run tests through `ctl gate test`**. With no app, it runs every suite and holds the ladder lock. Name one or more apps for a focused run, or use `ctl gate test --changed [ref]` to use the ladder's reach rules. Add `--dry-run` to see the targets first.
- **Filter one app by test name.** `ctl gate test <app> -- <filter>` uses the app's test runner and succeeds only when it reports a passing test. `ctl gate test e2e [--keep]` runs the browser suite.
- The retired test verb exits 1 and prints the replacement command with its arguments quoted for the shell.

## 0.30.1

- `ctl merge` now versions Docker changes for whole-repo parts. See [shipping paths](skills/project-setup/references/15_releases.md#shipping-paths).

## 0.30.0

- **SeaweedFS, S3-compatible object storage, is a template engine** beside PostgreSQL, Redis and Neo4j. Two products ran it by hand. Both health checks ran `timeout 2 curl` every 3 s in a container where `weed` is process 1 and never reaps, so the helper `timeout` leaves behind piled up as zombies: 36,000 in 34 hours in one, 93,000 in three days in the other, until `docker exec` failed and the store read as unhealthy. The template's service:
  - **`init: true`**, so a small init is process 1 and reaps whatever a check leaves.
  - **Only the S3 gateway listens on the network.** The master, volume and filer APIs check no key, so they bind the container's loopback; `+expose_db` publishes the S3 port alone, on loopback.
  - **One S3 key with no config file.** `ctl setup` generates `S3_ACCESS_KEY` and `S3_SECRET_KEY`; compose hands them in as `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, which SeaweedFS uses while it has no S3 config file. A new key takes a restart, and no `s3.json` needs rewriting.
  - **Healthy means writes are accepted.** After a restart S3 answers in seconds but the master refuses writes until it has reloaded its volumes. The check asks the master to look up an absent volume in a reserved collection: 503 until it can place writes, 404 after. Each request is bounded by `curl --max-time`, never `timeout`. It checks every 2 s while starting and every 30 s after. Checked on 4.55: the check turned healthy at the first accepted write after a restart with data.
  - **`seaweedfs-init`** (`apps/database/seaweedfs/init.sh`), a schema one-shot like `neo4j-init`, creates `S3_BUCKET` when it is missing. `ctl db migrate up` runs it when `seaweedfs` is in `DATA_SVCS`, and the API waits on it.
  - **`ctl db backup` copies the objects with the rows.** The rows name the objects, so a dump without the matching copy is not a recoverable backup. With `seaweedfs` in the data core, a backup refuses while an app container or a `ctl dev` process runs, dumps, then stops SeaweedFS, tars its store into `seaweedfs.tar`, checks the archive lists, and starts it again. `--no-objects` skips the copy and says the folder is not recoverable. `ctl db restore` checks `seaweedfs.tar` before any change and replaces the store with it after PostgreSQL. The writer check is one shared helper, `scripts/db/_writers.sh`, which restore used inline before.
  - `ctl db shell seaweedfs` opens `weed shell`. `DATA_SVCS`, `SCHEMA_SVCS`, `MODIFIER_REQUIRES`, the `dev` preset and `+env_override` (`S3_ENDPOINT`) name it; `template-core.sha256` is regenerated. `00_bootstrapping.md` has a "No object storage" row, and `04_stack.md`, `06_backend.md`, `08_ctl.md`, `09_ctl_docker.md` and `10_production.md` say how to run it, and that a backup is the dump and the object copy together.
- **`ctl check` refuses a health check that runs `timeout` without `init: true`**, naming the service and the file, because each run leaves a process that nothing reaps. It reads the compose model of every config, and of every modifier on each config it fits. A probe bounded by its own flag, such as `curl --max-time` or `--connect-timeout`, passes.

## 0.29.0

Two fixes from the move of three products from Flyway to SQLx:

- **A password a URL takes must be URL-safe.** `DATABASE_URL` and `REDIS_URL`, in `.env.template` and in compose, put `POSTGRES_PASSWORD`, `POSTGRES_USER` and `REDIS_PASSWORD` into the URL unencoded. A password set by hand with `@ : / ? # %` or a space broke the URL, so the next deploy failed at its migration. A new `url_credential_problems` in `_lib.sh` reads every URL in `.env.template` and the compose files and names each value it takes that holds anything but letters, digits and `. _ ~ -`. `ctl check`, `ctl dev`, `ctl up` and `ctl db migrate up` refuse such a value. Generated credentials always pass.
- **Migrations no longer spend the start-up time limit.** `ctl up` ran the schema one-shots inside its timed `compose up`, so a long but correct migration, or the first download of the migration image, read as "activation failed or timed out". Each one-shot in `SCHEMA_SVCS` now runs first with `compose run`, to its end, and the 120 seconds start after them. A failed one stops the start before any app runs.
- **Tests.** `test_dev_data_core.py`'s fake `docker stop` still expected `--time 10`, so four of its stop tests failed after 0.28.1. The fake now reads the container from the stop and the grace from `StopTimeout`.

## 0.28.2

- **`ctl check`'s migration rule compares migrations only.** It ran `git diff` over the whole `apps/database/postgres/migrations/` folder, so editing a `README.md` kept there failed the check as an edited migration. It now compares only the `.sql` files directly in the folder, the files SQLx applies; the newest version on the default branch is read from the same files.

## 0.28.1

Four `ctl` fixes in the template, found in a downstream project's full scan:

- **A value keeps every `=`.** `IFS='=' read -r k v` drops one trailing `=` from the value, so `KEY=dGVzdA=` loaded as `dGVzdA` and a base64 secret lost its padding. A new `read_env_line` in `_lib.sh` splits at the first `=`, and every `KEY=value` loop uses it: the env loader, credential generation, `ctl check`, the dev env check and the gate lock. `template-core.sha256` is regenerated.
- **`ctl stop` waits each container's own grace.** It ran `docker stop --time 10`, so it killed the template's own API (`stop_grace_period: 35s`) and engines (`30s`) mid-shutdown. `docker stop` now runs without `--time`, so each container waits the grace its compose service sets. Host processes keep `PROCESS_STOP_TIMEOUT`.
- **`ctl build start` serves a static build with no download.** It ran `bunx serve`, an unpinned package fetched from npm on every start. A new `scripts/test/serve-static.ts` serves the snapshot with Bun alone, on 127.0.0.1, with the same fallback to `index.html`, and refuses a path outside the snapshot.
- **`ctl clean` stops on a missing cargo.** It ran `cargo clean 2>/dev/null`, so with no cargo it stopped halfway with no message. It now checks for cargo before it removes anything, names the install step, and shows a failing `cargo clean`.

## 0.28.0

- **Desktop apps, GPUI by default.**
  - project-setup's new page `17_desktop.md` covers:
    - why GPUI (GPU-drawn, no browser engine, the fastest and lightest), and when Tauri or Electron instead;
    - taking GPUI through GPUI Kit, pinned exactly. GPUI Kit pins one GPUI snapshot, and a second GPUI from Zed's repository would not mix with it;
    - the app's shape, settings and built-in backend URL, talking to the backend (no CORS, the same security rules);
    - sign-in through the system browser with PKCE and a loopback redirect, tokens in the keychain;
    - the dev loop and `#[gpui::test]` tests.
  - `04_stack.md` names GPUI as the desktop choice and points to the page. Its terminal and mobile rows no longer name `ctl build cli` and `ctl mobile-api-codegen` as if the template had them: a project adds them.
  - project-release gains `07_desktop.md` and a `release-desktop.yml` add-on (`add.sh desktop`). It builds a universal macOS `.dmg` (signed, notarized and stapled when the five `APPLE_*` secrets are set), a Windows `.zip`, and Linux `.tar.gz` files the curl installer installs.
  - Windows signing is documented (Azure Artifact Signing), not wired in. In-app updates are a "version X is out" notice; installing the update for the person is not covered.
  - None of it has run on GitHub yet.
- A third skill, `project-release`, owns CI and publishing on GitHub. It sits beside `project-setup` and `project-testing` in this plugin, and the three name each other the way the first two already did:
  - `project-setup/SKILL.md` names it in the sibling paragraph, step 9 of § Before anything, the page table, the stage table and § Out of scope.
  - `project-testing/SKILL.md` and the template's `AGENTS.md` name it too: the brief's Working rules say to load it before adding CI, publishing, or making or checking a tag or a release.
- **What counts as a release.**
  - A version is what `ctl merge` sets.
  - A release is a version that leaves the repo, in a registry or as files on a GitHub Release.
  - A tag is created by the release workflow after it publishes, so a tag always names something people can get. A part that only deploys from source has versions and no releases.
  - Why the workflow tags, and not `ctl merge`: a tag made before publishing can name a version that never reached the registry, and GitHub starts no workflow when more than three tags are pushed at once.
- **Six pages.**
  - `01_releases.md`: releases and tags, what `ctl` does, adding a workflow, and what to do when a published version is bad (deprecate, yank, release the fix).
  - `02_ci-gate.md`.
  - `03_packages.md`: npm and GitHub Packages, crates.io, PyPI, each by trusted publishing, with its one-time setup.
  - `04_binaries.md`: Rust and Go binaries for Linux, macOS and Windows, and the curl installer.
  - `05_images.md`.
  - `06_github.md`: the rules every workflow follows, how Dependabot keeps the commit pins current, and GitHub's limits and prices for public and private repositories, checked on 2026-11-28 with sources.
- **Add-ons in `template/`, at their project paths, copied one at a time by `scripts/add.sh` on the user's word.**
  - `gate.yml`.
  - `release-npm.yml`, `release-crate.yml`, `release-pypi.yml`, `release-image.yml` and `release-files.yml`. `add.sh` fills the part, the values given and the default branch, refuses a part `VERSION_PARTS` lacks or a file that exists, and lists what is still to fill.
  - **Each release workflow** runs after `gate` passes on a push of the default branch, or by hand. It reads the part's version, asks the registry whether it has it, publishes only a new version, then tags it and creates its GitHub Release. A rerun is safe at every step. Every action is pinned to a commit, and every workflow starts with read-only permissions.
  - `release-files.yml` builds Rust or Go for linux amd64 and arm64, darwin arm64 and amd64, and windows amd64. Linux Rust builds use musl, so they run on any Linux; a glibc build made on Ubuntu 24.04 would not start on Debian 12, Ubuntu 22.04 or RHEL 9. It names each file `<part>-<version>-<os>-<arch>.tar.gz` (`.zip` on Windows) and lists them in `SHA256SUMS`.
  - `install.sh` becomes `scripts/release/install-<part>.sh`, for `curl -fsSL …/install-<part>.sh | sh`. It is POSIX sh, for Linux and macOS, amd64 and arm64. It takes the newest file named for this part and system, or `--version`, refuses one whose checksum does not match, and installs to `~/.local/bin` or `--dir`, without sudo. It runs from a `main` called on the last line, so a download cut short runs nothing. A private repository works with `GITHUB_TOKEN` and curl: the files come through GitHub's API, and the token never reaches the storage host.
  - `release-image.yml` is this repo's own `psg-sqlx-migrate` workflow made general: only the newest commit on the default branch moves the moving tags.
- **`ctl` gains `ctl release status`.** For each release workflow it shows the part's version in this checkout, its tag, and whether the registry and GitHub have them. It changes nothing. No verb publishes, because the registries trust a CI workflow and not a laptop.
- **`ctl check` gains a `releases` rule.** Each release workflow must name a part `VERSION_PARTS` lists and a `RELEASE` kind, with no placeholder left, and every action in `.github/workflows/` must be pinned to a full commit.
- **`ctl merge`'s last line** says the push will release, when the repo has release workflows.
- **`scripts/release/` in the template** gains `plan.sh`, `published.sh`, `notes.sh`, `github-release.sh` and `_workflows.sh`. `versions.sh` gains `--current`, `--tag`, `--newest` and `--parts`, so a workflow, `ctl release status` and `ctl merge` read a version one way. A part's tag is always `<part>/v<x.y.z>`, even in a repo with one part, so adding a part never renames a released version's tag.
- **A second review fixed nine more:**
  - **Workflow names and concurrency.** Two release workflows of one kind shared a name, and with it a concurrency group, so GitHub could cancel one part's release without an error. Each workflow is now named for its part, and its group is keyed on its file.
  - **Tag names.** A tag changed form when a second part was added, which re-released the current version.
  - **"Re-run failed jobs".** It reused the plan's old answer. Every job that publishes now asks `plan.sh` again before it publishes.
  - **Late runs.** An older version whose gate finished late could publish after a newer one, take the Latest badge, or fail on npm. It is now `superseded` and publishes nothing.
  - **`tag:` parts.** A `tag:` part could be built from a later commit than its tag. It is now built from the tag's commit.
  - **Smaller fixes:**
    - the actionlint test now runs with shellcheck;
    - the installer reads GitHub's JSON with mawk 1.3.3 too, uses public links when only wget is present, and skips drafts and pre-releases;
    - `add.sh` keeps `&` and `\` in a value;
    - a GitHub Packages answer without a package document stops the check;
    - with several parts, the root changelog is read only when named.
- **A first review before release fixed eleven problems.** The two serious ones:
  - The tag could land on a later commit than the one published, because GitHub sets `GITHUB_SHA` itself; the release script now reads `RELEASE_SHA`.
  - A `tag:` part read a newer tag than its commit holds; it now reads `git tag --merged HEAD`.
- **Tests.**
  - `project-setup`'s `test_release.py` (48 tests) runs the release scripts against a local HTTP registry and, read-only, the live registries. It also covers `ctl release status` and the `releases` rule of `ctl check`.
  - `project-release`'s `tests/test_project_release.py` (55 tests) checks every workflow for pins, permissions, secrets, the scripts it runs, and `actionlint` with `shellcheck`. It runs `add.sh` on a scratch repo, and runs the installer under dash against a fake GitHub on each system, including a wrong checksum, a private repository whose API redirects to a second host, a download cut short, drafts, and mawk, nawk and BusyBox awk.
  - `merge.test.ts` checks the new last line of `ctl merge`.
  - Not tested: a real publish, the macOS and Windows build rows, Apple signing and notarization, and an image's first release on ghcr.io, which all need a run on GitHub.
- **Upgrading.** A project on 0.27 needs no change. To add CI or releases, take `scripts/release/`, `scripts/config/check.sh` and the `release` lines of `ctl` from the template, then run `add.sh`.

## 0.27.0

- `project-testing` gains `05_state-machines.md`: finding implicit state machines and making them explicit. An implicit machine is behaviour with states and moves that the code never names in one place: flags, optional fields, a status column, timers, call order or a file on disk. The page holds what counts as one and what does not, the eighteen shapes where real ones hid, search patterns for Rust, TypeScript, Python, Go, SQL and shell, a check for one change that adds state (no approval needed), the scan of a whole code base (questions for the user first, inventory, split, a shared scanner brief, a coverage gate, the lead's checks, merge, ranking by harm in groups A to G, the forms, proposals in rounds, the hand-over), a filled scanner brief and finding template, three explicit forms with sketches (one type and one move function, a typed state per stage, a table of allowed moves enforced by a trigger, and a shell form), the nine steps of one conversion with its tests, what to leave as it is, and a sample rule for `AGENTS.md`. It is written from a real scan of a large code base, with every project detail left out, and tested by a fresh agent with only the skill on a ten-file sample with four planted machines: it found all four and their bugs, counted the one explicit machine and skipped both decoys, and converted a status column with seven tests against PostgreSQL, five of which failed before the change. Its notes, and a rubric review, corrected the page: the finding header names its fields; the Rust sketch has no wildcard on the state, so a new state fails to compile; the shell sketch checks `$(phase_of)` and refuses an unknown phase; the SQL trigger takes its column as an argument and checks the first state an insert writes (proved on PostgreSQL 19); a one-agent scan says what it skips; and converting a column says what happens to writers' `WHERE status =` guards. The scan is a review pass in `04_review.md`, so it runs on the user's word; `02_dynamic-tests.md` points at the page for a machine's tests, and the skill's description and tiers name it.

## 0.26.0

- A second skill, `project-testing`, now owns tests, the gate and review passes. Its four pages are the old `10b`, `10c`, `10d` and `10a`, moved whole and renumbered: `01_static-checks.md` (what is green, the ladder, the rung contract, linters, layer rules, the CI command, git hooks), `02_dynamic-tests.md` (the kinds of test, where tests live, the suite rules, the throwaway PostgreSQL and database test workers, the browser suite), `03_test-speed-and-resources.md` (the TESTING and RUST settings, gate modes and selection, gate receipts, the lock and the memory lid, Rust test builds, the rules for fast verification) and `04_review.md` (the review passes). Its `SKILL.md` holds the page map, seven principles, what to run before handing work over, what to do when a gate is red, slow or stuck, and what the agent decides alone.
- Why: an agent that writes or fixes a test in one app never loaded `project-setup`, whose description skips work inside one file. The new skill's description names those cases, and a testing question now loads a 70-line `SKILL.md` instead of project-setup's map. `project-setup` keeps seventeen pages, and its description no longer lists the gate, its modes, receipts, TESTING settings, hooks or the browser suite.
- The two skills are one system. The template, `ctl`, `scripts/gate/` and `scripts/test/` stay in `project-setup`. A path that starts with `project-setup/` or `project-testing/` names the sibling skill's folder, which sits beside it under the plugin's `skills/`. Claude Code and Codex install the whole plugin, so the pointers resolve; a host that copies one skill alone, such as Hermes, does not. `documentation/08_this-marketplace.md` records that exception to the rule that a skill keeps everything it needs in its own folder.
- Every link to the old pages now names the new path: thirteen of `project-setup`'s pages, its `SKILL.md`, the template's `AGENTS.md` (whose Working rules now tell an agent to load `project-testing` before it writes or fixes a test, runs or debugs `ctl gate`, changes the ladder or offers a review pass) and the two frontend READMEs. Two comments in `scripts/test/test.sh` named the page `10c`; they no longer name a page, as `11_conventions.md` asks of code. The Claude manifest lists the new skill; the Codex manifest reads `./skills/` and finds it.
- `project-setup/SKILL.md` § Before anything gains step 8: load `project-testing` as well when the task runs `ctl gate`, `ctl test` or `ctl merge`, writes or fixes a test, adds, renames or removes an app, or reaches a review pass. A bootstrap runs the gate and an audit checks the ladder, so without the step an agent could do both without the rules that govern them.
- `project-setup`'s pages close the gap the move left: `08a_ctl_docker.md` is now `09_ctl_docker.md`, and `09_production.md` is now `10_production.md`. Pages `11` to `16` keep their numbers. Every link names the new file, the template's `AGENTS.md` included.
- The migration image gets moving tags. Each version keeps its exact tag, such as `0.9.1`, which never moves; `0.9`, `stable` and `latest` move to each new version. All four name `sha256:9c3147e5…` now. They are for running the image by hand or in CI. The template keeps `0.9.1@sha256:9c3147e5…`, because Docker runs the digest whatever the tag, and the version tag also tells the reader which `sqlx-cli` runs, where `stable@…` would go on saying `stable` after `stable` moved. The workflow no longer builds a version that is already published: it only points the moving tags at it, and checks that each tag names the version's digest. So a Dockerfile change ships only with a new `SQLX_VERSION`. `test_migration_image.py` gains a test that the pinned version tag still names the pinned digest, and that `stable` names it too, so the template cannot fall behind a newer publish unnoticed.
- A project on 0.25 needs no change. To pick up the new brief wording, take the new `project-testing` line in `AGENTS.md` § Working rules, and the last sentences of § Review passes and § Escalation, from the template.

## 0.25.0

- The migration image is now published, and `ctl` no longer names or builds it. `ghcr.io/sidhanthapoddar99/psg-sqlx-migrate:0.9.1` (PSG: Project Setup Guide) is public, for linux/amd64 and linux/arm64: `sqlx-cli` 0.9.1 alone, 11.4 MB, a 3.2 MB download. The template's `migrate` service names it by digest, `0.9.1@sha256:9c3147e5…`, so the compose file alone decides what runs and a later publish of the tag changes no project. Compose downloads it once per machine, when it is missing; `compose run` keeps that download on stderr, so `ctl db migrate check` reads a clean report.
- The Dockerfile moved out of the template to `images/psg-sqlx-migrate/` in the plugin folder. `.github/workflows/psg-sqlx-migrate.yml` builds it on native amd64 and arm64 runners when that folder changes on `main`, and tags the pair with the Dockerfile's `ARG SQLX_VERSION`. A project no longer carries `apps/database/postgres/Dockerfile` or its `.dockerignore`.
- Removed from `ctl`: `migrate_image_resolve`, `migrate_image_ensure` and `migrate_image_needed` in `_images.sh`, the migrate routing in `dc_build`, the image step in `_compose_start.sh`, the `MIGRATE_IMAGE` name and the shared-image case of the `pull_policy` rule. `_lib.sh` and `_compose_start.sh` are back to their 0.23 text. What stays: `MIGRATE_USER` (the container runs as the caller, or 65532 under root), the read-only mount, `ctl db migrate check`, and the deploy guard on migration files. `ctl check` now prints the user the migrate container runs as, in place of the image name.
- To move to a newer `sqlx-cli`: change `ARG SQLX_VERSION` in the image's Dockerfile, prove the build with `CTL_TEST_MIGRATION_IMAGE` (the docstring of `tests/ctl/test_migration_image.py` gives the two commands), merge it so the workflow publishes, then replace the `image:` line with the new tag and digest.
- A project on 0.24: delete `apps/database/postgres/Dockerfile` and `.dockerignore`, take the template's `scripts/common/`, `scripts/db/migrate.sh`, `scripts/test/_test-database.sh`, `scripts/config/check.sh` and the `migrate` service, then remove the old image with `docker image rm sqlx-migrate:<version>-<hash>`.
- Tests: `test_migration_image.py` runs the published image the compose file names, or `CTL_TEST_MIGRATION_IMAGE`, and also proves the `sqlx-cli` version and both platforms. `test_compose.py` checks that the pinned tag is the Dockerfile's version. The image-naming tests in `test_image_tag.py` are now one test for `MIGRATE_USER`.

## 0.24.1

- The bootstrap moved out of `SKILL.md` into its own page, `references/00_bootstrapping.md`: the two batches of questions, the confirmation, the ten steps and the delete table. A repo is bootstrapped once, so every other use of the skill no longer loads those 1,500 words; `SKILL.md` drops from about 4,000 words to 2,500 and keeps a pointer. `08_ctl.md` now points at the delete table there.
- `additional-template/` is gone. Its three add-ons were small and almost unused, so each now lives in the page that owns its topic: git hooks, with the `lefthook.yml` to copy, in `10b_static-checks.md` § Git hooks; the browser suite in `10c_dynamic-tests.md` § The browser suite; `memory/` as its row in `01_layout.md`. They stay optional, added on the user's word. The template's `AGENTS.md` row is now "Optional pieces added".
- The marketplace's `Documentation/` folder is now `documentation/`, with every link updated.

## 0.24.0

- Migrations run with SQLx's command-line tool, `sqlx-cli` 0.9.1, instead of Flyway. They still run the same way: a one-shot Docker container, the `migrate` service, applies the pending files once PostgreSQL is healthy, before any app starts, on `ctl up` and on every `ctl dev`. `ctl db migrate up|new|status|check` keep their names. The image holds only `sqlx`, so Go and Python projects run it as Rust ones do.
- `apps/database/postgres/Dockerfile` compiles `sqlx-cli` 0.9.1 (`ARG SQLX_VERSION`) with `cargo install --locked --no-default-features --features postgres,rustls` on `rust:1.100-alpine`, which links it statically against musl, and copies the one program into an empty `scratch` image, where it runs as user `65532`. The image has no shell, no package manager and no certificate files, because rustls compiles its root certificates in. It is 11.4 MB, where Flyway's was 2.06 GB. `ctl` builds it on the machine that runs it, the first time a verb needs it: that build, the 337 MiB Rust image download included, took 62 s on an 8-CPU Docker Desktop VM, and no verb builds it again. The Alpine build image was chosen for its static build, not its size: `rust:1.100.0-slim-trixie` is about the same download (314 MiB). It is built without `sqlx.toml` support, so no file can change how migrations resolve or which table holds their history. `flyway.conf` is gone. The versions are the current releases when the template was last updated, not a requirement: `SKILL.md` principle 9 and `04_stack.md` tell an agent that copies or updates the template to move them to the current stable release without asking. The Rust image names its minor line, `1.100`; `SQLX_VERSION` stays exact, because `ctl db migrate check` reads that tool's output.
- One migration image per machine. The image holds no migration: every run mounts the checkout's `apps/database/postgres/migrations/` read-only, through a bind mount that fails on a missing folder instead of creating an empty one. `ctl` names the image from its Dockerfile, `sqlx-migrate:<SQLX_VERSION>-<first 12 hex digits of the file's SHA-256>` (`MIGRATE_IMAGE`, set by `migrate_image_resolve` in `scripts/common/_images.sh`), not from `REGISTRY` and `TAG`. So every project and worktree on a machine with the same Dockerfile runs one image, a new migration needs no build, and a project that changes its Dockerfile gets its own image instead of replacing the one other projects run. A `.dockerignore` keeps the build context to the Dockerfile, so an image with the name is that file's build. So `ctl` builds it itself, with `docker build` and only when no image has the name (`migrate_image_ensure`), and compose's `migrate` service has no `build:`: a build through compose stamped the image with the building project's labels and a fresh provenance record, so each project's build gave the shared name a new image ID, and a build argument could have changed what it held. To rebuild on purpose, `docker image rm` it. The image carries the label `ctl.shared=true`; deploy image retention lists only services with `build:`, so it never touches it. The container runs as the user running `ctl` (`MIGRATE_USER`), so a strict umask on a server cannot hide the files from it; as `65532` when `ctl` runs as root. Sourcing `_lib.sh` sets both variables, so every compose call has them, and clears a value a parent `ctl` exported. A Dockerfile without `ARG SQLX_VERSION`, such as a project that kept Flyway, names no shared image and its compose file names its own; an `ARG SQLX_VERSION` line without a version stops `require_env`. `ctl check` names the image and its user. Raw `docker compose` stops with "ctl names it from ARG SQLX_VERSION". Measured with the real `ctl` in two template copies, and in `test_migration_image.py`: a second project's `ctl db migrate up` took 1.3 s, built nothing, and left the image ID unchanged. A worktree slot keeps `TAG=dev-slot-<n>` for its app images; the migration image no longer needs it. A server that ran Flyway keeps its old `<product>/migrate:<tag>` images, about 2 GB each, because retention no longer lists that name: remove them with `docker image rm` after the switch.
- A deploy refuses checkout files that are not the deployed commit's. The migrate one-shot applies the checkout's files, not files kept in an image, so a pinned older tag under a newer checkout would apply the newer migrations beside the older apps. `deploy_guard` now refuses every deploy, a rollback included, when a file under `MIGRATION_PATHS` differs from the deployed commit's or is untracked, or the migrations folder holds a file git ignores, names the files, and activates nothing. `ctl check` also fails on a `.sql` file in the migrations folder that git ignores, because SQLx would apply it on that machine and it would never reach git. A local build (`TAG=dev`) still runs the checkout's own files, uncommitted ones included.
- Migration files are named `<version>_<description>.sql`: `V1__extensions.sql` is now `1_extensions.sql`, and `ctl db migrate new` writes `<UTC timestamp>_<description>.sql`. SQLx records each version with a SHA-384 of its file's bytes in `_sqlx_migrations`, runs each file and its history row in one transaction, and refuses a database whose applied file changed or is missing. A file whose first line is `-- no-transaction` runs without one, for `CREATE INDEX CONCURRENTLY`; SQLx records it only after it succeeds, so a failed one runs again from the top and must be safe to re-run. The checksum covers line endings, where Flyway's ignored them, so `migrations/.gitattributes` keeps the files LF on every checkout.
- `ctl db migrate check` runs `sqlx migrate run --dry-run`, which applies no migration, and fails on a changed or missing applied migration, on any pending file, and on a folder with no file, before Docker. `sqlx` prints its errors on stdout, which `check` captures, so a failed run prints the captured report back above `ctl`'s own line and keeps the runner's exit code. `check` also fails on any line of the dry run's report that is neither empty nor a `Can apply` line, so a later `sqlx` that words its report differently fails the check instead of reading as current. `sqlx migrate info`, which `status` runs, exits 0 even on a changed file, so `check` does not use it. `status` lists each file as installed or pending.
- `ctl check` carries three rules that Flyway enforced at run time: every file is named `<version>_<description>.sql` in lower case, digits and `_`; no two files share a version, leading zeros included; and a file the default branch does not have sorts after every file on the default branch's tip. SQLx applies a pending file whatever its version, so the last rule stands in for Flyway's `outOfOrder=false`: an older-numbered file merged late would otherwise run late on one database and in order on another. The rule against changing or deleting a file on the default branch stays, with one allowed deletion: `V<n>__<name>.sql` renamed to `<n>_<name>.sql` with the same bytes, so a project's own switch from Flyway passes its gate. The order rule's message says that a dev database which already applied the old version must have it removed by hand.
- The migrate service and the test database read `DATABASE_URL`, built like the apps' URLs, in place of `FLYWAY_URL`, `FLYWAY_USER` and `FLYWAY_PASSWORD`. The `+env_override` modifier re-points `migrate` at `DATABASE_URL` too, as it does `api` and `engine`, so a managed Postgres gets its migrations. The test database flow is unchanged otherwise: one `test_template` per server, migrated by the shared image with the checkout's migrations mounted read-only, which joins the server's network. Measured on Docker Desktop with 8 CPUs, the sample migrations on 8 servers: 0.4–0.5 s at once and 1.7 s one after another with SQLx, 9.4 s and 23 s with Flyway; one server 0.2 s and 3 s. `10d_test-speed-and-resources.md` gives the new numbers and marks the example suite's worker timings as measured with Flyway.
- Existing projects: the template ships no Flyway-to-SQLx handover, and a project may keep Flyway, recorded in its brief's schema owner row. A project that switches does it once per database, by hand: rename each `V<version>__<name>.sql` to `<version>_<name>.sql` with its contents unchanged, and give each version Flyway applied its row in `_sqlx_migrations`, with SQLx's checksum of the file, before the first `sqlx migrate run`, or SQLx applies every file again. `ctl db migrate status` creates an empty `_sqlx_migrations` on its first run, so a handover must accept an empty table; `check` creates it too. A project that keeps Flyway keeps its Flyway runner, `migrate.sh` and the Flyway form of the `ctl check` migrations rule, because this template's rule refuses a `V…` file name.
- Guide pages: `06_backend.md` § Migrations is rewritten for SQLx, says plainly that migrations run in a one-shot Docker container, and names what SQLx does not check. `08_ctl.md` (the `db migrate` row and the `ctl check` migrations rule), `08a_ctl_docker.md`, `09_production.md` (the shared image and the deploy guard), `10c_dynamic-tests.md`, `13_worktree.md` (why a slot keeps its own tag), `10d_test-speed-and-resources.md`, `11_conventions.md`, `14_development-sign-in.md`, the template's `AGENTS.md`, `apps/database/README.md`, `.env.template`, the plugin README, `ctl --help` and `additional-template/memory/rules.md` say the same. `_test-settings.sh` no longer counts a migration JVM in the worker memory budget, so `template-core.sha256` changes.
- Tests: the new `test_migration_image.py` builds the template's Dockerfile through `ctl`'s own `migrate_image_ensure`, under the name `ctl` gives it, and runs it against a real PostgreSQL: the three dry-run outputs `ctl db migrate check` reads, a changed and a missing applied file, failure rollback, `-- no-transaction` with `CREATE INDEX CONCURRENTLY`, a refused Flyway name, an unmounted folder, an unreadable file (on a Docker volume, because Docker Desktop shares host files readable whatever their mode), TLS against `postgres:19-alpine`, and the image's shape: no shell, user `65532`, under 50 MB. Its 13 tests take about 30 s once the image exists, and it is skipped without Docker. It also proves that a second project's build leaves the image ID unchanged, and that the caller's own user reads a folder the image's default user cannot. `CTL_TEST_MIGRATION_DIR` points it at a project's own `apps/database/postgres`. `test_image_tag.py` checks the image name, shared across checkouts and new for a changed Dockerfile, a kept Flyway Dockerfile, a version line without a version, the container's user, a stale exported name, and that a build makes the image only when it is missing and never through compose; `test_compose.py` the rendered service, its label and read-only mount; `test_deploy.py` the deploy guard, an ignored migration file included, and that retention skips the shared image; `test_config.py` the ignored-file rule; `test_admin_runtime.py` that `check` fails on an unrecognised line. `test_config.py` checks the naming, the shared version and the order rules, a file merged on the default branch after the work branch began included, and the Flyway rename, accepted with the same bytes and refused with an edit. `test_admin_runtime.py` checks the SQLx subcommand each `ctl db migrate` command runs, that `check` passes a current database, fails on a pending file and names it, and refuses an empty folder before Docker. `test-database.test.ts`, `test_dev_auth.py`, `test_dev_data_core.py`, `test_deploy.py` and the gate fixtures use the new names, command and `DATABASE_URL`.

## 0.23.1

- A fresh copy of the template passes its own full gate. Before this release, a copy with every `<version>` resolved, set up with `ctl setup`, stopped `WORKTREE_ONLY=0 ctl gate --all` at the lint rung. Now `ctl check` and every rung (lint, typecheck, test and check) are green on all 8 targets. The fixes follow.
- The example API passes ruff. It had 27 errors: 16 long lines in its shape comments, 8 statements joined by semicolons and 2 long lines in `manager.py`, and a `main` of complexity 11. The code changed, not the rules: the comments wrap at 100, each statement has its own line, and `main` hands each command group to its own dispatcher, `run_ops` or `run_settings`. `manager.py` is also `ruff format` clean.
- Each frontend declares `oxlint` as a dev dependency. Its `lint` script runs `oxlint src`, but no app installed it, so lint died with `oxlint: command not found`. The Python app already pins its gate tools in its dev group in the same way.
- Each `.oxlintrc.json` turns off `unicorn/no-empty-file`. The template's frontends ship shape files whose only line is a comment naming what the file will hold, and that rule counts a comment-only file as empty, so a fresh copy failed lint 64 times. This is a deliberate difference from oxlint's defaults, and `10b_static-checks.md` records it. ruff has no such rule, so the backend's shape files already passed.
- The Rust engine's `crates/api/src/main.rs` has `fn main() {}` until its composition is written. It held only a comment, so clippy, `cargo check` and `cargo test` could not build the binary.
- A new clone runs `mise trust` once. mise reads no `.mise.toml` with an `[env]` block until the file is trusted, and the template's block puts the repo root on `PATH`, so the first `ctl` step on a fresh copy failed with `mise activation failed`. Bootstrap step 7 in `SKILL.md`, the adopt steps in `08_ctl.md` and the template README now start with it, and both mise errors in `_tools.sh` name it. The trust covers the repo's worktree slots, which a test on a fresh copy confirmed. `ctl` does not trust the file itself, because trusting a config is the person's security decision.
- The controllers test was wrong, not the controller code. Its fixture controller left its `ready` marker behind after a stop, so the next start's probe passed before the new controller had written `started`. The test failed 8 of 25 runs. The fixture controller now removes the marker on TERM, as a real controller's port closes. `08_ctl.md` says a controller's probe must fail once the controller is gone.
- The rust-watch test was wrong, not the watcher. Where `watchexec` is only a mise shim with no version chosen for the test's temp folder, the watcher exits at once. The test never read the watcher's output, so it waited 5 s and reported a timeout. It now checks `watchexec` by name from the fixture folder, and stops waiting when the watcher exits, printing its error. The marketplace root has a `.mise.toml` that pins `watchexec`, so `mise install` there gives a checkout that passes the suite, and `tests/ctl/README.md` says so. `rust-watch.ts` is unchanged: `ctl dev` already checks `watchexec` with `require_tools` before it starts the watcher.

## 0.23.0

- A pytest suite with many database tests runs on workers. Mark its row in `scripts/gate/_targets.sh` with `db workers`, and `ctl test` runs it with `-n <TEST_DB_WORKERS> --dist loadfile --max-worker-restart 0`. Whole files go to one worker, so a module's fixtures stay in one process, and a crashed worker fails the run instead of being replaced, because a replacement would hide the crash. The example API's row carries it. A row without `workers` runs serially, exactly as before. `ctl test` stops before Docker on `workers` in a row that is not a pytest `db` suite. One project's API suite ran serially in about 10 minutes, and its parallel workers run 1,445 tests in about 108 s on 8.
- New optional TESTING setting `TEST_DB_WORKERS`, 1 to 64, in `.env.template`. 1 runs the suite as a plain serial `pytest`, to debug one test. Empty gives one worker per 2 cores, at most one per GB of the memory budget and at most 8, because each worker is a pytest process plus a PostgreSQL server, and past 8 only a very large suite repays another server and migration. It is 1 when `TEST_DATABASE_URL` is set, because workers that share one database share its rows, and a value above 1 with `TEST_DATABASE_URL` stops the run by name. It has no flag. As with the other TESTING keys, the shell wins over `.env`, `.env` wins over the default, and the value is exported so a nested run agrees. A project that never marks a row `db workers` sees no change.
- Above one worker, each worker gets a PostgreSQL server of its own. Docker Desktop forwards a published port through its VM, which has 10,536 source ports per container address, and a closed connection holds its port for 60 s, so one server takes about 175 new connections a second. One project's 8 workers on one server opened about 420 a second and lost connections after about 25 s, as `server closed the connection unexpectedly` in psycopg and `unexpected response from SSLRequest` in sqlx. A run of that project found it. The servers start at once, and `TEST_DATABASE_URLS` lists the suite's copy on each in worker order. The suite's `DATABASE_URL`, `TEST_DATABASE_URL` and `POSTGRES_DB` name `test_worker_database_not_set`, which no server has, until the worker plugin points them at the worker's own database. A suite marked `db workers` without the plugin, or code that reads a setting when a conftest is imported, then fails on connect instead of sharing one database. A plain `db` suite in the same run gets its copy on the first server. The run removes every server in one `docker rm -f`, pass or fail, and the folder of server logs with them. All servers share the run's one password and listen only on `127.0.0.1`, and no password reaches the output.
- Flyway migrates every server at once, each into its own log, and a failed migration or copy prints that server's log whole, under the server's number. Measured with 8 servers on a 32-core Docker Desktop host: one Flyway after another 20.5 s, all at once 5.7 s, Flyway once then `pg_dump | pg_restore` to the rest 3.0 s. Parallel Flyway won over the dump because every server then gets the production migrations, and a dump of one database carries no roles, no grants to roles a migration created and no database settings. One after another was rejected as four times slower.
- Each worker also gets a database of its own. The example API's `tests/worker_database.py` creates a copy of `TEST_DATABASE_TEMPLATE` for worker `gw<n>` on server `n` before the worker starts, and drops it when the worker ends, after a crash or a SIGTERM too. Any other worker name, a worker past the end of the list, or a worker that got no database fails by name. One project maps a worker to a server by modulo; that was rejected, because a worker past the list would then share a server silently. `tests/owned_database.py` is the safe cleanup, after that project's: the name must match `test_gw<n>_<32 hex>`, the database must still carry the OID and the marker comment it got at creation, a name that already exists is never adopted, and a refusal fails the run and leaves the database where it is. `tests/conftest.py` gives each test a connection inside a transaction it rolls back. A failed connect, there or in the cleanup, fails with a message alone, because a traceback prints the arguments of asyncpg's frames, and those hold the password.
- The example API gains real code to test: `app/users/repository.py` creates and reads accounts, and eight database tests cover it, the reserved development user's checks and the worker database itself. Its `pyproject.toml` adds `pytest-xdist`, `asyncio_mode = "auto"`, and a mypy override for asyncpg, which ships no types. The xdist flags stay out of `addopts`, so a plain `uv run pytest` is serial.
- Cost, on the same host: the example's 89 tests take 5.2 s serially, 7.9 s on 4 workers and 10.8 s on 8, so each worker past the first adds about 0.7 s of setup that a small suite does not win back. A server held 75 to 125 MiB under the example suite, 600 to 860 MiB for all 8 across runs, and 200 to 260 MiB under one project's load. `10d_test-speed-and-resources.md` § Database test workers says when to raise or lower the count. Setting `TEST_DB_WORKERS=1` is the answer for a small suite.
- Rejected besides: a default of 1, because a project should have parallel database tests from day one; a `ctl gate` flag, because the TESTING keys already reach every run; a password per server, because the servers are throwaway and loopback-only; a cap from the number of test files, because files differ too much in cost to count.
- `ctl test` prints `· N db test workers (where N came from)` only above one worker, so a serial run reads as before. The gate's out-of-memory hint names `TEST_DB_WORKERS` too, because the pytest workers run inside the lid.
- `_targets.sh` has `gate_target_marked <name> <word>`, and `gate_target_needs_db` uses it. `_test-database.sh` takes a server count in `test_database_start` and `test_database_for`. `10c_dynamic-tests.md`, `10d_test-speed-and-resources.md`, `02_env.md`, `08_ctl.md`, the template brief and the example API's README say the same.
- Tests: `test-database.test.ts` checks one server per worker, each migrated, distinct URLs, no password in the output, one removal of every server, the serial path unchanged at `TEST_DB_WORKERS=1`, a failed migration, copy or start on one server, a caller's `TEST_DATABASE_URL`, and `workers` on a wrong row. `test-settings.test.ts` checks the default, the bad values and the precedence. `test_worker_database.py` runs the three example files against a fake asyncpg, a failed connect with no password in its message or its traceback included, and runs two real pytest-xdist sessions, a crashed worker and a SIGTERM, which skip by name without pytest-xdist.

## 0.22.4

- The plugin no longer ships Python bytecode caches. The 43 `__pycache__/*.pyc` files under `tests/ctl/` came from local pytest runs and are removed, and the marketplace `.gitignore` now ignores `__pycache__/` and `*.pyc`, so a test run cannot add them again.

## 0.22.3

- The worktree round in `13_worktree.md` starts with `git pull --ff-only` in the main tree, because `ctl worktree create` starts a new branch from the main tree's HEAD, and it pushes after `ctl merge` when the person asks, because `ctl merge` never pushes. It also says a freed slot's only free mark is having no branch checked out, so a placeholder branch parked in a slot makes the pool count it as taken. One project's slots showed both.
- `template/AGENTS.md` says the same in its worktree and merge rules.

## 0.22.2

- `ctl up status` names the newest run when two runs start in the same second. A transcript's name starts with the UTC second, and status takes the last name. Two runs in one second with different tags, such as a deploy and a rollback refused right after it, used to sort by tag, so status could name the older run. `transcript_open` now waits for the next second while any transcript holds the current one, whatever its tag. It holds `LOGS_DIR/run/transcript.lock` for the check and the create, because a `--background` run opens its transcript before it holds the run's record. One project's port found it.
- `storage_dir_writable` in `_paths.sh` ends for a missing relative name with no slash. Its walk up to the nearest existing folder never ended there. ctl passes only absolute paths, so no command reached it, but the loop no longer depends on that. One project's port added the same guard.
- `test_transcript.py` covers both. `08_ctl.md` § Deploy transcripts says the names sort in start order.

## 0.22.1

- A deploy's terminal output keeps its start when stdout goes to a file. The transcript copy used to write the terminal copy through `tee -a /dev/fd/<n>`, which opens the file a second time with its own write position. With stdout redirected to a file not opened for append, such as `ctl up … > deploy.out`, the result line and the `-a` log stream then landed over the start of that file. A socket cannot be reopened at all. `transcript_copy` in `_transcript.sh` now writes the terminal copy through the handle it inherits, and only the pipe to the colour filter is reopened. The Agents repo found it.
- `test_transcript.py` gains two tests with stdout in a plain file: one checks that the capture keeps its plan and ends with `result: ok`, and one that the `-a` log stream comes after the transcript's lines.

## 0.22.0

- Every deploy writes a transcript. A deploy is a `ctl up` whose `TAG` is set and that `image_tag_local` does not call local. It writes its whole output, stdout and stderr, to `LOGS_DIR/deploy/<YYYYmmdd-HHMMSS>-<tag>.log`, with the UTC start and the resolved tag. No flag turns it on. It starts once the plan is settled, so `--dry-run` and `--list` write nothing, and it runs to the end: build, activation, readiness, retention and any error. An EXIT trap writes the last line, `result: ok` or `result: failed (exit N)`. The terminal still shows the output with its colours, the transcript gets it without colour codes, and stderr stays stderr. With `-a`, the container log stream after startup goes to the terminal only. A local run writes no transcript. Server deploys used to run as `nohup ./ctl up … > ~/<name>.log 2>&1 &`, which kept no result and no record.
- `ctl up … -y --background` runs the same line detached from the terminal, in its own session with stdin from `/dev/null`, and returns at once with the transcript's path and `ctl up status -f`. It always writes a transcript, even for a local tag. It needs `-y`, implies `--nqa`, and refuses `-a`, `--dry-run`, `--list` and `set-preset`.
- `ctl up status [-f]` reads the newest transcript. It prints the file, the tag, the start, `DATA_DIR/deployed-commit`, the state and the last lines. The state is running, succeeded, failed (exit N), or interrupted, which means no result line and no process left. It exits 0 when the run succeeded or still runs, and 1 otherwise. `-f` follows a running run to its end and exits with its result.
- Only one deploy runs at a time. A deploy or a background run holds the process record `LOGS_DIR/run/up.process`, through the `_process.sh` helpers, so a second one refuses, and `ctl db restore` and `ctl dev db stop` wait for it. `process_claim` records a foreground shell; `process_stale` is the one test of a record whose process ended, and `process_start` uses it too, so a live claim is never removed. `process_start` writes to `PROCESS_LOG` when that is set.
- A deploy stops before the plan when the current user cannot write `LOGS_DIR/deploy`, `LOGS_DIR/run` or `DATA_DIR`, naming the folder and the `chown` that fixes it. On hs-nuc a root-owned `DATA_DIR` and `LOGS_DIR` went unnoticed until the deploy reached its record write, after the build.
- `ctl check` has a new storage rule: with `.env`, the `DATA_DIR`, `LOGS_DIR` and `BACKUP_DIR` folders exist and the current user can write each. A failure names the `chown`. `storage_dir_writable` in `_paths.sh` is the one check, for `ctl check` and the deploy.
- The new code lives in `scripts/common/_transcript.sh`, which `up.sh` sources. `_compose_start.sh` sends the `-a` log stream to the terminal only. `ctl --help` lists the two new forms.
- `08_ctl.md` gains § Deploy transcripts and the two verbs. `09_production.md` § The deploy runs `ctl up preset public -y --background` over SSH and checks it with `ctl up status`. It says where transcripts live and that the deploy user must own the storage folders, which `ctl check` proves; § The host and the checklist say the same. `01_layout.md` and `02_env.md` list `deploy/` under `LOGS_DIR`.
- `test_transcript.py` covers each rule. The `test_config.py` check fixtures now create the storage folders, as `ctl setup env` does, and the `test_deploy.py` repository ignores `logs/`, as the template does.

## 0.21.1

- Image retention counts and removes only deploy tags. A local tag (`dev`, `dev-<name>`, `latest`) is neither counted nor removed, so a deploy on a machine with worktree slots no longer deletes the slots' images. One shared rule, `image_tag_local` in `_images.sh`, decides a local build for both the rollback guard and retention. A pinned `TAG=latest` is now a local build too.
- `ctl db migrate up` checks that the tag allows a build before it moves the deploy record. A refused build used to move the record even though nothing migrated.
- The deploy record follows the data. `ctl db backup` copies `DATA_DIR/deployed-commit` into the backup. `ctl db restore` puts it back, so the commit the backup's data matches may deploy again. Before this, a restore followed by a deploy of that commit was refused as a rollback. A backup without a record leaves the current record, so only a deploy at or ahead of it may start. A backup record that holds no commit stops the restore before any engine changes. `deploy_commit_valid` is the one check of a record's text.

## 0.21.0

- Rollbacks are off by default, and never cross a migration. `.env.template` gains `ROLLBACK=off` in the Images group. `off`, also what an unset or empty value means, refuses every rollback. `on` allows one only when no file under `MIGRATION_PATHS` differs between the two commits. `MIGRATION_PATHS` is an `[ADAPT]` knob in `_lib.sh`, `apps/database` by default. Any other value is an error, and `ctl check` names it.
- A deploy is a `ctl up` with `TAG=auto` or a pinned tag. Each deployment keeps a record, `DATA_DIR/deployed-commit`, with the full commit of the last deploy that reached activation. `ctl` writes it just before activation, not after readiness, because the migrate one-shot may change the data even when a later service fails. A deploy whose commit is not ahead of the record is a rollback, and the guard runs before anything starts, with or without `--no-build`. A pinned tag that names no commit is refused, and so is a record whose commit the checkout lacks; the message names the record file. `ctl db migrate up` passes the same guard and writes the same record. `dev`, `dev-<name>` (a slot's `dev-slot-<n>`), `none` and an unset `TAG` are local builds: no guard, no record.
- After a deploy is ready, `ctl` keeps the 2 newest tags of each image it builds, by creation time, and removes the rest with `docker image rm`. `IMAGE_KEEP` is the `[ADAPT]` knob. It never removes an image a container uses, never lists a repository it does not build, and turns a docker error into a warning, never a failed deploy. The output names what it removed.
- Images are built from source on the server and never pulled. Every built service in `compose.base.yaml` says `pull_policy: never`, so a missing image is an error, never a download from `REGISTRY`; third-party images keep compose's default. `ctl check` fails a built service without it.
- `09_production.md` § The deploy says the server builds every image from a full clone, with no registry. It adds recovery forward and the retention step, and its checklist drops the rollback line. The `.env.template` notes for `REGISTRY` and `TAG` say the same, and the `REGISTRY` placeholder is `<product>` instead of `ghcr.io/<org>`, because no registry is involved. `08_ctl.md` and `02_env.md` no longer describe a host that runs prebuilt images, and § Multi-stack no longer pushes images between repos.
- The image tag functions and the new deploy steps live in a new shared helper, `scripts/common/_images.sh`, which `_lib.sh` sources, so `_lib.sh` stays under the 500 lines `ctl check` warns at. The two new knobs stay in `_lib.sh` with the others.
- `test_deploy.py` covers each rule; the shim in `test_up_lifecycle.py` answers `docker image` and `docker ps` calls.

## 0.20.1

- `scripts/db/migrate.sh` stops when its migrate image build is refused, such as a `TAG=auto` build from a checkout with uncommitted changes. `ctl db migrate check` runs that build inside `$(…)`, where bash does not apply `set -e`, so the refusal used to fall through to `docker compose run`, which builds a missing image by itself.

## 0.20.0

- `TAG` takes four forms, and `ctl` resolves it once per run, in `_lib.sh`, for every compose call: `dev` for local builds, `auto` for the checkout's commit (`git rev-parse --short=8 HEAD`), `none` for images called `latest`, and any other valid Docker tag used as written. `.env.template` keeps `TAG=dev` and lists the four forms beside it. `09_production.md` § The deploy recommends `auto` for production, because a tag typed by hand gets forgotten: the build then reuses the last deploy's name, and the previous images lose theirs, so no rollback image is left.
- A build with `TAG=auto` from a checkout with uncommitted changes, tracked or untracked and not ignored, is refused, because its images would carry a commit's name without matching it. `ctl up`, `ctl build`, `ctl db migrate` and the test database build through one check; `--no-build` starts the images that exist without it. `auto` outside a git checkout, and a tag Docker would refuse, stop every verb with the fix named. `ctl check` checks `TAG` too.
- A value set in the shell still wins over `.env`, so `TAG=<old commit> ctl up preset public --no-build` rolls back. A nested `ctl` resolves `auto` again at its own commit. An unset `TAG` is left alone, for a repo whose compose files name no tag.
- The `ctl up` plan prints the tag, such as `tag  auto → f5744bff`, and its reproduce lines start with `TAG=<commit>` when `ctl` resolved one.
- A slot's `.env` gets `TAG=dev-slot-<n>` whatever the main tree's `TAG` is, so a slot never takes a production name.
- `test_image_tag.py` covers each form and each refusal; `worktree.test.ts` covers a slot made from an `auto` or a pinned main tree.

## 0.19.0

- The main-tree guard is on by default. `ctl dev`, `test`, `gate` and `build` refuse in the main checkout and point at `ctl worktree create`, because the main tree's build folders fall behind while work happens in slots: in one project, one gate there took 836 s, where a warm slot's took 340 s, and Cargo recompiled third-party crates. `.env.template` ships `WORKTREE_ONLY=1`, and an empty value or a missing key means on too. `0` turns it off.
- Two checkouts with no slot run with `WORKTREE_ONLY=0`: CI (`10b_static-checks.md`) and a bootstrap's first gate on the uncommitted copy (`SKILL.md`, step 8). `ctl merge` needs nothing, because it runs its gate in the branch's slot.
- `13_worktree.md` § The main-tree guard gives the reasons and the exceptions. The gate test fixture, a main checkout with no slots as a CI clone is, runs with the guard off; `worktree-safety.test.ts` tests it on, off, empty and in the shell.

## 0.18.0

- `ctl worktree` makes no name links. Git's worktree list is the one record of which slot holds which branch, so `.worktrees/<branch> -> slot-<n>` only repeated it, and two records of one fact could disagree. `create <branch>` prints the slot's path, `.worktrees/slot-<n>`; `remove <branch>` finds the slot through git; `list` shows each slot's branch. The state rule shrinks to one line: every `slot-<n>` folder is a worktree git lists. A branch may now start with `slot-`, and a name no longer has to fit beside other links.
- `create`, `remove` and `trim` delete a name link an older `ctl` made, and the folders it leaves empty; `list` names one. A link that points anywhere else is left alone.
- `13_worktree.md` § The pool's one record replaces § Names are links to slots; the layout, the commands and the template brief follow. `CTL_ROOT` stays the physical path, for a checkout a person reaches through a symlink of their own.

## 0.17.0

- `ctl test` runs every suite marked `db` against a throwaway PostgreSQL of its own, never the dev data core (`scripts/test/_test-database.sh`). The server runs the compose postgres image on tmpfs with `fsync=off`, on a loopback port Docker picks. The run migrates `test_template` once with the project's migration image, and each `db` suite gets its own copy through `CREATE DATABASE … TEMPLATE`, read from `DATABASE_URL`, `TEST_DATABASE_URL` and the `POSTGRES_*` parts. A caller's `TEST_DATABASE_URL`, such as a CI service, is used as it is. The run removes its server when it ends, and the next run removes a server whose run was killed. `need_core` and its data-core start are gone.
- `10c_dynamic-tests.md` states the test-database rules and their reasons: a throwaway server, never a database a person uses; production's image; one migration per run and one copy per suite; a clean database per test by copy or by rollback; the CI override; cleanup; Flyway on the server's own network, because Docker Desktop does not forward a port Docker picked to the host network. Measured on one project: its 25 test schemas migrated in 65.5 s on the dev core and in 17.1 s on a tmpfs server.
- `10c_dynamic-tests.md`: a test of `ctl` starts its fixture from an empty environment, or drops every key the gate exports, because a gate setting leaked into one project's fixtures and turned off the checks they tested.
- `tests/ctl/test-database.test.ts` covers the new path; the data-core tests no longer cover `ctl test`.

## 0.16.1

- `ctl gate`'s tree key copies the index with its timestamps. A plain copy hid a same-size edit made in the second of the last commit, so a run could skip its receipt, or record one for a tree it did not check. A test reproduces the case.
- A gate inside `ctl merge` (`CTL_MERGE=1`) records a `merge-` receipt, and only such a receipt covers a merge run. An ordinary green run on the same tree used to cover it, so the merge skipped the checks' merge-time rules. A merge receipt still covers an ordinary run.
- The release-profile rule is narrowed: a rung builds the release profile only for a test that must run the shipped bytes, keyed by its inputs so a rerun reuses it; every other rung builds the dev profile. 0.16.0 said no rung builds it.
- `10c_dynamic-tests.md` starts the data core only after a test run's settings and tools pass, and starts none when `DATA_SVCS` is empty, as in a ctl test fixture. One project started it first, so a bad lane setting brought Docker up before it failed.
- `10c_dynamic-tests.md` gives each wait one shared deadline of about a minute, because a gate runs suites beside compiling lanes.

## 0.16.0

- `ctl gate` records each green run in a receipt named by the working tree's git hash, the base tree and the group (`scripts/gate/_receipt.sh`). A run on the same tree and base prints `already green` and runs nothing; `--rerun` runs it again. A run writes its receipt only when the tree did not change while it ran.
- `ctl merge <branch>` lands a branch: in its worktree it merges the default branch in, runs the version step (`scripts/release/versions.sh`, an `[ADAPT]` list of version files) and commits it as `Release: …`, runs `ctl gate --delta <default>` once with `CTL_MERGE=1`, and fast-forwards the main tree. It never pushes. `--minor`, `--major` and `--dry-run`.
- Documentation reaches only the check rung: `AGENTS.md`, `CLAUDE.md` and `README.md` in any folder, `LICENSE`, and other Markdown outside a target's folder.
- The template ships `CLAUDE.md` holding `@AGENTS.md`. `ctl check`'s brief rule needs a plain `CLAUDE.md` with exactly that line beside every `AGENTS.md`, an `AGENTS.md` beside every `CLAUDE.md`, under 200 lines per brief, at most 32 KiB in total, and no `YYYY-MM-DD` date.
- New pages: `15_releases.md` (numbering, `ctl merge`, the version step, packages, the version log) and `16_rust-production.md` (the release profile, `wasm-opt` and a pinned binaryen, parallel image stages, bounded caches, image pruning, measured numbers). `SKILL.md` gains a stage map from prototype to production line, and principle 11.
- The template brief and the pages drop the gate before and after a merge, the rung that can never be removed, and deferrals recorded in the brief; deferrals go in the tracker.
- The template's Rust engine carries the release profile.
- Faster gates, from one project's measured merge. Each green rung records its own receipt, so a run that went red at a later rung reruns from that rung on the same tree. `ctl test` starts a stopped data core before a suite marked `db` in `_targets.sh`, instead of failing minutes in. `ctl merge` names the release only from the version step's own lines. The pages add the rules behind them: no rung builds the release profile, independent packages build in parallel, finished work lands with `ctl merge` alone, and a test sets its own settings instead of reading the checkout's `.env`.
- The version step works part by part. `VERSION_PARTS` lists each versioned part with where its version lives — `package.json`, `pyproject.toml` (`[project]`), `Cargo.toml` (`[package]` or `[workspace.package]`), a `VERSION` file for any language, or a git tag prefix (`tag:apps/cli/v`) for a Go module — and the paths that ship it. A part moves only when the branch changes its own paths; several manifests can carry one version and must agree; `Cargo.lock`, `uv.lock` and `package-lock.json` move with their manifest; a version the step cannot read, such as a dynamic one, stops it by name. `ctl merge --minor[=PART]` and `--major[=PART]` name the part, and `ctl merge` creates a tag part's tag on the landed commit, only after the gate passes. An empty list still sets nothing.
- `ctl check` gains three rules that the brief stated only as text: a warning, never a failure, for each source file over 500 lines in `ctl`, `apps/` or `scripts/` (generated files, such as `*.gen.*`, do not count, and a `size-cap <path>` exception silences it), and two failures: no code, script or compose file that names a skill page or tracker issue (`doc-pointer <path>` exception), and no edit to a migration already on the default branch. The template's own comments that pointed at skill pages now state their rule instead.
- The template brief states each rule once, points at `ctl --help` instead of copying the verb list, and its security-review placeholder no longer holds a date, which the brief rule would refuse. `wt_default_branch` in `scripts/worktree/_git.sh` is the one place `ctl merge` and `ctl check` learn the default branch.

## 0.15.0

- `ctl setup` and `ctl setup env` merge `.env` with `.env.template` instead of appending missing keys at the end. The result has the template's sections, comments, blank lines and key order, so a new key lands in its section under its comment. Every value `.env` holds is kept byte for byte, and a key `.env` sets where the template shows it commented out takes that line's place. A comment written in `.env` stays with its key. `.env.template.synced`, a copy of the template from the last run, tells a template comment from a local one, so a reworded template comment shows its new text. A key set twice stops the step.
- A key only `.env` has goes to a last section, `# Not in .env.template (kept by ctl setup)`, with its comments. Setup names it and, in a terminal, asks once for the whole list whether to remove the keys; anything but yes keeps them. With no terminal it never asks and never removes. `--remove-unlisted` removes them without asking. Output names keys only, never values.
- The step writes only when the result differs: a temporary file, mode 600, then a rename, after keeping the previous file as `.env.bak`, so a failure leaves `.env` whole. A `.env` that is a link stops the step instead of being replaced.
- `can_ask` and `ask_yes` move from `scripts/dev/_data-core.sh` to `scripts/common/_lib.sh`, because `ctl setup` asks too. `template-core.sha256` changes with it.

## 0.14.0

- `.env.template` gains a RUST section. `CTL_RUST_DEBUG` sets the debug info of the dev and test builds of the repo's own crates. `require_env` and the test settings hand it to Cargo as `CARGO_PROFILE_DEV_DEBUG`, which the test profile inherits, so `ctl dev`, `ctl test` and `ctl gate` all build at that level. A `CARGO_PROFILE_DEV_DEBUG` set in the shell wins, and an empty value leaves `Cargo.toml` to decide. `rust_env_apply` refuses a value Cargo would refuse, naming the key and the values Cargo accepts, and `ctl check` gains the same rule. The key isn't named `CARGO_*`, because `ctl` exports every `.env` key to every process it starts.

## 0.13.1

- Help fits the terminal. `print_help` and `ctl --help` pass through `help_wrap`, which folds each line wider than the window at a space, so a narrow window no longer wraps lines back to column 0. A row's text continues under its own column. A row whose column leaves under 20 columns puts its text on its own lines, and any line indented that deep moves the same way, so a description block stays together. A pipe, or a terminal of unknown width or under 40 columns, gets the text as written. `row` keeps at least two spaces between a term and its text, because that gap marks the column.

## 0.13.0

- Start every bootstrap with `scripts/template.sh copy .`, which copies `template/` whole and never overwrites. `SKILL.md` says how to find the skill folder on each host, lists what each bootstrap answer deletes, compose and gate entries included, and confirms versions before the copy.
- Run `scripts/template.sh verify .` in every mode before an existing `ctl` is extended. A hand-made `ctl` gets an offer to adopt the template (`08_ctl.md` § Adopt an existing repo); an older template copy gets an offer to update its helpers, made only on the user's yes.
- `ctl check` gains a `template core` rule: every helper in `scripts/common/` matches `template-core.sha256` outside its `[ADAPT]` blocks, or `AGENTS.md` records it as an exception. `require_env`'s soft mode is now the `ENV_MISSING` knob.
- `require_tools` names the install step for a missing tool, including a mise shim that cannot run. New convention: a missing tool is installed, never coded around. The `ctl up` plan now requires `jq` instead of falling back to a bare service list.
- Add `ctl worktree create|list|remove|trim`. Every git worktree lives at `.worktrees/<name>`, a link to one of a fixed pool of warm slots that keep their builds, data, logs and `.env` (ports + 100 × the slot number, and its own compose project and image tag). `remove` frees a slot only when its work is clean, idle and merged. The trim deletes Cargo outputs unused for `WORKTREE_TRIM_DAYS`, and skips a slot only while a process `ctl` started or a gate runs there, so a running data core never holds it back. The busy check and `ctl dev db stop` share one process-record check, `process_live_records`, and a gate that waits for its turn keeps its slot busy. `ctl setup` in a slot stops on a new port number instead of adding the main tree's port. `WORKTREE_ONLY=1` makes `ctl dev`, `test`, `gate` and `build` refuse in the main tree. `CTL_ROOT` is the physical path. New page `13_worktree.md`.
- `ctl dev` reuses a running data core and never restarts it, asks before it starts a stopped one, and runs migrations on every launch. Add `ctl dev db [--detach]`, `ctl dev db stop` and `ctl dev stop [--all]`; all stops share `scripts/dev/_stop.sh`. `ctl up` gains `--no-build`, and the `dev` preset selects only the engines. `ctl test e2e` runs as its own compose project, `<name>-e2e`, so it never recreates or removes the dev data core.
- `.env.template` derives `DATA_DIR`, `LOGS_DIR` and `BACKUP_DIR` from `BASE_DIR`. Add `ctl setup env`, which writes `.env`, its generated credentials and the storage folders and installs nothing; `ctl setup` runs the same step first. A key whose template comment names its empty default gets no blank warning. `ctl check` gains a storage rule, and a `..` part in a storage path fails.
- `ctl gate` checks what the uncommitted changes reach, and `check` always runs. `--delta <base>` checks the changes since a branch, a commit or a date-time, `--all` checks everything, and `--dry-run` shows the selection. Every skipped rung and target is named.
- The TESTING section of `.env` (`TEST_CPUS`, `TEST_BUILD_JOBS`, `TEST_MEMORY`) sets the cores, compiler jobs and memory budget of every gate and test run, with defaults from the machine. One gate runs per user at a time, under a kernel lock whose path is the same in every shell. New page `10d_test-speed-and-resources.md`.
- The Rust example keeps line tables only for its own crates and no debug info for dependencies. On a measured workspace this cut the disk written per edit from 15.1 GB to 4.3 GB.
- Add development sign-in. With `AUTH_ENABLED=FALSE`, a local request with no credential acts as a reserved `default` user that `V2__users.sql` and `V3__development_identity.sql` create with a fixed id. Backends refuse `FALSE` off loopback and refuse the reserved user under `TRUE`; Compose always sets `TRUE`. Every frontend dev server binds loopback, because its proxy makes each request it accepts look local. New page `14_development-sign-in.md`.
- The ctl tests link a mise-shimmed `jq` to its real binary, so the suite passes when a test replaces `HOME`.

## 0.12.1

- Require direct copying of the CTL template instead of recreating equivalent implementations.
- Add copy commands, safe adaptation guidance for existing repos, and a review of differences against the template before completion.

## 0.12.0

- Add `ctl clean rust [--dry-run]` to remove local Rust debug builds and managed Rust development logs while preserving release builds, lockfiles, data and shared caches.

## 0.11.2

- Use `AGENTS.md` as the project brief without creating a template `CLAUDE.md`.
- Guide existing projects to migrate unique `CLAUDE.md` instructions before removal, and flag a root `CLAUDE.md` in `ctl check`.

## 0.11.1

- Document reusable internal container ports separately from configurable host development ports.
- Add a commented optional beta API address block and matching web-edge Compose wiring example.

## 0.11.0

- Consolidate database engines and migration jobs into the base Compose config; select development services through the dev preset with loopback database exposure.
- Replace development Nginx with native frontend proxies and rewrites; remove the separate db/dev Compose configs and development-proxy settings.
- Add routing and Compose regressions, including live Vite HTTP, WebSocket and HMR checks.

## 0.10.1

- Configure the Flyway migration directory explicitly and copy SQL files to `/migrations` inside the container, avoiding the default-folder deprecation warning.

## 0.10.0

- Add `ctl stop` and a read-only `--dry-run`: stop owned host groups and frozen servers before project containers, retaining containers and data.
- Verify shutdown, allow graceful watcher cleanup, reject unsafe process ownership, and report incomplete host or Docker shutdown.
- Add shared controller locks and a TypeScript/Watchexec Rust development example.
- Standardize PostgreSQL migrations on containerized Flyway with startup ordering and CTL commands.
- Validate development configuration and synchronize dependencies before startup, sharing the setup helpers.
- Add an optional shared-WASM document-engine example under `references/examples/`.
