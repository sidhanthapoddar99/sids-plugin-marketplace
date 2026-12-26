# Layout — the one repo shape

Every repo takes this shape. A repo with one app and a repo with five apps look the same from the root. The only choice inside it is single frontend or frontend group, decided by count.

## The tree

```
<repo>/
├── apps/                       # every runnable or shared unit, even when there is only one
│   ├── <backend>/              # one folder per backend service        (api/, engine/)
│   │   ├── app/                #   Python code lives here. No src/. Rust: crates/ by layer; Go: cmd/ + internal/
│   │   ├── config.yaml         #   service config. Reads ${VAR} from the root .env file
│   │   ├── Dockerfile
│   │   ├── pyproject.toml
│   │   └── README.md
│   ├── <single-frontend>/      # OR: the only static frontend, own image (web/)
│   │   ├── Dockerfile          #   build, then nginx: the edge
│   │   └── nginx/              #   the edge template lives with the app that owns the image
│   ├── <frontend-group>/       # every static frontend, one image        (multi-web-app/)
│   │   ├── Dockerfile          #   one build stage per frontend, ends in nginx: the edge
│   │   ├── nginx/              #   nginx.conf.template (production edge)
│   │   ├── README.md
│   │   └── <name>/             #   one folder per static frontend         (app/, landing/, docs/)
│   │       ├── src/
│   │       ├── package.json
│   │       └── README.md
│   ├── <server-frontend>/      # a frontend that is a server (Next.js SSR)  (dashboard/). Own Dockerfile
│   ├── <desktop|mobile|cli>/   # only if the product ships one
│   ├── packages/               # shared code. One folder per package    (ui/, types/, tsconfig/)
│   │   └── <package-name>/
│   │       └── package.json    #   or pyproject.toml. The manifest lives inside the package
│   ├── database/               # committed DB config, one folder per engine (postgres/, neo4j/, redis/, seaweedfs/)
│   ├── notebooks/              # exploration notebooks. Never imported by an app
│   └── .dockerignore           # the frontend image builds with context ./apps; root ignores do not apply
├── scripts/                    # ctl workers: common/ config/ dev/ container/ db/ admin/ release/ test/ worktree/
├── docker/                     # compose.<config> (base db dev) · compose.m.<modifier> · presets.yaml
├── data/                       # DATA_DIR, ${BASE_DIR}/data: engine mounts, datasets, uploads
│   └── .gitignore              #   `**` and `!.gitignore`
├── logs/                       # LOGS_DIR, ${BASE_DIR}/logs: one folder per kind of log (18_logs.md)
│   └── .gitignore              #   same two lines
├── docs/                       # only when docs live in this repo
├── .env.template               # grouped environment contract; blank secrets, committed
├── .env                        # local values, gitignored; created by ctl setup
├── .worktrees/                 # every git worktree: the warm slots slot-<n>, gitignored. 13_worktree.md
├── .fastgate/                  # fastgate config (starts with fastgate.yaml: the steps to set it up)
├── .mise.toml                  # tool version contract
├── .gitignore
├── .dockerignore
├── lefthook.yml                # optional: git hooks that call fastgate
├── ctl                         # the single entrypoint. Thin router into scripts/
├── AGENTS.md                   # the agent brief
├── README.md
└── LICENSE
```

The template is an instance of this tree: `template/`. Copy it, delete what the product does not need. Its app folders carry the stack in their names (`example-api-python`) to label the examples; a real project uses role names. It ships no lock files (every dependency is `<version>`); `ctl setup` creates them. `docs/`, `notebooks/`, desktop and mobile are absent because a folder exists only when used. `memory/`, `lefthook.yml` and an `e2e/` folder are optional: each joins a repo when the user asks, as its row below and the `fastgate` skill say.

## Placement rules

### Root

The root holds config, the brief, and folders. Never loose code. Before creating any folder, one test: a thing you run or deploy is an app (`apps/<name>/`); a thing you import or publish is a package (`apps/packages/<name>/`). Nothing is both.

| Entry | Holds | Rule |
|---|---|---|
| `apps/` | All code: apps, packages, database, notebooks | One app is still `apps/<name>/`. Same shape in every repo. |
| `scripts/` | `ctl` workers | Copied from `template/scripts/`. Adapted by deletion. |
| `docker/` | Compose files | Self-contained `compose.base.yaml`, modifiers `compose.m.<name>.yaml`, and service-subset presets in `presets.yaml`. Add other configs only for independent stack shapes. Compose lives here, never inside an app. `09_ctl_docker.md`. |
| `data/` | Actual data: engine mounts (`postgres/`, `redis/`, `neo4j/`, `seaweedfs/`), datasets, uploads, checkpoints | `DATA_DIR`, which `.env.template` derives as `${BASE_DIR}/data`. The default `BASE_DIR=.` puts it here; a deployment host moves it with an absolute `BASE_DIR` (`02_env.md` § Host storage paths). Bind mounts point here. Self-ignored; see `.gitignore` below. |
| `logs/` | Everything `ctl` and the stack write that is not data, one folder per kind: `dev/`, `run/`, `deploy/`, `containers/`, `test_build/`, `perf/`, `backups/`, and `<service>/` for a service that writes files. `18_logs.md` owns it. | `LOGS_DIR`, derived as `${BASE_DIR}/logs`; `BACKUP_DIR` is `${LOGS_DIR}/backups`. Self-ignored. |
| `docs/` | Docs site, built with `agent-ks` | Exists only when this repo is the docs home. One product has one docs home: never an in-repo `docs/` and a docs repo both. To scaffold, tell the user to run `/agent-ks-config`; it is interactive, never chain into it. |
| `memory/` | Optional. Agent working rules, one file per rule set | The rules start as a section of `AGENTS.md`. When that section outgrows one screen, they move here and `AGENTS.md` imports each file with `@memory/<file>.md`. |
| `.env.template` / `.env` | One environment contract, grouped by kind with two-line hash headers | Commit the template; `ctl setup` creates the ignored `.env`. See `02_env.md`. |
| `.fastgate/` | fastgate config | Starts with `fastgate.yaml` as comments only: the steps to set fastgate up from the `fastgate` skill (`19_testing.md`). |
| `.mise.toml` | Tool version contract | Its `[env]` block puts the repo root on `PATH` (`_.path = ["{{config_root}}"]`), which is what makes `ctl` run bare. So `ctl` must stay the only executable at the root: a stray script there becomes a bare command. `mise trust` once per clone. |
| `.gitignore` / `.dockerignore` | Ignore lists | Curated per ecosystem present. Tool config that spans the whole repo (`knip.json`) may sit at root; lint config for one ecosystem sits in the app (`biome.json`, `.oxlintrc.json`, `ruff` in `pyproject.toml`). |
| `ctl` | The single entrypoint | Thin router into `scripts/`. |
| `AGENTS.md` | The agent brief | Records the repo's choices and working rules. |
| `lefthook.yml` | Optional. Git hooks | Every hook calls `fastgate`, never a tool directly. The `fastgate` skill holds the file to copy. |
| `README.md` / `LICENSE` | | |

> No workspace. `package.json`, `bun.lock`, `pnpm-workspace.yaml` never live in the root, in `apps/`, or directly in a group folder (the static-frontend group, `apps/packages/`). Each app and each package owns its own manifest and lock, because a workspace hoists dependencies and then no app can be lifted out or built alone. `ctl check` fails on it. This page is the home of the rule; the tripwire in `11_conventions.md` and the check in `08_ctl.md` point here.

### Inside `apps/`

| Entry | Holds | Rule |
|---|---|---|
| `<backend>/` | One backend service | Python code in `app/`, no `src/`: `main.py`, `config.py`, `db.py`, `core/`, `health/`, one `<domain>/` slice per domain (`models`, `repository`, `service`, `router`). Rust: a workspace of crates by layer (`common`, `data`, `auth`, `api`). Go: `cmd/<name>/` + `internal/`. Owns `README.md`, manifest, `config.yaml`, `Dockerfile`. `config.local.yaml` is the developer's, gitignored. |
| `<frontend-group>/<name>/` | One static frontend (Vite, Next.js export, Astro) | Code in `src/` in the shape `05_frontend.md` § The folder shape gives: the framework's routing folder, `layout/`, `modules/`, `components/`, `lib/`. `e2e/`, `public/`, extra HTML entrypoints as needed. Owns `README.md`, `package.json`, lock, `tsconfig.json`, its lint config. No env file. The group owns the one `Dockerfile`, `nginx/` (production template) and a `README.md`. Exactly one frontend owns `/`; it has no `_PREFIX` key. |
| `<single-frontend>/` | The only static frontend of the product | Code in `src/` in the same shape, with the theme and shadcn components inside it (`src/styles/`, `src/components/ui/`). Owns `README.md`, `package.json`, lock, `tsconfig.json`, `Dockerfile` (build, then nginx), `nginx/` with its edge template. No env file. `vite.config.ts` proxies in dev. Template: `example-single-web-app-vite/`. Switch to the group when a second static frontend arrives. |
| `<server-frontend>/` | A frontend that is a server (Next.js SSR) | Its own app, own `Dockerfile`, own compose service. Never inside the group. |
| `<desktop>/`, `<mobile>/`, `<cli>/` | A native surface | Only if the product ships one. A GPUI desktop app shares Rust crates in `packages/` and the API contract; a Tauri one shares the web `ui` and `types` packages (`17_desktop.md`); mobile shares only the API contract; a Go CLI is `cmd/` + `internal/`, built by a `ctl build cli` verb the project adds into `bin/`, gitignored. A PWA is the web frontend plus a manifest, not an app. |
| `packages/<name>/` | Shared code | Manifest and lock live inside the package. An app never imports from another app. It imports from a package by a `link:` dependency (`"@scope/name": "link:../packages/name"`, `../../` from inside a group), not by a workspace. The `../` ban in `02_env.md` is about compose and env files, not manifests. Published package code in `src/<pkg>/`. |
| `database/<engine>/` | Committed DB config per engine: migrations, init scripts, server config | One owner, even when two backends share the DB. Hand-written migrations live here; see `06_backend.md`. |
| `notebooks/` | Exploration notebooks | Never imported by an app. Code an app needs moves into a package. |

## One repo or two

One repo is the default. A part earns its own repo only on one of three grounds: an independent release cadence that is real today, external consumers, or a visibility boundary. None of the three → it is a folder under `apps/`. Two repos never write the same tables; if they need to, the split was wrong. Between repos, share by a published package first, a pinned git ref second, a vendored copy with recorded provenance last; never a `../sibling` path as a build input. A folder that grows external consumers is the trigger to re-evaluate. Aggregator repos that compose other repos' images are out of scope for this skill.

## Three more rules

- **A folder exists only when used.** Do not scaffold an empty `docker/`, `data/`, `logs/` or `docs/` for later. There is no `infra/`: the edge config lives with the frontend that owns the image, and any host proxy (Traefik, TLS) sits outside this repo.
- **A published package is still a package.** When the product is a library or SDK, it lives in `apps/packages/<name>/`. The frontend next to it is a dev harness: `"private": true`, and the README's first line says so.
- **ML projects use the same tree.** The training code is `apps/<name>/`. Per-experiment settings go in `apps/<name>/configs/<experiment>.yaml`, not `config.yaml`. Datasets and checkpoints go in `data/`, with a committed `data/README.md` saying where the real data lives and how to fetch it. Logs and run outputs in `logs/`. Usually no `docker/`. Training loops, remote runs and serving are out of scope; see `04_stack.md`.

## Ignore files

Root `.gitignore`: curated for the ecosystems present, not a kitchen-sink template. Source: `template/.gitignore`. Root `.dockerignore` for backend build contexts; `apps/.dockerignore` for the frontend image, whose context is `./apps`.

| Section | Entries |
|---|---|
| Env files and local overrides | `.env`, `.env.*`, `!/.env.template`. `config.local.yaml`. |
| Worktrees | `/.worktrees/`: the slots that `ctl worktree` makes. `13_worktree.md`. |
| Runtime state | Not here. `data/.gitignore` and `logs/.gitignore` own it. |
| Ecosystem artifacts | Only for ecosystems present: `__pycache__/`, `.venv/`, `node_modules/`, `dist/`, `target/`, tool caches. |
| Logs and OS junk | `*.log`, `.DS_Store`. |

`data/.gitignore` and `logs/.gitignore` are two lines each: ignore everything, keep the ignore file. `template/data/.gitignore` is the file. The rule travels with the folder, so no `.gitkeep` and no root negation pattern, because a root pattern breaks the moment the folder moves. `ctl setup env`, and `ctl setup` with it, creates `<DATA_DIR>/<engine>` per engine, `<LOGS_DIR>/{dev,run,deploy,containers,test_build}` and `<BACKUP_DIR>` (`18_logs.md`). The same two lines work for any other state folder.

Not blanket-ignored: `.vscode/` and `.claude/`. Commit the files that carry project config (launch configs, project settings). Ignore the personal ones (`settings.local.json`).

## README — two levels

- **Root `README.md`** documents three start paths, in this order: prerequisites (`mise install`, `ctl setup`), quick start with `ctl` (`ctl dev`, `ctl up`), manual without `ctl`. Plus one paragraph of architecture and the project layout. Template: `template/README.md`.
- **Every app owns a `README.md`**: how to run it on the host from its own folder with native commands, the env keys it needs, how to test it. It never mentions `ctl`, so the app stays portable if lifted out. The root README points; the app README details; host setup is never written in both.
- A README that describes a tree the repo no longer has is worse than no README. Update it in the same change that moves the tree.

## Naming

Folder names follow `11_conventions.md` § Naming: an app takes its role, a group says it is a group (`multi-web-app/`), its children take the surface (`app/`, `landing/`, `docs/`), a package takes what it exports.

## Exceptions

- The tree above yields when a host program demands its own structure. The host's contract wins; do not wrap it in `apps/`, because the host will not find it there.
- Examples: VS Code extension, browser extension, host-app plugin (Jellyfin, Obsidian), plugin marketplace (Claude Code, Codex).
- Keep `ctl`, `scripts/`, `.mise.toml` only when the host allows them and they earn their place. Record the exception under `## Exceptions to the standard layout` in `AGENTS.md`, because an unrecorded exception reads as drift at the next audit.
- A pure open-source package repo, where the repo *is* the published artifact and contributors expect the ecosystem's root manifest (`package.json`, `pyproject.toml` at the root), may take that shape as a recorded choice. Write the word `root-manifest` under `## Exceptions to the standard layout` in `AGENTS.md`. `ctl check` reads it there and skips the root half of the no-workspace rule; `apps/` and the group folders keep it.
