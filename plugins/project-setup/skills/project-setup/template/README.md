# <project>

One paragraph: what this product is and which apps make it.

## Prerequisites
- `mise trust` — once per clone: mise reads no `.mise.toml` with an `[env]` block until it is trusted, and the trust covers the worktree slots
- `mise install` — installs every toolchain pinned in `.mise.toml`
- `ctl setup` — creates `.env` from `.env.template`, generates declared local credentials, creates configured data/log/backup directories, installs and activates tools
- [fastgate](https://github.com/sidhanthapoddar99/fastgate) — runs the tests and checks; `ctl setup` says when it is missing or too old
- `ctl setup env` — only `.env`, its generated credentials and the storage directories under `BASE_DIR`; installs nothing

## Quick start with ctl
- `ctl dev` — databases in docker (reused when running, never restarted), apps on the host; frontend dev servers proxy backend requests
- `ctl dev db` — the database alone, detached; `ctl dev db stop` stops it
- `ctl dev stop` — stop the dev apps and keep the database (`--all`: everything, like `ctl stop`)
- `ctl clean rust` — remove local Rust debug builds and managed Rust dev logs after stopping the Rust app (`--dry-run` lists targets)
- `ctl stop` — stop managed host processes and project containers, keeping data (`--dry-run` previews targets)
- `ctl up` — full stack in docker; `ctl up preset <name>` runs a saved line from `docker/presets.yaml`
- `ctl db migrate` — apply schema migrations (`ctl dev` also runs them on every launch)
- `fastgate run` — lint, type checks, tests and `ctl check` of the whole project; what did not change answers from its last pass (`--delta <base>` narrows it to your changes); green here is the only definition of green
- `ctl worktree create <name>` — puts branch `<name>` in a warm slot, `.worktrees/slot-<n>`, and prints that path; `ctl worktree remove <name>` frees the slot once the branch is merged

## Commands
| Verb | Does |
|---|---|
| `ctl dev [app…]` | engines in docker, the chosen apps on the host with reload |
| `ctl dev db [stop]` · `ctl dev stop [--all]` | the data core alone · stop the apps and keep the data core |
| `ctl clean rust [--dry-run]` | remove Rust `target/debug` and managed Rust dev/controller logs; keep release builds and shared caches |
| `ctl stop [--dry-run]` | stop recorded dev/watch/build groups, then project containers; retain containers and volumes |
| `ctl up [--config c] [+modifier…] [--services a,b]` | a stack shape in docker, or a subset; interactive in a terminal |
| `ctl up preset [<name>]` · `ctl up set-preset` | run a saved `up` line · save one from the pickers |
| `ctl db migrate [new "<msg>"]` | apply or create a migration |
| `ctl manage ops\|settings` | the break-glass operator console |
| `fastgate run [check …] [--filter <name>]` | every check, the ones you name, or the tests a name matches; `--only lint,types,tests,checks` takes some kinds |
| `fastgate run --delta <base>` · `fastgate merge <branch>` | every check that your changes reach · land a branch; more in `fastgate --help` |
| `ctl setup` · `ctl setup env` · `ctl check` · `ctl status` | create env files and deps · only `.env`, credentials and storage dirs · the repo contract · the doctor |
| `ctl worktree create\|list\|remove\|trim` | named worktrees in `.worktrees/` on a pool of warm slots |

`ctl --help` is the full list and is always current; this table is a summary.

## Manual, without ctl
Each app's `README.md` shows how to run it from its own folder, the env keys it reads, and how to test it.

## CTL requirements

Host process supervision requires Linux or WSL, Bash, `/proc`, util-linux (`setsid`, `flock`, `taskset`) and GNU coreutils. Container startup also requires Docker Compose with dependency builds and `jq`. `ctl worktree` needs git 2.38 or later. fastgate runs the tests; on Linux it needs glibc 2.28 and systemd 254 or newer. `ctl setup` activates declared mise tools before dependency commands; a selected app checks only its own runtime.

Local credential generation is declared in `scripts/config/generated-credentials.conf`. Required supplied credentials are listed in `scripts/config/required-credentials.conf`. Provider credentials are never generated. Preserve the `.env.template` contract when adapting these lists.

`DATA_DIR`, `LOGS_DIR` and `BACKUP_DIR` derive from `BASE_DIR` in `.env`: `.` keeps them in the repo, and an absolute path moves all three. CTL uses those configured paths for setup, process records, logs, backups and frozen builds. Development probes live in `scripts/dev/_apps.sh`; startup fails when they do not become ready. Container startup builds before activation and waits for readiness; runtime failure requires an operator recovery policy.

## Stack
| Area | Pick |
|---|---|
| Backend | Python `<version>` / FastAPI · Rust `<version>` / Axum · Go `<version>` (CLI) |
| Frontend | TypeScript, Vite `<version>`, Next.js `<version>`, Astro `<version>`, Tailwind v4, shadcn |
| Data | Postgres `<version>` + pgvector · Redis `<version>` · Neo4j `<version>` · SeaweedFS `<version>` (S3) |
| Containers | docker compose ≥ 2.24; engines in docker for dev, everything for prod |
| Config | `.env` + per-backend `config.yaml` |
| Dev | mise · uv · bun |

## Documentation
`docs/` when this repo is the docs home (`agent-ks`); otherwise the docs repo is named in `AGENTS.md`.

## Lock files
The template ships no `bun.lock`, `uv.lock` or `Cargo.lock`: every dependency is a `<version>` placeholder. `ctl setup` installs and creates them. Commit them.

## Layout
```
apps/      example-api-python example-engine-rust example-multi-web-app/{landing,app,docs}
           example-single-web-app-vite example-dashboard-nextjs example-tui-go packages database
docker/    compose.base + modifiers · compose.m.<modifier> · presets.yaml
scripts/   ctl workers
data/      actual data: engine mounts, datasets. gitignored
logs/      produced state: logs, pids, backups, frozen builds. gitignored
.fastgate/      fastgate config (starts with fastgate.yaml: the steps to set it up)
.env.template   the grouped env contract (committed); ctl setup creates the ignored root .env
```

## Architecture
One paragraph: one origin. landing (Next.js export) at `/`, app (Vite) at `/app`, docs (Astro) at `/docs` — all in the `web` nginx image, which also proxies dashboard (Next.js SSR) at `/dashboard`, api (FastAPI) at `/api`, engine (Rust) at `/engine`. Postgres, Redis, Neo4j behind.
