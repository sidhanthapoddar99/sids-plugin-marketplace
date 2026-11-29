# Dynamic tests — the rungs that run the code

The ladder, the rung contract and the floor are in `01_static-checks.md`. This page owns the rungs that execute the program: what kinds exist, where the files live, and what a suite must do.

## The kinds

Unit tests are floor work. Writing a test beside non-trivial logic is ordinary work at any stage, needs no decision, and runs through the app's own runner. What the ladder decides is only which suites run on `ctl gate`.

| Test | Industry name | We call it | Do we do it | ctl |
|---|---|---|---|---|
| One function, class or module; boundaries; error paths; regressions | Unit testing | `test` | Floor | `ctl gate test [app…]` |
| Real database, HTTP APIs, queues, third-party clients | Integration testing | `test`, more files | Later: the first database-backed feature you would be sorry to break | same |
| Data races | Race detection | `-race` inside `test` | Floor, Go only, always on | same |
| One full user flow through a browser | Smoke test | the first e2e spec | Much later: § The browser suite | `ctl gate test e2e`, `ctl gate e2e` |
| Every critical flow, failure and recovery | End-to-end, system testing | `e2e` | Much later: a flow you would page someone for | same |
| Random and malformed input, invariants | Property-based testing, fuzzing | `fuzz` | By name: a parser or a codec exists | `ctl gate fuzz [--time S]` |
| Load, stress, leaks, benchmarks | Performance and load testing | `perf` | By name: a latency or throughput target exists | `ctl gate perf` |
| Every dynamic rung installed, in order | | `gate dynamic` | Floor | `ctl gate dynamic` |

Runners: pytest, vitest, `cargo test`, `go test`; Playwright for the browser; hypothesis, fast-check and `cargo fuzz` for property tests; k6, `pytest-benchmark` and `cargo bench` for perf. Integration uses the same runners against the real engines from `compose.base.yaml`, with `httpx` or `supertest` against the app.

## Where tests live

| Kind | Where | Runner |
|---|---|---|
| Unit and component | Next to the file: `thing.py` + `test_thing.py`; `Thing.tsx` + `Thing.test.tsx` | pytest, cargo test, vitest, `go test` |
| Integration | `apps/<backend>/tests/` | the app's runner against the test run's own throwaway database |
| End-to-end | `apps/<frontend>/e2e/` | Playwright through `ctl gate test e2e` |
| Fuzz, perf | `apps/<app>/tests/{fuzz,perf}/` | by name |
| Fixtures | `apps/<app>/tests/fixtures/` | never in `data/` |

No root `tests/` folder. Each app owns its suite and its `test` script (`bun test`, `uv run pytest`, `cargo test`, `go test -race ./...`). `ctl gate test` runs the suites of the apps listed in `scripts/gate/_targets.sh`. `03_test-speed-and-resources.md` says when to edit that table.

The test rung reads the TESTING settings in `.env` for standalone and ladder runs. These set cores, compiler jobs, memory for the default job count, and database test workers. `03_test-speed-and-resources.md` owns those settings and the rules that keep a gate run fast. The rules every suite follows are below.

## Rules

- A backend suite runs against real engines, not mocks of them. SQLite in tests only when the app ships on SQLite.
- E2E runs against a built stack on a throwaway `DATA_DIR`, never against dev servers, never against `data/`. The stack runs as its own compose project, `<name>-e2e`, because under the project's own name it would recreate the running dev data core on the throwaway data and its teardown would remove it.
- `go test -race` always. Concurrency bugs are cheapest here.
- The browser suite is its own rung. A browser bolted onto the fast gate makes agents stop running the gate.
- A test that cannot reach its engine dies by name. It never skips itself green.
- A suite that is a project worker, such as one that reads another project's checkout, is a script, `scripts/test/<name>.sh`, the one its own `ctl <name>` verb runs. Mark its row `worker` in `scripts/gate/_targets.sh`, so `ctl gate test` and the ladder's test rung run that script instead of the ecosystem's runner, and the check and the verb cannot drift. The script exits 0 when it passed, 3 when it could not run, and any other code when it failed. `ctl gate test` names each suite that could not run and then exits 3, so no caller reads it as a pass. Such a row takes no test name filter, because the script runs its own suite. `worker` is not `workers`: the plural marks database test workers.
- A suite that reads PostgreSQL runs against a throwaway server that its test run starts, never against the dev data core or any database a person uses. A dev database can be stopped, half-migrated or holding someone's work, and a test that writes there fails on it or destroys it. Mark the suite's row in `scripts/gate/_targets.sh` with the word `db`; `scripts/test/_test-database.sh` does the rest. This is the industry's model too: Testcontainers starts a database per test run, and a CI job brings a database service.
- The server runs the image compose gives the data core, so the tests meet the engine version production runs. It keeps its data on tmpfs with `fsync=off`, because nothing on it outlives the run, and a migration on it runs several times faster: Studio's 25 test schemas took 65.5 s on its dev core and 17.1 s on such a server.
- The run migrates one database, `test_template`, once on each server, with the migration image `ctl db migrate` runs and the checkout's migration files, mounted read-only. Each `db` suite then gets its own copy, `CREATE DATABASE … TEMPLATE test_template`, which copies files in milliseconds where a migration takes seconds. The suite reads it from `DATABASE_URL` and `TEST_DATABASE_URL`, and from the `POSTGRES_*` parts, so the app's own settings code finds it.
- A suite that needs a clean database per test or per worker copies `TEST_DATABASE_TEMPLATE` the same way. Wrapping each test in a transaction that it rolls back is faster still, but only for code that opens no transaction of its own.
- A pytest suite with many database tests runs on workers. Mark its row `db workers` in `scripts/gate/_targets.sh`, and give it pytest-xdist as a dev dependency. `ctl gate test` then runs it with `-n <TEST_DB_WORKERS> --dist loadfile --max-worker-restart 0`. Whole files go to one worker, so a module's fixtures stay in one process. A crashed worker fails the run instead of being replaced, because a replacement would hide the crash. `TEST_DB_WORKERS=1` runs the suite as a plain serial `pytest`. `03_test-speed-and-resources.md` § Database test workers says how many workers to run.
- Above one worker, each worker gets a PostgreSQL server of its own, and `TEST_DATABASE_URLS` lists the suite's copy on each, in worker order. One server cannot take several busy workers on Docker Desktop, because its port forward runs out of source ports (`03_test-speed-and-resources.md` § Database test workers). The servers start at once, and the migration image migrates them at once. Each failed migration or copy prints its own log whole. The suite's `DATABASE_URL`, `TEST_DATABASE_URL` and `POSTGRES_DB` name `test_worker_database_not_set`, which no server has, until the worker plugin points them at the worker's own database. A worker imports its conftest files before it learns its database, so read the database settings in a fixture, never at import. A suite without the plugin, or a setting read too early, then fails on connect instead of sharing one database.
- Each worker gets its own database too. The suite's fixture creates a copy of `TEST_DATABASE_TEMPLATE` for worker `gw<n>` on server `n` before the worker starts, and drops it when the worker ends, after a crash or a SIGTERM too. It refuses any other worker name, and a worker past the end of the list, because a guessed server would share another worker's data. Cleanup drops only a database this run created: the name must match a fixed pattern, and the database must still carry the OID and the marker comment it got at creation. It never adopts a database that already has the name, because `CREATE DATABASE` without `IF NOT EXISTS` fails on it. A refusal fails the run and leaves the database where it is. The example API's `tests/worker_database.py` and `tests/owned_database.py` are the pattern, and `tests/conftest.py` gives each test a connection inside a transaction it rolls back. A failed connect fails with a message alone, because a traceback prints the arguments of asyncpg's frames, and those hold the password.
- A caller that sets `TEST_DATABASE_URL`, such as a CI job with its own PostgreSQL service, gets no server: every `db` suite reads that database, which the caller migrated. The workers then default to one, because workers that share one database share its rows. `TEST_DB_WORKERS` above 1 with `TEST_DATABASE_URL` stops the run by name.
- The run removes its servers when it ends, pass or fail. Each server carries labels that name the checkout and its run's process, so the next run removes a server whose run was killed, and never one whose run still lives.
- The migration container joins the server's own network (`--network container:<id>`) and reads the server from `DATABASE_URL`, because Docker Desktop does not forward a port that Docker picked to a container on the host network. A tool that must reach the server from the host network needs a port published by number.
- Start the server only after the run's own settings and tools pass, so a bad setting fails before Docker starts anything. A project whose `DATA_SVCS` has no `postgres` starts none; a CTL regression fixture, which has no Docker, sets `DATA_SVCS` empty.
- A test sets the settings its path needs, such as authentication on for a sign-in test, through the app's settings object. It never inherits them from the checkout's `.env`, because each checkout and worktree slot holds its own values and the same test then passes in one and fails in another. A test of `ctl` itself starts its fixture from an empty environment, or drops every key the gate exports, because a gate setting such as Studio's `GATE_CHECK_ENGINES=0` once turned off the very checks three of its tests checked, and only on a merge that changed no engine.
- A run owns the disposable resources it makes, such as a schema, a container, a port or a folder. Give each one a unique name, because two runs that share mutable test data fail each other at random. Remove each one when the run ends, pass or fail, because leftovers pile up across runs until a disk or an engine fills.
- Pay a setup once per run or once per suite, not once per test, such as one migration per run and one database copy per suite, because a per-test setup multiplies by the size of the suite.
- Wait for the exact state a test needs, such as a health check or a row, never for a fixed time. A sleep that passes on an idle machine times out under a gate that shares the machine.
- Give each wait one deadline, a constant the whole suite shares, set to about a minute. The deadline only turns a hang into a failure, so a passing test never waits for it. A gate runs suites beside other lanes that compile, and there a 15 s deadline fails tests that pass alone: Studio's agent-manager suite failed one such wait in each of two merges and passed all 240 tests alone.
- Put a heavy test that only a by-name run uses behind a switch that is off by default, because every default run would otherwise pay for a test it does not need. In Cargo the switch is a feature, and the default suite then skips the test's build too; `03_test-speed-and-resources.md` shows the `Cargo.toml` form. In pytest it is a marker, such as `heavy`, that `addopts = "-m 'not heavy'"` under `[tool.pytest.ini_options]` in `pyproject.toml` deselects.
- Write the command that turns the switch on, such as `cargo test --features heavy-tests` or `uv run pytest -m heavy`, into the by-name rung or the `AGENTS.md` verb that runs the test, because a test behind a switch that nothing turns on never runs.
- A state machine's tests cover every allowed move, at least one refused move, and a way out of every state that is not final. `05_state-machines.md` § Converting one machine lists them, because a machine tested one call at a time passes while the order of events that breaks it goes untested.
- Adding integration, e2e, fuzz or perf is the user's decision. Recommend it with the trigger above; do not add it unasked.

## Verbs

The full command list is in `project-setup/references/08_ctl.md` § Verbs.

- `ctl gate test` runs every app suite under the ladder lock. Name one or more apps to run their suites alongside the ladder.
- `ctl gate test --changed [ref]` shares the ladder's changed-path rules and `GATE_REACHES`. Without a ref it uses uncommitted changes. With a ref it uses the changes from its merge base with HEAD. Add `--dry-run` to list the targets before running anything.
- `ctl gate test <app> -- <filter>` takes one app and one filter. Quote a filter that contains spaces or shell characters. Pytest takes a `-k` expression, Cargo takes a substring, and Bun and Go take patterns through `--test-name-pattern` and `-run`. For a Bun app that uses Vitest, add `vitest` to its row in `scripts/gate/_targets.sh` so CTL passes `--testNamePattern` to its test script. A filter succeeds only if the runner reports at least one passing test.
- `ctl gate test e2e [--keep]` runs the browser suite on its throwaway stack. Use `--keep` to leave the stack up for debugging.

In the project: `scripts/test/` (`test.sh` = every app's suite, `_test-database.sh` = the throwaway servers, `e2e.sh` = the throwaway stack, `build.sh` = frozen builds) and `scripts/gate/_targets.sh` = the apps `ctl gate test` runs. In the template: `project-setup/template/apps/example-api-python/tests/` = a database suite on workers. The browser suite: § The browser suite.

## The browser suite

Optional, on the user's word: add it when a user flow is worth protecting. It is Playwright specs, one file per user flow, in `e2e/` inside the frontend that owns `/`. `ctl gate test e2e` runs them against a built stack (`ctl up +expose` on a throwaway `DATA_DIR`), never against the dev server. To add it: add `@playwright/test` to that app's devDependencies and `"test:e2e": "playwright test"` to its scripts, then add `e2e` to `RUNGS` in `scripts/gate/all.sh` and to the `Gate ladder` row in `AGENTS.md`. Once added, it stays.

