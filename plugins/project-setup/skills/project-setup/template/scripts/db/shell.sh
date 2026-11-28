#!/usr/bin/env bash
# db/shell.sh — `ctl db shell <engine>`. The right client inside the running engine container,
# authenticated from .env. Works under ctl dev and ctl up alike (the engines are containers in both).
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"
source "$CTL_ROOT/scripts/common/_runtime.sh"

usage() { print_help "db shell" "Interactive client for one data engine, with .env credentials." \
  'db shell <postgres|redis|neo4j|seaweedfs> [-h]' \
"Targets
  postgres        psql as \$POSTGRES_USER on \$POSTGRES_DB
  redis           redis-cli, authenticated with \$REDIS_PASSWORD
  neo4j           cypher-shell as neo4j with \$NEO4J_PASSWORD
  seaweedfs       weed shell, the cluster's admin console (buckets, volumes, fs.ls)

Options
  -h, --help      show this help"; }

is_help "${1:-}" && { usage; exit 0; }
[[ $# -ge 1 ]] || die "usage: ctl db shell <postgres|redis|neo4j|seaweedfs>"
require_env; require_docker
case "$1" in postgres|redis|neo4j|seaweedfs) ;; *) die "unknown engine '$1' — postgres | redis | neo4j | seaweedfs" ;; esac
runtime_service_running "$1" || die "$1 is not running in the current Compose project"
case "$1" in
  postgres) runtime_exec postgres psql -U "${POSTGRES_USER:-postgres}" -d "${POSTGRES_DB:-postgres}" ;;
  redis)    runtime_exec redis redis-cli ${REDIS_PASSWORD:+-a "$REDIS_PASSWORD"} ;;
  neo4j)    runtime_exec neo4j cypher-shell -u neo4j -p "${NEO4J_PASSWORD:?NEO4J_PASSWORD blank in .env}" ;;
  seaweedfs) runtime_exec seaweedfs weed shell ;;   # its master listens on the container's loopback
  *)        die "unknown engine '$1' — postgres | redis | neo4j | seaweedfs" ;;
esac
