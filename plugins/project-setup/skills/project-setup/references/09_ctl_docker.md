# ctl up — the compose model

`ctl up` assembles a stack from files under `docker/` and runs it. There are five things you touch. Each has one file rule and one `ctl up` flag. This page is their home; `08_ctl.md` holds the verb table and points here. Template: `template/docker/`, `template/scripts/container/up.sh`.

## The five things you touch

| # | Thing | File rule | `ctl up` flag | Chosen how |
|---|---|---|---|---|
| 1 | Config | `docker/compose.<name>.yaml` | `--config <name>` | single pick; `base` is the default |
| 2 | Modifier | `docker/compose.m.<name>.yaml` | `+<name>` | multi pick, only the ones that fit the config |
| 3 | Service subset | a service the assembled files define | `--services a,b` | multi pick, all preselected |
| 4 | Preset | one line in `docker/presets.yaml` | `ctl up preset <name>` | single pick, or by name |
| 5 | Include | `include:` inside a config | none | a config borrows another file |

### 1. Config — one stack shape

A config is a compose file that stands on its own. `ctl up --config <name>` runs it. The name is the middle of the filename, and a name holds no dot, so `compose.m.*` is never a config. Discovery is by filename; there is no list to maintain.

| Config | What it is | Run by |
|---|---|---|
| `base` | The whole stack. This is prod. The default of `ctl up`. | `ctl up` |

Rules a config obeys, and `ctl check` proves:

- **A config publishes no port.** Compose lists only union across files, so exposure can only be added, by a modifier. This is what makes `base` safe to run on a server as it is.
- **Every path is root-relative.** `ctl` runs compose with `--project-directory <root>`, so every path is `./apps/…` or `./data`. Never `../`.
- **No `env_file`.** Each service lists exactly the variables it reads under `environment:`. `${VAR}` when the operator decides, a literal when compose decides.
- **Every config validates alone.** `docker compose config` on the file must pass.

To add a config, add `docker/compose.<name>.yaml`. Examples: a worker stack, an admin-only stack, a stack for one customer. The picker shows it on the next run. When one config exists, the picker is skipped.

### 2. Modifier — an overlay

A modifier is a partial compose file laid over a config. It adds ports, re-points an upstream, hands a service one more variable. Given as `+name` tokens, or as `--modifier a,b`. You can give several. They apply in the order given. Merge order is the config first, then each modifier: maps merge per key, scalars replace whole, lists union.

| Modifier | Adds | Fits |
|---|---|---|
| `+expose_web` | `web` on the `_PORT` of the piece that owns `/` | `base`. The default for local docker. |
| `+public` | `web` on `${HTTP_PORT}` / `${HTTPS_PORT}`; `PUBLIC_URL` to the apps | `base`. A public deployment. Refused while one of the three keys is blank. |
| `+expose` | Every app port to the host, each on its own `_PORT` | `base`. Debug. Never prod. |
| `+expose_db` | Each engine on loopback, on its `_PORT` from `.env` | `base`. The dev preset selects the data core so host processes reach the engines. |
| `+env_override` | Re-points upstreams and URLs to `${VAR}` from `.env` | `base`. A piece runs outside this compose. |

**Which modifiers fit a config is computed, never declared.** `ctl up` runs `docker compose config` on the config plus the modifier. Pass means it fits and it is offered. A modifier can patch a service the config does not define. Then the merged service has no image and compose rejects it. `ctl up` hides that modifier. There is no compatibility list in any file to keep in sync. A modifier whose `MODIFIER_REQUIRES` keys are blank cannot be tested, so it is listed on every config and refused by name when picked.

`DEFAULT_MODIFIERS` in `_lib.sh` names what applies on `base` when nothing is given. Any additional project-specific config defaults to none. On `base`, a default that compose rejects is an error with compose's message, never a silent drop, because a stack that came up without its expected port would look right.

### 3. Service subset — build and run only these

`--services a,b` names a subset of what the assembled files define. Compose builds and starts only the named services and their `depends_on` chain. Nothing else is built, nothing else is started. So:

- `--services api` brings `postgres`, `redis`, `migrate` and runs the schema step, because `api` waits on it.
- `--services postgres` brings `postgres` and nothing else. No schema step, because nothing waits on it.

The plan still lists every service in the file set and marks the subset, so the reader sees what the files hold and what will run.

### 4. Preset — a saved line

`docker/presets.yaml` holds one line per preset:

```yaml
dev: "--config base +expose_db --services postgres,redis,neo4j,seaweedfs"
local: "--config base +expose_web"
public: "--config base +public"
```

The value is exactly what follows `ctl up` on the command line. It is the reproduce line the plan prints. So `ctl up preset local` is `ctl up --config base +expose_web` with every picker skipped: it goes straight to the plan and the confirm, and `-y` skips the confirm too. There is no second parser and no schema; a text editor writes a preset as well as `set-preset` does.

| Verb | Does |
|---|---|
| `ctl up preset <name> [-y] [--no-build] [--background]` | run the stored line; plan, confirm, start. No `--config`, `+modifier` or `--services` beside it: a preset is the whole shape. `--no-build` starts the images that exist and skips the build step. `-y --background` runs it detached with a transcript (`08_ctl.md` § Deploy transcripts). |
| `ctl up preset` | pick one in a terminal, then the same |
| `ctl up preset --list` | the stored presets and their lines. Needs no docker. |
| `ctl up set-preset [<name>]` | walk the pickers, then Save, Save and run, Back or Cancel. An existing preset's values are preselected, so editing one is re-walking it. Flags given skip their prompt, so `set-preset x --config base +expose_db --services postgres,redis,neo4j -y` needs no terminal. Docker must be up, because the plan is the real merge. |

A preset stores the stack shape only: `--config`, `+modifier`, `--services`. Give run flags (`-y`, `-a`, `--nqa`, `--no-build`, `--background`) on the command line. `ctl up preset` refuses a preset that stores one and names the flag. A flag in the file would act on every reader. A line without `--config` means `base`. An empty line is an error. A name is letters, digits, `-` and `_`. A duplicated name: the first line wins on read, and `set-preset` collapses it to one line.

The file is committed. It holds names, never values. One name is reserved: `dev` is the data core that `ctl dev` and `ctl dev db` start, so editing that line changes what the dev loop brings up. It lists the `DATA_SVCS` engines and no schema one-shot, because `ctl dev` applies migrations through `ctl db migrate` on every launch (`08_ctl.md` § The data core). When the line is missing, `ctl dev` stops and says which line to add. It never falls back to a hidden default.

### 5. Include — optional composition

Compose supports `include:` when a project has independently maintained shared configs. The shipped base is self-contained: engines, migration jobs and application services are defined once in it. Development selects services through its preset rather than including a second stack.

When adding an include, set its `project_directory: .` so paths remain rooted at the repository. Do not define the same service in both files; use a modifier for deliberate overrides.

## How they combine

```
config → modifiers → subset → validated plan → confirm → build dependencies → activate → readiness
base     expose_web   api,web  compose config   Run/Back   no up on failure   --no-build   bounded
```

The plan is the real `docker compose config` merge. It validates the combination before anything starts, prints one row per service with ports, network and volumes, prints the image tag (`auto → f5744bff` when ctl resolved `TAG`; the forms are in `10_production.md` § The deploy), and prints the exact `--nqa` line that reproduces the run. The startup helper first builds with transitive dependencies, then activates without building and waits for the declared readiness contract. `ctl up --no-build` skips the build step and starts the images that exist; `ctl dev db` starts the data core this way, so a core start never waits for an image build. `SCHEMA_SVCS` identifies standalone schema one-shots; `service_completed_successfully` also identifies completion-gated dependencies. A zero exit from an ordinary long-running service is a failure. See `10_production.md` for the timeout and recovery boundaries. An invalid combination fails there, with compose's own message, and nothing has started.

Bare `ctl up` in a terminal walks config, modifiers, services, plan, confirm. Anything given on the command line skips its prompt. No terminal and nothing given is the default: `base`, `+expose_web`, every service, and the run refuses without `-y`. `--nqa -y` is the scripted form.

## Worked example — the database

The engines live directly in `base` with no ports. Three one-shot services live beside them:

| Service | Runs | Image |
|---|---|---|
| `migrate` | `sqlx migrate run` on `apps/database/postgres/migrations/`, mounted read-only from the checkout, each pending file in its own transaction | `ghcr.io/sidhanthapoddar99/psg-sqlx-migrate:<version>@sha256:<digest>`, published by this skill and downloaded when missing: `sqlx-cli` alone, one copy for every project on the machine, run as the caller's own user |
| `neo4j-init` | `cypher-shell -f init.cypher` | the neo4j image, which ships the shell |
| `seaweedfs-init` | `apps/database/seaweedfs/init.sh`: creates `S3_BUCKET` when it is missing | the seaweedfs image, which ships curl |

They run inside the compose network, so no engine port is published for them. Each is idempotent and exit 0 when applied. Every backend waits on them with `condition: service_completed_successfully`; the edge and the server frontend wait on a backend, so they wait too. Compose orders engines, schema, apps by itself. An app never migrates on its own boot. It waits.

| Situation | What runs | Ports |
|---|---|---|
| `ctl dev` | a running core as it is; a stopped one through `ctl up preset dev --nqa -y --no-build` (the reserved preset: `--config base +expose_db --services postgres,redis,neo4j,seaweedfs`), which waits for engine readiness within its startup budget. Then `ctl db migrate up`, then the apps on the host | engines on loopback, so host processes reach them |
| `ctl up` | `base`: engines, one-shots, apps | none on the engines; the edge through a modifier |
| `ctl up --services api` | `postgres`, `redis`, `migrate`, `api` | as above |
| `ctl db migrate` | download the migration image if it is missing, then `docker compose run --rm --no-deps migrate run` against the base config, with the checkout's migrations mounted (`info` for `status`, `run --dry-run` for `check`) | none; the engines must already be up |
| `ctl db migrate new "<msg>"` | the shell worker creates one timestamped SQL migration in the checkout; no container or database needed | none |
| `ctl manage` | inside the running `api` container under `ctl up`; on the host under `ctl dev` | none published for the container path |

`--no-deps` on `ctl db migrate` matters. `ctl dev` creates the engine containers from `base` plus `+expose_db`, selecting only the dev preset's services. `ctl up` creates them from `base` with no ports. Compose keys a container by service name and recreates it when its spec differs. A `run` that starts its dependencies would recreate the engines under a live stack, and `ctl dev` runs the migration under the running core on every launch. `ctl db migrate` therefore requires the engine up and never starts it.

A switch from `ctl up` to `ctl dev` meets engines without loopback ports. `ctl dev` never restarts a running core, so it refuses and points at `ctl stop`. The next `ctl dev` then recreates the engines once, with their ports.

Without a data core, follow `08_ctl.md` § Without a data core. `ctl dev` skips the data core when `DATA_SVCS` is empty. `ctl check` then names any `depends_on` left behind, because `base` no longer validates.

## The passthroughs

`down`, `restart`, `logs`, `exec`, `shell` and `health` run against `base`. The shipped services all live there, so no separate development proxy is left outside that model. Host development processes remain a separate plane; use `ctl stop` to stop both planes while retaining containers and data. `ctl up`, `ctl down` and `ctl clean` copy each container's log to `logs/containers/` before compose recreates or removes the container, because Docker deletes a container's log with it (`18_logs.md` § The container log archive).

## What ctl check proves

- No config publishes a port. Only a modifier does.
- No `../` in any compose file.
- Every `${NAME}` in the root .env file names a set key, with no cycle.
- Every config validates alone.
- Every modifier fits at least one config, and the fit list is printed, because that list is what `ctl up` offers. A modifier whose required keys are blank is skipped and named.
