#!/usr/bin/env bash
# db/backup.sh — `ctl db backup`. Dump the data core into ${BACKUP_DIR}/<timestamp>/ (.env):
# postgres → pg_dump (custom format), redis → SAVE + copy dump.rdb, neo4j → cypher export of the
# constraints/indexes only (a full neo4j dump needs the database stopped — see TODO), seaweedfs → a
# cold tar of its store. The rows name the objects, so a dump without the matching objects restores
# rows that point at files that are not there: it is not a recoverable backup.
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"
source "$CTL_ROOT/scripts/common/_runtime.sh"
source "$CTL_ROOT/scripts/common/_paths.sh"
source "$CTL_ROOT/scripts/common/_process.sh"
source "$CTL_ROOT/scripts/db/_writers.sh"

usage() { print_help "db backup" "Dump every data engine into a timestamped folder." \
  'db backup [--no-objects] [-h]' \
"Options
  --no-objects    skip the SeaweedFS copy, and with it the writer check: the folder then holds rows
                  without their objects, which is not a recoverable backup
  -h, --help      show this help

Writes \${BACKUP_DIR}/<YYYYmmdd-HHMMSS>/{postgres.dump, redis.rdb, neo4j-schema.cypher, seaweedfs.tar}
(BACKUP_DIR from .env; the template derives it as \${LOGS_DIR}/backups under BASE_DIR).
With seaweedfs in the data core it refuses while api, engine or a ctl dev process runs, so the
objects match the dump, and stops seaweedfs for the copy, then starts it again.
Restore with: ctl db restore <that folder>." \
"TODO: a full neo4j dump (neo4j-admin database dump) needs the container stopped; not automated here."; }

is_help "${1:-}" && { usage; exit 0; }
objects=1
while (( $# )); do case "$1" in
  --no-objects) objects=0; shift ;;
  *) die "unknown argument: $1 (ctl db backup takes --no-objects)" ;;
esac; done
require_env; require_docker
resolve_storage_dirs
has() { printf '%s\n' "${DATA_SVCS[@]}" | grep -qx "$1"; }
has seaweedfs || objects=0
# Checked before the dump, so nothing writes between the dump and the object copy.
(( ! objects )) || require_writers_stopped "a backup that copies SeaweedFS (or skip the copy: --no-objects)"
dest="$BACKUP_DIR/$(date +%Y%m%d-%H%M%S)"; mkdir -p -- "$dest"

if has postgres; then
  step "pg_dump → $dest/postgres.dump"
  dc exec -T postgres pg_dump -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" -Fc > "$dest/postgres.dump"
  ok "postgres"
fi
if has redis; then
  step "redis SAVE → $dest/redis.rdb"
  dc exec -T redis redis-cli ${REDIS_PASSWORD:+-a "$REDIS_PASSWORD"} SAVE >/dev/null
  redis_id=$(dc ps -q redis)
  [[ -n $redis_id && $redis_id != *$'\n'* ]] || die "expected one running Redis container in the current Compose project"
  docker cp "$redis_id:/data/dump.rdb" "$dest/redis.rdb"
  ok "redis"
fi
if has neo4j; then
  step "neo4j schema → $dest/neo4j-schema.cypher"
  dc exec -T neo4j cypher-shell -u neo4j -p "${NEO4J_PASSWORD:?}" --format plain "SHOW CONSTRAINTS YIELD createStatement RETURN createStatement" \
    | sed '1d; s/^"//; s/"$//' > "$dest/neo4j-schema.cypher"
  ok "neo4j (schema only)"
fi
if (( objects )); then
  # A cold copy: nothing writes /data while tar reads it. A one-off container with seaweedfs's volume
  # streams the tar to a file here, and the archive must list before the backup counts.
  step "seaweedfs: stop, tar its store → $dest/seaweedfs.tar, start"
  copy() { dc run --rm --no-deps -T --entrypoint tar seaweedfs -C /data -cf - . > "$dest/seaweedfs.tar" && tar -tf "$dest/seaweedfs.tar" > /dev/null; }
  seaweedfs_cold copy || die "the SeaweedFS copy at $dest/seaweedfs.tar failed or does not read; the backup is incomplete"
  ok "seaweedfs"
elif has seaweedfs; then
  warn "SeaweedFS was not copied (--no-objects): this folder's rows name objects it does not hold, so it is not a recoverable backup"
fi
# The deploy record names the commit this data matches, so ctl db restore can put it back with the data.
if [[ -f $(deploy_record_file) ]]; then
  cp -- "$(deploy_record_file)" "$dest/deployed-commit"
  ok "deploy record"
fi
ok "backup at $dest ($(du -sh "$dest" | cut -f1))"
