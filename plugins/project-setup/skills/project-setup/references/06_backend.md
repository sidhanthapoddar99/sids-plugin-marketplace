# Backend — how a backend is built

The language is chosen in `04_stack.md`; the env contract is `02_env.md`; routing is `03_routing.md`. This page is the inside: the layout by size, domain slices, serving, migrations, the engines. Template: `template/apps/example-api-python/`, `template/apps/example-engine-rust/`, `template/apps/database/`.

## Every backend has

| Piece | Rule |
|---|---|
| One config loader | `config.py` / `config.rs` / `config.go`. Nothing else reads the environment or a file. `02_env.md`. |
| `/health` and `/ready` | Two endpoints, two actions: `10_production.md` § Health. |
| Its own prefix | `<PIECE>_HOST/_PORT/_PREFIX` in `.env`; it binds `_PORT` and mounts `_PREFIX`. |
| Rate limiting at the router | Keyed on the user or API key, never the raw IP for authenticated routes. `07_security.md`. |
| One auth dependency | Every route that needs a user takes it, so the `AUTH_ENABLED` rules run in one place. The loader reads the switch. The dependency calls the framework-free rules. `14_development-sign-in.md`. |
| `X-Forwarded-*` trusted from the edge only | Never CORS middleware for our own frontend. |
| Its own image | Non-root user, multi-stage, pinned base, no dev deps in the runtime stage, no `COPY .env*`. |
| Its own suite | Unit tests beside the file, integration in `tests/` beside `app/`. `project-testing/references/02_dynamic-tests.md`. Layer rules are lint config: `project-testing/references/01_static-checks.md`. |

## Layout by size

Code layout grows with the number of domains. Promote when the second consumer appears, never before.

| Size | Shape |
|---|---|
| A few endpoints | Flat `app/`: `main.py`, `config.py`, `db.py`, `routes.py`, `models.py`. |
| Several domains — the normal backend | Domain slices: `app/<domain>/{models,repository,service,router}.py`, plus `app/core/` for cross-cutting (security, redis, rate limit), `app/health/`, and `main.py` to compose. |
| Layers reused by more than one binary, or compiled apart (Rust) | A cargo workspace, one crate per layer: `common` (config, errors), `data` (every query), `auth`, and a thin `api` binary with one handler module per domain. `api → auth, data → common`. `rust-toolchain.toml` is the real pin. |
| Go CLI | `cmd/<name>/main.go`, `internal/{config,client,ui}/`. |

Python lives in `app/`, never `src/`; a run service sets `[tool.uv] package = false` and pytest `pythonpath = ["."]`. A distributable library is `src/<pkg>/` with `pythonpath = ["src"]`.

## Domain slices

| Rule | Detail |
|---|---|
| The layers | One job each: `router` parses, authorises, calls, serialises; `service` holds the rule and is the domain's only public surface; `repository` runs the query, given a connection, and the caller owns the transaction; `models` are the request and response types that `@scope/types` is generated from. A layer with two jobs cannot be tested alone. |
| Inside a slice | `router → service → repository`. Never backwards, because a repository that calls a service hides a second rule behind the query. |
| Across slices | `service → service` only. A domain never touches another domain's `repository` or imports its `models` to reuse a shape: duplicate the DTO. `11_conventions.md` § Scope says why. |
| Domain names | Nouns of ownership, never activities and never UI navigation labels. `catalog/`, `orders/`, `access/`; not `build/`, `sync/`, `ingest/`. Test: an activity says what the code does this quarter; an ownership noun says what it is responsible for permanently. A pipeline that builds a catalog lives in `catalog/`. |
| Domains ≠ navigation | The UI groups by workflow; the backend by ownership. Two nav groups may map to one domain. The mapping is a recorded decision in `AGENTS.md`, never an implicit mirror. |
| Ambiguous placement | A `dashboard` that aggregates everything, an `images` feature two domains use: put it somewhere defensible and record the one-line why. |
| Domain-shared code | At the domain root (`app/<domain>/`), not in `core/`. `core/` is for code every domain uses. Code lives at the lowest level that contains all its consumers. |
| Routers | One aggregator `router.py` per domain; `main.py` mounts one router per domain. Adding a feature touches the domain router, not the entrypoint. |
| Two backends | Never share a models or ORM package. Each declares its own DTOs; the schema is the only shared contract. |
| Reconcile in the same milestone | When the domain model settles or changes, move the folders then. Batch moves into a window where churn already happens; never one folder per PR across months. |

Providers of one kind (LLMs, payment gateways, storage backends) follow the adapter pattern: `modules/<provider>/` behind one `base.py` contract, one canonical output shape, and engine code that never names a provider, because a provider swap is then one folder and no engine test changes. This paragraph is the home of the rule; `07_security.md` adds the key-handling rules for AI providers and `11_conventions.md` points here.

## Serving

Dev uses one reload workflow per service. Python can use `uvicorn --reload`; the Rust workflow is defined in `08_ctl.md` under Controllers and Rust development. Production does not run development watchers.

| Language | Production model |
|---|---|
| Python | gunicorn with uvicorn workers. `workers = (2 × cores) + 1` as a start, fewer for I/O-bound async apps; measure. Recycling `--max-requests 1000 --max-requests-jitter 100` bounds leaks and the jitter prevents a synchronised restart storm. `--timeout 60 --graceful-timeout 30 --keep-alive 5`. `--preload` in a container (you redeploy the image anyway). All in `gunicorn.conf.py` beside `pyproject.toml`, values from the environment (`WEB_CONCURRENCY`). The template does not carry this file; write it per project. The Dockerfile `CMD` is gunicorn; `--reload` never ships. |
| Rust | One process, Tokio threads. No workers, no recycling: a leak is fixed, not restarted around. Scale by replicas. Graceful shutdown on `SIGTERM` (`with_graceful_shutdown`). |
| Go | One process, goroutines. Scale by replicas. |
| Node | One process per container. Scale by replicas; never PM2 cluster mode inside a container the orchestrator also replicates. |

Worker count matches the container's CPU limit (`10_production.md`): nine workers on two CPUs is context-switch thrash. Graceful shutdown in every language: stop accepting, drain in-flight, close pools (lifespan hooks), exit 0. `stop_grace_period` in compose ≥ the graceful timeout.

## Migrations

Use SQLx's command-line tool, `sqlx-cli`, for relational database migrations in every project,
whatever the backends' language. Keep SQL under `apps/database/postgres/migrations/`. The migration
image holds `sqlx-cli` alone, one self-contained program in an otherwise empty image of about 11 MB,
so development, tests and production use the same runner, and the host
needs Docker, not a SQLx installation. A Go or Python project runs the same image as a Rust one,
because the image runs SQL files and links no application code. SQLx owns the history table,
`_sqlx_migrations`, and its checksums; do not add another ledger, ORM migration runner or schema
fingerprint protocol.

The image holds no migration. Each run mounts the checkout's `migrations/` folder read-only, so a new
migration needs no build. This skill publishes the image as
`ghcr.io/sidhanthapoddar99/psg-sqlx-migrate`, for amd64 and arm64, from
`images/psg-sqlx-migrate/Dockerfile` in the plugin folder, two levels above the skill folder. Each
version gets its exact tag, such as `0.9.1`, which never moves; `0.9`, `stable` and `latest` move to
each new version. `docker/compose.base.yaml` names the version tag with its digest after it, such as
`0.9.1@sha256:…`, and Docker runs the digest. So that file alone decides what runs and says which
`sqlx-cli` it is: a later publish changes no project, every machine runs the same bytes, and compose
downloads the image once per machine, when it is missing. A plain moving tag such as `stable` would leave
each machine on whatever it pulled first. To move to a newer `sqlx-cli`, put the version and digest that
`stable` names now in the `image:` line
(`docker buildx imagetools inspect ghcr.io/sidhanthapoddar99/psg-sqlx-migrate:stable`), then run
`ctl db migrate check`. Compose's `migrate` service has no `build:`, so no
deploy's image retention lists it. The container runs as the user running `ctl` (`MIGRATE_USER`,
`scripts/common/_images.sh`), so it reads every migration that user can, whatever the umask; when
`ctl` runs as root it runs as `65532`, never as root. Because the files come from the checkout, a
deploy (`TAG=auto` or a pinned tag) refuses to start when the checkout's files under
`MIGRATION_PATHS` are not the deployed commit's, an ignored file in the migrations folder included
(`10_production.md`). A project that keeps Flyway, or another runner, changes the `migrate` service
and `scripts/db/migrate.sh` to run it.

Migrations run in a one-shot Docker container, the `migrate` service, once PostgreSQL is healthy.
`ctl up` runs it before any application starts, and the applications wait for it to exit 0, so a
failed migration starts no application. `ctl dev` runs it through `ctl db migrate up` on every
launch, because a running data core can still lack the checkout's newest file. The first run on a
machine downloads the image, about 3 MB compressed; every later run in any project uses that copy.

Use `ctl db migrate new "description"` to create a file named `<UTC timestamp>_<description>.sql`.
The number before the first `_` is the version: SQLx reads it from the name and applies pending
files in version order. Write the schema or data changes in that file. Use `ctl db migrate` to apply
pending files, `status` to list each file as installed or pending, and `check` to prove the database
applied exactly the checkout's files. These commands do not infer SQL from application source
changes. Applied migrations are immutable: SQLx stores a hash of each applied file and refuses a
database whose file changed, so a correction is a new forward migration. There is no down migration
and no clean; `ctl db migrate down` refuses.

SQLx checks less than Flyway did, so `ctl check` carries the rest as static rules (`08_ctl.md`
§ `ctl check` — the repo contract): each file is named `<version>_<description>.sql` with a version no other file has, a
file on the default branch is never changed or deleted, and a new file sorts after every file on the
default branch. The last rule stands in for an out-of-order guard: SQLx applies any pending file
whatever its version, so a file that sorted before an applied one would run late on one database and
in order on another.

Each file runs in its own transaction, with the history row that records it, so a failed file leaves
nothing behind and is never recorded twice. A file whose first line is `-- no-transaction` runs
without one, for a statement PostgreSQL refuses inside a transaction such as
`CREATE INDEX CONCURRENTLY`. Keep such a file to that one statement, because PostgreSQL runs a file
of several statements as one implicit transaction. SQLx records such a file only after it succeeds,
so a failed one runs again from the top on the next run: make it safe to re-run, such as dropping an
index left `INVALID` first. The tool takes no lock between two runs, so run one migration at a time
against a database, as `ctl` does. SQLx's library takes a PostgreSQL advisory lock while it migrates,
and the command-line tool does not; if migrations ever run from two places against one database, such
as two servers deploying to one managed PostgreSQL, add that lock: a small migration program on the
library, or a lock `ctl` holds around the run.

SQLx names its history table, `_sqlx_migrations`, without a schema, so PostgreSQL's search path
decides where it lives. The default path is `"$user", public`: once a migration creates a schema with
the role's name, the next run creates a second, empty history in that schema and applies every file
again. The `migrate` service's `DATABASE_URL`, and the test database's migration with it, therefore
ends in `?options=-c%20search_path%3Dpublic%2C%22%24user%22`, which puts `public` first, as Flyway's
`defaultSchema=public` did. Keep that option on any URL that runs migrations. It is percent-encoded,
so compose never reads `$user` as a variable.

SQLx's checksum is a SHA-384 of the file's bytes, line endings included, where Flyway's ignored
them. `apps/database/postgres/migrations/.gitattributes` holds `*.sql text eol=lf`, so a checkout
with `core.autocrlf` cannot hand the database a file that hashes differently.

Put required extensions and schema initialization in the first migration so a fresh database has
one initialization path. An application never migrates during its own boot, a Rust backend that
links SQLx included: it never calls `sqlx::migrate!()` at startup. Backup, restore and engine
lifecycle remain separate CTL commands using the engine's native tools.

A query that needs a new column requires a migration before it can run. Apply that migration before
preparing or compiling schema-checked queries such as `sqlx::query!`. Test fresh database creation,
repeated application, pending changes, checksum mismatch and failure rollback against disposable
storage. Version records stay inside the database; SQL migration files stay in Git. Do not stamp an
existing nonempty database as current without an explicit adoption plan. Reset only when the user
authorizes it.

A project whose databases Flyway already migrated may keep Flyway: record it in the brief's schema
owner row (`11_conventions.md` § The agent brief), and keep its Flyway runner, its `migrate.sh` and
the Flyway form of the `ctl check` migrations rule, because this template's rule refuses a
`V<version>__<name>.sql` file. Moving such a project to SQLx is its own one-time step on each
database, and the template ships no command for it. The files keep their version and their bytes,
`V<version>__<name>.sql` becoming `<version>_<name>.sql`, which `ctl check` accepts as the one
allowed deletion. Each version Flyway applied gets its row in `_sqlx_migrations`, with SQLx's
checksum of the file, before the first `sqlx migrate run`; without those rows SQLx applies every
file again. Flyway kept its own history in the schema its `defaultSchema` or `schemas` setting named.
The SQLx rows go in `public._sqlx_migrations`, where the pinned search path above looks for them. `ctl db migrate status` and `check` create an empty `_sqlx_migrations` when it is
missing, so the step must accept an empty table.

SQLx does not manage every storage service. Neo4j constraints use the declared `neo4j-init` service;
Redis uses its config file. The apps' S3 bucket is created by the `seaweedfs-init` one-shot
(`apps/database/seaweedfs/init.sh`), never by a SQL migration. Keep those ownership boundaries explicit instead of routing unrelated storage
through the migration image.

Template: `template/apps/database/README.md`, `template/apps/database/postgres/migrations/1_extensions.sql`,
`template/scripts/db/migrate.sh`, the `migrate` service in `template/docker/compose.base.yaml`, and
`MIGRATE_USER` in `template/scripts/common/_images.sh`. The image: `images/psg-sqlx-migrate/Dockerfile`
in the plugin folder, published by `.github/workflows/psg-sqlx-migrate.yml` in the skill's repo.
`2_users.sql` and `3_development_identity.sql` create the users table and the reserved `default`
user. `14_development-sign-in.md` owns their rules.

## Running the engines well

| Engine | Rules that bite |
|---|---|
| Postgres | `POSTGRES_INITDB_ARGS: "--encoding=UTF-8 --locale=C.UTF-8"` or collation drifts between machines. Extensions and roles belong in SQL migrations, following Migrations above. Bind-mount a nested `pgdata/`, not `data/postgres/` itself. `pg_isready` healthcheck; apps `depends_on: service_healthy`. Backups through `ctl db backup` (`pg_dump | gzip`). |
| Redis | `--requirepass` always, dev included. `--appendonly yes --appendfsync everysec`. Streams need `--maxmemory-policy noeviction` or unread events are silently evicted. One instance, db numbers by use: 0 sessions, 1 cache, 2 rate limits, 3 streams, 4 jobs, 15 tests. Healthcheck `redis-cli -a $$REDIS_PASSWORD ping` (`$$` escapes compose). Backup: `BGSAVE` then copy `dump.rdb`, or rsync `appendonlydir/`; `ctl db backup` does both engines. Never a blob in Redis. |
| SQLite | Pragmas on every connection: `journal_mode=WAL`, `busy_timeout=5000`, `foreign_keys=ON` (off by default), `synchronous=NORMAL`. One writer at a time; a web app plus a CLI is fine, N gunicorn workers writing is the Postgres signal. The file lives under `data/sqlite/`. Backup with `.backup`, never a raw copy mid-write. |
| Neo4j | Constraints and indexes in `init.cypher`, idempotent (`IF NOT EXISTS`). Healthcheck a cypher ping. |
| SeaweedFS | `init: true` on the service, always: `weed` runs as process 1 and never reaps a child it did not start, so each process a health check leaves behind (the `timeout` command leaves one every run) stays as a zombie, until `docker exec` into the container fails; production apps reached 90,000 in three days. `ctl check` refuses a health check that runs `timeout` in a service without `init: true`. Only the S3 gateway listens on the network (`-s3.ip.bind=0.0.0.0`); the master, volume and filer APIs check no key, so they bind the container's loopback. One S3 key, `S3_ACCESS_KEY` and `S3_SECRET_KEY`, generated by `ctl setup` and handed in as `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`, which SeaweedFS uses while it has no S3 config file: no file to write, and a new key takes a restart. The health check proves writes are accepted, not only that the process answers: after a restart S3 answers within seconds, but the master refuses writes until it has reloaded its volumes, about 30 s with data, so the check asks the master to look up an absent volume, which answers 503 until it can place writes and 404 after. It bounds each request with `curl --max-time`, never `timeout`, and runs every 2 s while the store starts (`start_interval`, which needs Docker Engine 25 or newer) and every 30 s after. `seaweedfs-init` creates `S3_BUCKET`. The rows in Postgres name the objects, so a backup holds both, taken together: `ctl db backup` refuses while a writer runs, then copies the store cold (`ctl db restore` puts it back). Checked on 4.55: the version pin moves only after the check is seen to turn healthy at the first accepted write. |

## The break-glass console

`manager.py` at the backend root, run by `ctl manage`: operators and platform settings without the web auth flow. It imports the app's loader and `core/security.py`, never a router. Rules: `08_ctl.md`. Template: `template/apps/example-api-python/manager.py`.

## Rust and WASM — opt-in

The release build of a Rust server or WASM module, its profile, `wasm-opt` and the image that builds it, is `16_rust-production.md`. Add this workflow only when a project actually compiles Rust to WebAssembly. The base template installs no WASM target, bindings generator or watcher. Record the target, selected toolchain, required packaging tools and versions, output directory and compatibility contract in that project's `AGENTS.md`, because a browser module and a WASI module need different targets and runtimes.

### Setup and builds

Run tool checks from the crate's working directory after activating the project's tools, so a nested `rust-toolchain.toml` or mise configuration is respected. For a rustup-managed project, identify the selected toolchain with `rustup show active-toolchain`. Verify its target using `rustup target list --installed --toolchain <selected-toolchain>`; install a missing target with `rustup target add --toolchain <selected-toolchain> <target>`. Checking the default toolchain proves nothing about a different toolchain used by the build. Check each packaging tool with its version command before compiling. [Rustup cross-compilation](https://rust-lang.github.io/rustup/cross-compilation.html).

Give the project's CTL worker distinct development and production paths. Development may use `cargo build --profile dev --target <target>`; production explicitly uses `cargo build --release --target <target>` or an approved release-derived profile. Select the toolchain identically in setup and build. Do not let an inherited development-mode flag select production output. Validate the chosen profile and output location before packaging, because successful compilation of a debug artifact is not a release build. Cargo's normal build default is the development profile. [Cargo profiles](https://doc.rust-lang.org/cargo/reference/profiles.html).

### Watching and activation

- Watch only the crate's source, manifests, lockfile and declared build inputs. Exclude generated bindings, output directories, `target`, dependencies and virtual environments so a build cannot trigger itself.
- Debounce bursts of edits and serialize builds. If an edit arrives during a build, schedule one further build after it finishes; never let two builds write the same candidate output.
- Build into a candidate directory. Check the complete artifact set before replacing the last good output. A failed build reports failure while retaining the last good artifacts; it does not announce the new source as active.
- Activate only compatible artifacts. Check the project's declared ABI or protocol version against its consumers. For an incompatible change, coordinate a restart or a project-specific transition; file replacement alone does not make existing browser sessions or server instances compatible.
- Stop the watcher and its owned build process on interruption. Production consumes a completed release artifact and never starts the development watcher.

If the project adds an executable watcher, test burst coalescing, edits during a build, build failure, interruption, retention of the last good artifact and rejection of a development profile on the production path. These tests belong to that opt-in workflow; they do not impose a WASM runtime or document-draining API on other projects.
