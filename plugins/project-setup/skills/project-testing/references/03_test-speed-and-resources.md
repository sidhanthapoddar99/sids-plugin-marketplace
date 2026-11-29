# Test speed and resources — what a gate run checks, and what it may use

This page owns the TESTING settings in `.env`, the database test workers, the gate's modes, the one-run lock and the memory lid, the Rust settings that keep a test build small, and the rules that keep a gate run fast without weakening it. The ladder, the rung contract and what counts as green are in `01_static-checks.md`. Where tests live, and the rules every suite follows, are in `02_dynamic-tests.md`. How a worktree slot keeps its own warm build folders is in `project-setup/references/13_worktree.md`.

A target, on this page, is one app the lint, typecheck and test rungs check: one row of `scripts/gate/_targets.sh`. Every path on this page is relative to the root of a project made from the `project-setup` template. In the plugin, that root is `project-setup/template/`.

## The TESTING settings

The ladder and standalone rungs that compile or run code read four keys from the TESTING section of the root `.env`. One helper, `scripts/common/_test-settings.sh`, reads the keys for every caller, so the gate and the test runner cannot disagree.

| Key | `ctl gate` flag | What it sets | When it is empty |
|---|---|---|---|
| `TEST_CPUS` | `--cpus LIST` | The cores a run may use, as `taskset -c` reads them: `0-7` or `0-3,8-11`. | Every core the shell may use. |
| `TEST_BUILD_JOBS` | `--build-jobs N` | The compiler jobs per Cargo command. Cargo gets the value as `CARGO_BUILD_JOBS`. | One job per core the run may use, at most one per 2 GB of the memory budget, and at least one. |
| `TEST_MEMORY` | `--memory SIZE` | The memory budget of a run: `8G` or `512M`. The gate's memory lid has this size. | 80 % of the memory available when the run starts. |
| `TEST_DB_WORKERS` | — | The pytest workers of each suite marked `db workers`, 1 to 64. 1 runs the suite serially. Above 1, each worker gets a PostgreSQL server of its own. | 1 when `TEST_DATABASE_URL` is set. Else one per 2 cores the run may use, at most one per GiB of the memory budget, at most 8, and at least 1. |

A value comes from the first source that sets it, in this order: the `ctl gate` flag, the shell, the root `.env`, the default. For compiler jobs, a `CARGO_BUILD_JOBS` already set in the shell comes after `--build-jobs` and before `TEST_BUILD_JOBS`. The helper does not read a `CARGO_BUILD_JOBS` line in `.env`, because `.env` names this budget `TEST_BUILD_JOBS`. Only the ladder forms of `ctl gate` take the flags. A rung run by name reads the shell and `.env`. `TEST_DB_WORKERS` has no flag: set it in `.env`, or for one run in the shell, such as `TEST_DB_WORKERS=1 ctl gate test api`.

On a machine shared with other work, set the keys to leave part of it free. For example, a 32-core desktop that keeps 8 cores for the desktop and an editor:

```sh
# .env, TESTING section
TEST_CPUS=0-23
TEST_BUILD_JOBS=24
TEST_MEMORY=64G
```

The rules the helper follows:

- Every key ships empty in `.env.template`. The helper computes each default, because a number written into the template is a second copy that a filled `.env` keeps after the code changes. The template's comments describe each default in words.
- Each default comes from the machine, never from a number that suits one machine, because the same template runs on a small laptop and on a large workstation. One compiler job on a debug build of a large Rust workspace peaks near 1.3 GB. 2 GB a job leaves room for the linker and for the tests in the same lid. So a laptop with 8 cores and 6 GB free gets 2 jobs, where Cargo's own default of 8 jobs would run it out of memory.
- The gate loads the root `.env` before it reads any setting, because a job count read before the file loads is ignored without a word.
- A bad value stops the run before any rung, and the message names the flag or the key it came from, because a guessed value runs a different build than the one configured. A core the machine lacks, or a core named twice, stops the run too, instead of running on fewer cores than the setting says.
- The helper exports each value once it is resolved. So a run inside the gate, such as the test rung's call to `scripts/test/test.sh`, resolves the same values, a flag's included.
- `TEST_CPUS` binds the whole run with `taskset`: every compiler, test and browser it starts. A Docker container a test starts is bound neither by `TEST_CPUS` nor by the memory lid, because the Docker daemon starts it, not the run.
- Compiler jobs and test workers are separate budgets. libtest and `go test` start one test worker per core the run may use, so `TEST_CPUS` bounds them. `TEST_BUILD_JOBS` bounds only the compilers.

Every run prints one line with its cores and its compiler jobs and says where each came from. The ladder also prints the size of its memory lid. In a standalone test run, the memory budget sizes the default compiler jobs and database test workers. `ctl gate test` prints the database test workers on a line of their own when it runs a `db workers` suite on more than one.

## Database test workers

`TEST_DB_WORKERS` sets how many pytest-xdist workers run a suite marked `db workers` in `scripts/gate/_targets.sh`. `02_dynamic-tests.md` § Rules says what the run gives each worker: a PostgreSQL server, a migrated template on it, and a database of its own.

The default is one worker per 2 cores the run may use, because a worker keeps two processes busy, its pytest worker and its server. It is at most one per GB of the memory budget, because a server under a large suite and a pytest worker fit in that with room to spare; the migration container is small and exits before the tests start. It is at most 8, because past 8 each worker adds a server start and a migration that only a very large suite repays. Studio's API suite of 1,445 tests ran in about 108 s on 8 workers, each with its own server.

- Keep the default once the suite's database tests take more than a few seconds serially. On a 32-core machine running Docker Desktop, each worker past the first adds about 0.7 s to the run, for its server, its migration, its database and its pytest worker. The template's example suite of 89 tests took 5.2 s serially, 7.9 s on 4 workers and 10.8 s on 8, because its tests take 0.2 s in all. Those times were measured with Flyway, whose migrations were much of each worker's cost; SQLx migrates in a small fraction of that time (the last item below), so each worker now costs less. A suite that small runs fastest serially; set `TEST_DB_WORKERS=1` until it grows.
- Raise it past 8 only for a suite with more test files than workers that still runs long, and only with memory to spare. Whole files go to a worker, so a worker past the number of test files has nothing to run.
- Lower it on a machine short of memory, and to 1 to debug a test serially.
- One PostgreSQL server takes about 175 new connections a second on Docker Desktop. Docker Desktop forwards each connection to a published port by opening a new connection from its VM to the container. The VM has 10,536 source ports per container address (55000–65535), and a closed connection holds its port for 60 s in TIME_WAIT. Studio's 8 workers opened about 420 connections a second through one server, used the ports up in about 25 s, and every later connection closed before PostgreSQL saw it: psycopg reported `server closed the connection unexpectedly`, and sqlx `unexpected response from SSLRequest: 0x00`. Above about 175 a second, reuse connections, such as one pool per worker, or give each worker its own server, which `ctl gate test` does for a `db workers` suite. A plain `db` suite has one server, so keep its connection rate under that.
- A server takes about 200–260 MiB under a large suite: one of Studio's 8 peaked at 264 MiB, and all 8 together at 1.6 GiB. Under the template's example suite one takes 75–125 MiB, and 8 together 600–860 MiB. Each server has a 3 GiB cap and a 2 GiB tmpfs inside it, a ceiling and not a reservation. The servers are containers, so neither `TEST_CPUS` nor the gate's memory lid binds them; on Docker Desktop they use the VM's memory.
- The servers migrate at once, with the migration image and migration files production runs, because every server then runs the migrations production runs. On Docker Desktop with 8 CPUs, the template's sample migrations on 8 servers took 0.4–0.5 s at once and 1.7 s one after another with SQLx, and 9.4 s and 23 s with Flyway on the same host; one server took 0.2 s with SQLx and 3 s with Flyway. Migrating one server and copying it into the others with `pg_dump | pg_restore` was faster under Flyway, but a dump carries no role, grant target or database setting that a migration creates outside the database, so the copies could differ from production.

## What a gate run checks

| Mode | Command | What it checks |
|---|---|---|
| changed | `ctl gate`, or `ctl gate --changed` | The uncommitted changes: the diff against `HEAD`, plus untracked files. |
| delta | `ctl gate --delta <base>` | The changes from `<base>` to the working tree, plus untracked files. The run counts from the merge base of `<base>` and `HEAD`, and prints the commit it resolved. |
| all | `ctl gate --all`, or `ctl gate all` | Every listed rung on every target. |

`<base>` is any git name of a commit, such as a branch, a tag or a hash, or a local date-time. A date-time is written `2026-10-20`, `2026-10-20 14:30`, `2026-10-20 14:30:05` or `2026-10-20T14:30`. A date-time names the last commit on `HEAD`'s first-parent line at or before that moment. The gate accepts no other date form, because git's own date parser reads text it does not understand as "now", which would select the wrong changes without an error.

Every run prints its plan first: one line per rung that says the rung runs in full, which targets it runs on, or that the changes do not reach it. `--dry-run`, with the changed or the delta mode, prints every changed path, its owner and the plan, and runs nothing. `--dry-run` does not go with `--all`, which has nothing to select. `static` and `dynamic` work in every mode.

How the selection works, in `scripts/gate/_changed.sh`:

- Each changed path gets one owner, from the owner rules in the table below. A deleted path counts, and a renamed path counts at both ends.
- lint, typecheck and test run only on the targets their changed paths reach. A target the rung does not list, such as `database` for typecheck, is not that rung's work.
- `check` always runs in full, because it proves the repo contract, which no owner rule covers.
- `dead`, `audit`, `build` and `e2e`, when listed, run in full whenever anything changed, because each reads the whole repo.
- The plan names each rung the changes do not reach. The closing line of a partial run names every rung and target it skipped, so a partial run never reads as a full one.

| Changed path | Owner | Why |
|---|---|---|
| `ctl`, `scripts/` | everything | They drive every rung. |
| `.mise.toml` | everything | It sets the toolchains. |
| `apps/packages/` | everything | A shared package reaches every app that imports it. |
| `AGENTS.md`, `CLAUDE.md`, `README.md` in any folder, and `LICENSE` | `check` | Documentation: no suite reads it, so a docs edit costs one check run. |
| a path inside a target's folder | that target, plus the targets `GATE_REACHES` adds | The template ships `database` reaching `api` and `engine`, because the backends' integration tests run against the migrated schema. |
| `docker/`, and any other `*.md` outside a target's folder | `check` | Only the check rung reads them. |
| any other path, such as `.env.template` or `.gitignore` | everything | No rule names it. |

The selection fails toward running more. A path no rule names widens the run to every rung on every target, because a skipped check that looks green is a wrong answer that looks right. A missing rule costs time; a wrong rule lets a bug through. Add a narrower rule only for a dependency you know. Record it as a row of `AGENTS.md` § Recorded choices, because the next audit compares the repo against the brief. The same holds when the change set cannot be read: a repository with no commit yet counts every file, and a plain `ctl gate` outside git widens to everything. `--delta` outside git stops by name, because it has no history to count from.

When you add, rename or delete an app, edit its row in `_targets.sh`: its name, its folder, its ecosystem and the rungs that check it. lint, typecheck, `ctl gate test` and the selection all read that one table. `GATE_REACHES` may name only rows of the table, and every gate run stops when it names another, so a rename cannot drop a target without a word.

How to use the modes:

- While you work, run the focused check first: `ctl gate lint <app>`, `ctl gate typecheck <app>` or `ctl gate test <app>`, because a focused check takes seconds and does not wait for the lock. Each takes several apps.
- Before you hand the work over, run the gate once over the whole change. Run a plain `ctl gate` when all of the work is uncommitted. Run `ctl gate --delta <the commit you started from>` once any of it is committed, because a plain run sees only the uncommitted rest.
- Land the branch with `ctl merge <branch>` (`project-setup/references/15_releases.md`). It runs the one gate on the merged tree and fast-forwards, so the default branch gets exactly the tree that passed. A gate before the merge and another after it check the same thing twice.
- Run `--all` only when the selection itself is in doubt, such as when you suspect an owner rule is wrong, because the selection already widens on every path it cannot place.
- Read the closing line. It says whether the run was full, widened and why, partial and what it skipped, or had nothing to run.

## One run per tree

A green ladder run writes a receipt: a one-line file under `ctl-gate-green/` in the repository's git folder, named by the hash of the working tree it checked, the tree of the base it counted from (`all` for `--all`), and its group: `all`, `static` or `dynamic` (`scripts/gate/_receipt.sh`). The tree hash is git's own: the run copies the index, adds every file `git status` would show, and writes the tree, so two checkouts with the same files get the same hash. A later run with the same key prints `already green on this tree`, with the earlier run's summary, and runs nothing. A run of the whole ladder covers a `static` or `dynamic` run on the same base, and an `--all` run covers every base. `--rerun` runs it anyway, for a check whose result depends on something outside the tree, such as a flaky service.

- The receipt is written only when the tree is the same at the end of the run as at the start, because an edit made during the run was not checked.
- A run where a rung exits 3 writes no receipt for the run or for that rung, because a check that could not run proved nothing. The next run tries that rung again.
- A gate inside `ctl merge` runs with `CTL_MERGE=1`, so a check may apply merge-time rules, and it records a `merge-` receipt. Only a merge receipt covers a merge run, because an ordinary run did not apply those rules; a merge receipt covers an ordinary run too.
- The run copies the index with its timestamps (`cp -p`). Git trusts a file's cached size and times only when the file is older than the index, so a copy stamped at the moment of the run would hide a same-size edit made in the second of the last commit, and the key would name a tree the run never checked.
- Each green rung writes its own receipt too, named by the rung and the targets it ran. A run that went red at the test rung, such as on a test that timed out under load, reruns from the test rung on the same tree, and prints `already green on this tree` for each rung before it.
- Every checkout of a repository shares the receipts, because they live in the common git folder. A worktree whose branch already passed costs no second run when `ctl merge` gates the same tree.
- Receipts older than 30 days are deleted at the next run.
- This is the input-keyed caching that Bazel, Nx and Turborepo do per target, at the size a four-rung ladder needs: one key for the run, and one for each rung.

## One run at a time, under a memory lid

The gate holds a kernel `flock` on `/run/user/<uid>/ctl-gate-<uid>.lock` for the whole run, or on `/tmp/ctl-gate-<uid>.lock` when the user has no `/run/user` folder. Every checkout and every project made from this template shares that one lock per user, because two heavy runs at once can run a machine out of memory and end the login session. The path ignores `XDG_RUNTIME_DIR`, because a shell without it would pick another file and let a second run start beside the first. `GATE_LOCK_FILE` overrides it. A second run prints which command holds the lock, in which checkout, and on which rung, then waits until it ends. The kernel drops the lock when the last process of the run ends, a killed run included, so there is never a stale lock file to remove. A process the run leaves running in the background keeps the lock until it ends. Every run, a waiting one included, also holds a shared `flock` on `ctl-gate.lock` in its checkout's git folder, where `git status` never sees it. `ctl worktree` tests that lock without waiting (`scripts/worktree/_busy.sh`), so a gate that waits for its turn keeps its slot busy too. For a branch whose scripts predate that file, it tests the user's lock and reads the `checkout=` line to learn which checkout holds it. The ladder and a bare `ctl gate test` take both locks. Named and changed test runs can proceed during a long gate.

The whole run, every worker, compiler and browser, runs inside one memory-capped scope the size of the memory budget, with swap off. A run that reaches the lid is killed with exit 137, and the machine stays up. The message names the settings to change: a bigger `--memory` or `TEST_MEMORY`, fewer `--build-jobs` or `TEST_BUILD_JOBS`, or fewer `TEST_DB_WORKERS`. The lid needs `systemd-run --user`. Without it, as on WSL with no systemd or inside a container, the run goes without a lid and says so on one line.

## Rust builds that write less

The Rust example's `Cargo.toml` keeps line numbers for the workspace's own crates and drops debug info for dependencies, in development and test builds. Copy these two profile sections into the root `Cargo.toml` of every Rust workspace:

```toml
# The test profile inherits dev. A panic or a backtrace still names the file and line.
[profile.dev]
debug = "line-tables-only"

# "*" is every package that is not a member of this workspace: the dependencies.
[profile.dev.package."*"]
debug = false
```

Cargo rewrites each test binary whole after an edit, and full debug info is most of each binary. On a measured Rust workspace, one edit writes 15.1 GB to disk with full debug info and 4.3 GB with this profile. A cold test build writes 25.1 GB and takes 138 s with full debug info, and writes 7.6 GB and takes 103 s with this profile. A panic message keeps its file and line, because those come from the panic's own location data, not from debug info.

The RUST section of `.env` changes the level without an edit to `Cargo.toml`. `CTL_RUST_DEBUG` takes the values Cargo's `debug` setting takes: `0`, `line-tables-only`, `limited` or `full`. Set `CTL_RUST_DEBUG=full` for a debugger session, so the debugger shows variables in the workspace's crates. `ctl dev` and `ctl gate` hand it to every Cargo command they start as `CARGO_PROFILE_DEV_DEBUG`, which the test profile inherits (`rust_env_apply` in `scripts/common/_lib.sh`). A `CARGO_PROFILE_DEV_DEBUG` set in the shell wins, and an empty value leaves `Cargo.toml` to decide. Dependencies keep `debug = false`, because a package section in `Cargo.toml` outranks the profile-wide setting.

- Keep the RUST section empty unless the repo needs another level all the time. A cargo or rust-analyzer you run yourself reads only `Cargo.toml`, so a value in `.env` makes its builds differ from the ones `ctl` starts. A different level writes another copy of every compiled crate into `target/`.
- The key is named `CTL_RUST_DEBUG`, not `CARGO_PROFILE_DEV_DEBUG`, because `ctl` exports every `.env` key to every process it starts. With its own name, `ctl` checks the value first, and `ctl check` names a value Cargo would refuse. A repo with a tool that refuses Cargo variables in its environment can also hand the value to only the builds that should get it, such as one that hashes its build inputs.

- Leave `CARGO_INCREMENTAL` on, as Cargo's default has it. On the same workspace, a test build after a one-line edit takes 15.7 s with it and 56 s without.
- Never export one `CARGO_TARGET_DIR` for every checkout. Each checkout keeps its own `target/`, because one shared folder makes checkouts wait on Cargo's build lock and rebuild each other's workspace crates.
- Use no compiler cache such as sccache. On the measured workspace it saves about 7 % of a gate: the workspace's own crates set the pace, and their cache keys include the checkout's path, so another checkout never hits them. Every miss also writes each compiled piece twice. A warm worktree slot, a checkout that keeps its own `target/` between tasks, gives the same reuse without the second copy.
- In Cargo, the opt-in switch for a heavy test that `02_dynamic-tests.md` asks for is a feature. The default `cargo test` then skips the test's compile and its link. On the measured workspace the test binaries take 765 MB without the switch and 324 MB with it, with every default test kept. In the member crate's `Cargo.toml`:

```toml
[features]
# Off by default. `cargo test --features heavy-tests --test full_corpus` turns it on.
heavy-tests = []

[[test]]
name = "full_corpus"                  # tests/full_corpus.rs
required-features = ["heavy-tests"]   # without the feature, cargo neither builds nor runs it
```

## Rules for fast verification

These hold for any project, and for every runner a project adds. The order of the rungs themselves is the ladder in `01_static-checks.md`.

- Inside one rung or runner, run the checks that compile nothing before any check that compiles, because a formatting slip found after a ten-minute build wastes the build. The lint rung runs ruff, cargo fmt, oxlint and gofmt on every target before clippy and golangci-lint.
- Check prerequisites, such as a tool, a running engine or a free port, before a build starts, for the same reason.
- Start what a suite needs before the suite starts. `ctl gate test` starts its own throwaway database before the first suite marked `db`, because a suite that meets a refused connection fails after its build and its first minutes, and names no cause. `02_dynamic-tests.md` owns the rules of that database.
- Build the release profile in a rung only for a test that must run the shipped bytes, and key that build by its inputs so a rerun reuses it. Every other rung builds the dev profile with incremental on, because fat LTO and one codegen unit run on one core and a version raise invalidates them. `project-setup/references/16_rust-production.md` § The release profile has the numbers.
- Build independent packages at the same time. Two engines that share no target folder build in parallel within the job budget, because one after another the run waits on the sum of their times, and in parallel on the slowest.
- Land finished work with `ctl merge` alone. Its gate runs on the merged tree with the versions set; a `ctl gate` run before it checks a tree that the version raise then changes, so the work pays two full gates.
- Bound the fan-out by the budget. A lane is one of several commands a runner starts at once. A runner that starts lanes takes their count from a key in the TESTING section of `.env`, with a default derived from the machine. The runner divides `CARGO_BUILD_JOBS` between its lanes, because four lanes that each take eight jobs start thirty-two compilers.
- Reuse a verified artifact only when its inputs match exactly: the source, the toolchain, the profile, the features and every environment value that enters the build. A mismatch is a miss that rebuilds, never a pass, because an artifact built from other inputs proves nothing about this change. Leave out of the inputs what does not change the output, such as the compiler job count, so it causes no needless miss.
- Keep a green run's output small: its counts, not its passing lines. A reader who pages through passing lines spends attention, and an agent spends context, on nothing. `ctl gate -q` prints one line per green rung.
- Keep each failure whole. A red run prints its failure in full, because a failure cut short cannot be diagnosed. `ctl gate -q` prints a red rung's whole output.
- Let the exit status decide the result, never the text, because a tool's wording changes between versions.
- Measure one variable at a time. Say which build was cold and which was warm, because a cold build, a warm build and a build after one edit answer different questions, and a time with no cache state cannot be compared.
- Run each check once for each set of inputs. When a later step, such as a review checklist, asks for a check that already passed on the same files, do not run it again, because its result cannot change.
- Wait for `ctl gate` to exit. Then read its closing line, instead of polling its output, because each poll spends context on partial output and only the closing line is the verdict.
- Keep the default suite of each app under about a minute warm. A test that needs more, such as a large corpus or a long fuzz, goes behind an opt-in switch, because the default suite runs on every change that reaches the app and its cost is paid each time.
- Test the contract, not old bytes. A test asserts what the code promises: an output's shape, a round trip, a refusal by name. A test that compares a new build's output byte for byte with an old release's output fails on every intended change, and someone then spends a run proving the change was intended.
- Follow the suite rules in `02_dynamic-tests.md` § Rules: one setup per suite, disposable resources the run owns, waits on an exact state, and heavy tests behind an opt-in switch.

## Template

- `scripts/common/_test-settings.sh`: the TESTING settings, their checks and their defaults.
- `scripts/gate/all.sh`: the modes, the plan and the closing line.
- `scripts/gate/_changed.sh`: the change set, the owner rules and `GATE_REACHES`.
- `scripts/gate/_receipt.sh`: the tree hash and the receipts.
- `scripts/gate/_targets.sh`: the targets of lint, typecheck and test.
- `scripts/gate/_lock.sh`: the lock and the memory lid.
- `apps/example-engine-rust/Cargo.toml`: the development profile.
- `.env.template`: the TESTING section.
- `scripts/test/_test-database.sh`: the servers, one per database test worker.
- `apps/example-api-python/tests/`: a database suite on workers, and the fixture that gives each worker its database.
