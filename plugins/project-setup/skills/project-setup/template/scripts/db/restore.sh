#!/usr/bin/env bash
# db/restore.sh — `ctl db restore <dir>`. Load a `ctl db backup` folder back into the running
# engines. Destructive: postgres is dropped and recreated, seaweedfs's store replaced. Asks first.
# Refuses while a writer (db/_writers.sh) is running, because a live writer mid-restore corrupts both.
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"
source "$CTL_ROOT/scripts/common/_runtime.sh"
source "$CTL_ROOT/scripts/common/_paths.sh"
source "$CTL_ROOT/scripts/common/_process.sh"
source "$CTL_ROOT/scripts/db/_writers.sh"

usage() { print_help "db restore" "Load a backup folder back into the data core (asks first)." \
  'db restore <dir> [-y] [-h]' \
"Arguments
  dir             a folder written by ctl db backup; relative paths start at the project root

Options
  -y, --yes       skip the confirmation
  -h, --help      show this help

postgres: drop + recreate \$POSTGRES_DB, pg_restore. redis: copy the rdb in, restart redis.
neo4j: replay the schema file. seaweedfs: replace its store with seaweedfs.tar, with it stopped.
Refuses while api or engine containers or recorded host dev PIDs run.
Requires a readable PostgreSQL custom archive when postgres is enabled. Checks its header and
pg_restore --list before changing any engine; listing does not prove a full restore will succeed."; }

is_help "${1:-}" && { usage; exit 0; }
dir="" yes=0
while (( $# )); do case "$1" in -y|--yes) yes=1; shift ;; -*) die "unknown flag $1" ;; *) [[ -z $dir ]] || die "expected one backup directory"; dir="$1"; shift ;; esac; done
[[ -n $dir && -d $dir ]] || die "usage: ctl db restore <backup dir>"
require_env; require_docker
resolve_storage_dirs
require_writers_stopped restoring
has() { printf '%s\n' "${DATA_SVCS[@]}" | grep -qx "$1"; }
u="${POSTGRES_USER:-postgres}"; db="${POSTGRES_DB:-postgres}"
if has postgres; then
  archive="$dir/postgres.dump"
  [[ -f $archive && -r $archive ]] || die "missing or unreadable PostgreSQL archive: $archive"
  [[ "$(head -c 5 -- "$archive")" == PGDMP ]] || die "expected pg_dump custom format: $archive"
  dc exec -T postgres pg_restore --list < "$archive" > /dev/null
fi
if has seaweedfs; then
  if [[ -f $dir/seaweedfs.tar ]]; then
    tar -tf "$dir/seaweedfs.tar" > /dev/null || die "$dir/seaweedfs.tar does not read as a tar archive"
  else
    warn "$dir holds no seaweedfs.tar, so SeaweedFS keeps its current objects, which may not match the restored rows"
  fi
fi
backup_commit=''
if [[ -e $dir/deployed-commit ]]; then
  backup_commit=$(<"$dir/deployed-commit") || die "cannot read the deploy record in $dir"
  deploy_commit_valid "$backup_commit" || die "$dir/deployed-commit holds no commit, so ctl cannot tell which deploy this data matches"
fi
if (( ! yes )); then
  warn "this REPLACES the current data with $dir"
  confirm "continue" || { say "aborted."; exit 0; }
fi
if has postgres; then
  step "postgres: drop + recreate $db, pg_restore"
  dc exec -T postgres dropdb -U "$u" --if-exists -- "$db"
  dc exec -T postgres createdb -U "$u" -- "$db"
  dc exec -T postgres pg_restore -U "$u" -d "$db" --no-owner < "$dir/postgres.dump"
  ok "postgres"
fi
if has redis && [[ -f $dir/redis.rdb ]]; then
  step "redis: load dump.rdb, restart"
  redis_id=$(dc ps -aq redis)
  [[ -n $redis_id && $redis_id != *$'\n'* ]] || die "expected one Redis container in the current Compose project"
  dc stop redis >/dev/null
  docker cp "$dir/redis.rdb" "$redis_id:/data/dump.rdb"
  dc start redis >/dev/null
  ok "redis"
fi
if has neo4j && [[ -f $dir/neo4j-schema.cypher ]]; then
  step "neo4j: replay schema"
  dc exec -T neo4j cypher-shell -u neo4j -p "${NEO4J_PASSWORD:?}" < "$dir/neo4j-schema.cypher"
  ok "neo4j (schema)"
fi
if has seaweedfs && [[ -f $dir/seaweedfs.tar ]]; then
  step "seaweedfs: replace its store with seaweedfs.tar"
  # A one-off container with seaweedfs's volume empties /data and unpacks the archive as root, so the
  # files keep the owner the archive recorded, the image's seaweed user.
  seaweedfs_cold dc run --rm --no-deps -T --entrypoint sh seaweedfs -c 'find /data -mindepth 1 -delete && tar -xf - -C /data' \
    < "$dir/seaweedfs.tar" || die "restoring seaweedfs failed; its store may be partial — restore this backup again"
  ok "seaweedfs"
fi
# The deploy record follows the data. A backup that carries one names the commit its data matches, so
# that commit and every newer one may deploy. Without one the record stays: only a deploy at or ahead
# of it may start, and that deploy migrates the restored data forward.
if [[ -n $backup_commit ]]; then
  deploy_record "$backup_commit" || exit 1
  ok "deploy record: ${backup_commit:0:8}, the commit this data matches"
elif [[ -f $(deploy_record_file) ]]; then
  say "the backup carries no deploy record, so $(deploy_record_file) stays: deploy that commit or a newer one, which migrates this data forward"
fi
ok "restored from $dir"
