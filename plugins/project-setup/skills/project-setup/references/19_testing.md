# Testing — what it means here, and who owns it

This page says what testing means in a repo made from the template and what fastgate is. The `fastgate` skill owns everything else: writing and placing tests, the linters and their limits, the commands, the config, database suites, speed and review passes. Load that skill for any of those.

## What testing means

A check proves one thing about the code, and it runs without a person. Four kinds run on every change, from the first commit, because each costs seconds and catches the cheapest bugs early:

| Kind | What it proves |
|---|---|
| Lint | The code follows the written rules: style, complexity limits, which layer may import which. It reads the code and never runs it. |
| Type check | Every value has the type its user expects. It never runs the code either. |
| Test | The code does what it promises when it runs. |
| `ctl check` | The repository keeps its contract: the layout, the environment keys, the migrations, the compose files (`08_ctl.md` § `ctl check`). |

Tests come in three sizes. Most are small, because a small test is fast and its failure names the cause.

| Size | Runs | Lives |
|---|---|---|
| Unit | One piece of code, with nothing around it | Beside the file it tests |
| Integration | Several pieces with a real service, such as a throwaway PostgreSQL | In the app's `tests/` folder |
| End to end | The built product, through a browser | In a frontend's `e2e/` folder, added on the user's word |

A review pass is different: a second person or model judges a finished state. `AGENTS.md` § Review passes records which passes the repo runs.

**Green** means `fastgate gate` ended with exit 0 over the whole change. Exit 3 means a check could not run, so it proved nothing.

## What fastgate is

[fastgate](https://github.com/sidhanthapoddar99/fastgate) is one program that runs every check above with the project's own tools. It runs only what a change can affect, keeps each pass until something it read changes, and puts every run on the machine in one queue, so several agents can test at once. `ctl` runs no test itself. It lists the common fastgate commands in `ctl --help`.

| In the repo | Holds |
|---|---|
| `fastgate.toml` | Shipped as comments only: the steps to set fastgate up from its skill. Once set up, the project's settings, its targets and the steps of `fastgate merge` (`15_releases.md`) |
| `scripts/db/migrate-test.sh` | Builds the test database with the migration image production runs |
| `scripts/test/e2e.sh` | Brings up a throwaway stack for the browser suite |

The config's shape is the `fastgate` skill's, so this skill ships none. fastgate does not depend on `ctl`, and database tests are fastgate's: it starts the server, builds the template database and gives each worker its copy, URL and search path. This repo adds only its own hooks, which `fastgate.toml`'s comments name: `scripts/release/landing.sh` around `fastgate merge`, and `scripts/db/migrate-test.sh`, which only runs the project's migrations, as a database's build step.

fastgate is installed once per user, not per project. `ctl setup` and `ctl status` say when it is missing or older than `fastgate.toml` needs, and print the command. Run that command only when the user agrees, because every project on the machine shares the program.
