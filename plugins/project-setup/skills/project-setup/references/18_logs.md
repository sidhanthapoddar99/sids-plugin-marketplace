# Logs — `logs/`, one folder per kind, and the container log archive

Everything `ctl` and the stack write that is not data goes under `LOGS_DIR`, one folder for each kind of log. This page owns that folder: how it differs from `data/`, which folder each kind of log gets, how long each is kept, and the archive that keeps container logs across a deploy. Other pages point here instead of repeating it.

Template: `LOGS_DIR`, `BACKUP_DIR` and `CONTAINER_LOGS_KEEP_DAYS` in `template/.env.template`, `template/logs/.gitignore`, `resolve_storage_dirs` in `template/scripts/common/_paths.sh`, the storage step of `template/scripts/config/setup.sh`, and `template/scripts/common/_container-logs.sh`.

## `logs/` and `data/`

| Folder | Holds | Setting |
|---|---|---|
| `data/` | Engine state: the bind mounts of PostgreSQL, Redis, Neo4j and SeaweedFS, datasets, uploads, the deploy record. Losing it loses the product's data. | `DATA_DIR=${BASE_DIR}/data` |
| `logs/` | What `ctl` and the stack produce: logs of every kind, process records, deploy transcripts, frozen builds, benchmark results, backups. Losing it loses history, never the product's data. | `LOGS_DIR=${BASE_DIR}/logs` |

They stay apart because they are kept differently. `data/` is what a backup copies and a restore replaces, so a log written there would be backed up, restored over, and counted against the engines' disk. `logs/` can be cleaned, rotated or moved to a cheaper disk on its own.

Both derive from `BASE_DIR`, so one setting moves them. In a checkout `BASE_DIR=.`, and each checkout, a worktree slot included, keeps its own `logs/`. On a server `BASE_DIR` is an absolute path outside the checkout, so logs survive a fresh clone (`10_production.md`). `02_env.md` § Host storage paths owns the path rules, and `ctl check` proves `LOGS_DIR` derives from `BASE_DIR` and that the user running `ctl` can write it.

`logs/.gitignore` is two lines, `**` and `!.gitignore`: git ignores everything in the folder except that file. The rule travels with the folder, so moving `LOGS_DIR` needs no root pattern (`01_layout.md` § Ignore files). `data/.gitignore` is the same.

## One folder per kind

Every kind of log gets its own folder, `$LOGS_DIR/<kind>/`, and nothing is written loose in `logs/`. A folder per kind lets each kind have its own retention, its own reader and its own owner, and a person finds a log by what it is.

| Folder | What writes it | What it holds | Kept |
|---|---|---|---|
| `dev/` | `ctl dev` and the Rust watcher | Each host app's output, `dev-<app>.log`, and each managed process's log, `<name>.log` | Until removed by hand; `ctl clean rust` removes the managed Rust logs |
| `run/` | `ctl dev`, `ctl up --background`, deploys | Process records, `<name>.process/`, with the PID and its start identity, and the locks beside them. Not logs, but the run's own bookkeeping | While the process lives; `ctl stop` handles a stale one |
| `deploy/` | Every deploy (`ctl up` with a deploy `TAG`) | One transcript per deploy, `<UTC YYYYmmdd-HHMMSS>-<tag>.log`, ending in `result: ok` or `result: failed (exit N)` (`08_ctl.md` § Deploy transcripts) | Every one; delete old ones by hand |
| `containers/` | `ctl up`, `ctl down`, `ctl clean` | Each container's own log, copied before compose recreates or removes the container: `<UTC YYYYmmdd-HHMMSS>/<service>.log.gz` (§ The container log archive) | `CONTAINER_LOGS_KEEP_DAYS`, 60 days by default |
| `test_build/` | `ctl build save` | Frozen builds for a person's test pass, `build-<date>-<target>-<name>/` (`10_production.md`) | The newest 5, with `ctl build clean [--keep N]` |
| `perf/` | `ctl gate perf` | Benchmark and load results, `<stamp>-<suite>.json` | Every one |
| `backups/` | `ctl db backup` | `BACKUP_DIR`: one folder per backup, `<timestamp>/`, with the database dump and the object store's copy | Every one; a backup is deleted only on purpose |
| `<service>/` | A service that writes its own log files | Its files, such as nginx's `access.log` and `error.log`, through a bind mount `${LOGS_DIR}/nginx:/var/log/nginx` | The service's own rotation |

A service logs to stdout by default (`10_production.md` § Checklist), and Docker keeps that stream, which the archive below copies. A service that must write files, such as an nginx access log a log shipper reads, gets its own `$LOGS_DIR/<service>/` and a bind mount to it in compose, never a folder under `data/`. Add the folder to the storage step of `scripts/config/setup.sh` so `ctl setup env` creates it, because Docker creates a missing bind-mount source owned by root.

`ctl setup env`, and `ctl setup` with it, creates `dev/`, `run/`, `deploy/`, `containers/`, `test_build/` and `backups/`. `perf/` and a service's folder appear when first used.

## The container log archive

Docker keeps a container's log only as long as the container. `ctl up` recreates every service whose image or config changed, which is every app on a deploy, and `ctl down` and `ctl clean` remove the stack, and each deletes what the old containers wrote. The archive copies them first.

- **When.** `ctl up`, after the build and before the schema one-shots and the `up` that recreate anything, so a deploy keeps the old containers' last lines, including the error that prompted the deploy. `ctl down` and `ctl clean`, before compose removes the containers. `ctl restart` keeps the containers and their logs, so it copies nothing.
- **What.** Every container of the compose project, running or stopped, found by its `com.docker.compose.project` label: an exited one-shot such as `migrate` too, whose output is often the one that matters. Each line keeps Docker's timestamp (`docker logs --timestamps`), stdout and stderr together.
- **Where.** `$LOGS_DIR/containers/<UTC YYYYmmdd-HHMMSS>/<service>.log.gz`, one folder per run. A second or later replica is `<service>-<n>.log.gz`, and a kept `compose run` container is `<service>-run-<id>.log.gz`. Two runs in the same second, such as `ctl down` then `ctl up`, get `-2`, `-3` after the stamp. `ctl up` prints `container logs: N kept in logs/containers/<stamp>`.
- **Only new lines.** A container archived before gives only the lines from its last archived one on, so a deploy that leaves PostgreSQL running does not copy its whole history again. `containers/.since/<container id>` holds that line's timestamp, which Docker wrote, so a host clock that differs from Docker's cannot skip a line. The read includes that line, so a line can appear in two archives, never in none. A run with nothing new leaves no folder.
- **Never fails a deploy.** Each problem is a warning that names what was not kept: no project name, `gzip` missing, Docker unable to list the containers or read one container's log, a folder that cannot be created. The start goes on, because a missing copy of old logs is no reason to stop a release.
- **What it cannot keep.** Docker rotates each container's log at the size the compose file sets (`logging:` in `compose.base.yaml`, 10 MB times 5 files), so lines rotated away between two archives are gone. A logging driver Docker cannot read back, such as `syslog` or `none`, gives a warning for that container. Raise the rotation, or ship logs off the host, when every line must be kept.

### Retention

`CONTAINER_LOGS_KEEP_DAYS` in `.env` sets how long run folders stay: empty is 60 days, and `0` keeps every one. Each archive deletes the run folders older than that, by the time in their name, and the `.since` marks of containers no archive touched in that time; a container whose mark was deleted has its whole log copied next time. It deletes only folders with a run's name, so anything else a person puts in `containers/` stays. A value that is not a whole number deletes nothing and warns, and `ctl check` names it, because a retention that quietly stops working fills a disk.

### Reading an archive

```sh
ls logs/containers/                                   # one folder per run, newest last
zcat logs/containers/20261204-101500/api.log.gz | less
zgrep -h ERROR logs/containers/*/api.log.gz           # one service across every run
```

`ctl logs <service>` still shows the live container's log; the archive holds what the previous containers wrote.

## Adding a kind of log

1. Give it a folder, `$LOGS_DIR/<kind>/`, named for what it holds.
2. Have `scripts/config/setup.sh` create it when a bind mount or a non-root writer needs it to exist first.
3. Decide its retention and write it in the table above: a setting in `.env` grouped with `LOGS_DIR`, a `ctl` prune, or the writer's own rotation.
4. Record a project's own folder in its `AGENTS.md`, so the next audit reads it as a choice, not drift.
