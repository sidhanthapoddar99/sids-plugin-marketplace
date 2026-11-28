#!/usr/bin/env bash
set -euo pipefail
source "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/../common/_lib.sh"; cd "$CTL_ROOT"
migration_new() {
  local message="$1" slug version directory file
  slug=$(printf '%s' "$message" | tr '[:upper:]' '[:lower:]' | sed -E 's/[^a-z0-9]+/_/g; s/^_+|_+$//g')
  [[ -n $slug ]] || die 'migration description must contain letters or digits'
  version=$(date -u +%Y%m%d%H%M%S)
  directory="$CTL_ROOT/apps/database/postgres/migrations"
  mkdir -p "$directory"
  compgen -G "$directory/${version}_*.sql" >/dev/null && die 'a migration already uses this timestamp; retry in one second'
  file="$directory/${version}_${slug}.sql"
  (set -o noclobber; printf -- '-- %s\n-- Add forward migration SQL here. Do not edit after application.\n' "$slug" > "$file") || return 1
  ok "created $file"
}
usage() { print_help 'db migrate' 'SQLx PostgreSQL migrations.' \
  'db migrate [up|status|check|new "description"] [-h]' \
"Commands
  up (default)    validate and apply pending SQL migrations
  status          list each migration file as installed or pending
  check           verify the database applied exactly the current checkout's migrations
  new description create a timestamped SQL migration without contacting the database

Options
  -h, --help      show this help

The SQLx command-line tool runs in the Compose migration container, reads this checkout's migration
files and connects to PostgreSQL inside Docker. Production runs the same step before starting apps. Changes are forward-only; create a new migration
to reverse an earlier change. This command never resets a database."; }
for arg in "$@"; do is_help "$arg" && { usage; exit 0; }; done
mode=up; positional=()
for arg in "$@"; do
  case "$arg" in -*) die "unknown flag: $arg";; *) positional+=("$arg");; esac
done
if (( ${#positional[@]} )); then mode=${positional[0]}; fi
if [[ $mode == new ]]; then
  (( ${#positional[@]} == 2 )) || die 'usage: ctl db migrate new "description"'
  migration_new "${positional[1]}"
  exit 0
fi
(( ${#positional[@]} <= 1 )) || die "db migrate $mode takes no extra arguments"
case "$mode" in up|status|check) ;; down) die 'Migrations are forward-only; create a new migration to reverse a change';; *) die "unknown migrate command: $mode";; esac
require_env; require_docker
services=$(dc ps --status running --services) || die 'cannot inspect this project database services'
printf '%s\n' "$services" | grep -qx postgres || die 'PostgreSQL is not running for this project; start the data stack first'
# migrator <sqlx migrate subcommand…> — run the migration image against this project's database, with
# this checkout's migration files mounted (docker/compose.base.yaml, service migrate). Compose downloads
# the image when the machine lacks it and prints that on stderr, so the report check reads stays clean.
migrator() {
  local argv=() tty=()
  [[ -t 0 && -t 1 ]] || tty=(-T)
  mapfile -t argv < <(compose_argv -f "$BASE" run --rm --no-deps "${tty[@]}" "$MIGRATE_SERVICE" "$@")
  "${argv[@]}"
}
case "$mode" in
  up)
    # Applying migrations is a deploy's step, so it passes the same rollback guard and moves the same
    # record as ctl up; a later ctl up at an older commit then counts as a rollback. A local build skips both.
    # A build the tag refuses migrates nothing, so it is refused before the record moves.
    problems=$(url_credential_problems)
    [[ -z $problems ]] || { while IFS= read -r problem; do err "$problem"; done <<< "$problems"; die "fix the settings above in .env before migrating"; }
    resolve_storage_dirs || exit 1
    image_tag_buildable || exit 1
    deploy_target=$(deploy_guard) || exit 1
    [[ -z $deploy_target ]] || deploy_record "$deploy_target" || exit 1
    migrator run ;;
  status) migrator info ;;
  check)
    # A dry run applies no migration; it only creates the empty history table when it is missing. It
    # fails on an applied migration whose file is gone or changed, prints "Can apply" for each pending
    # file, and prints nothing for a current database. A folder with no file proves nothing, so it
    # fails too. sqlx prints its error on stdout, so a failed run shows the captured report before
    # ctl's own line, and keeps its exit code. Any other line fails the check: a sqlx that words its
    # report differently would otherwise read as current. tests/ctl/test_migration_image.py proves
    # these three outputs against the real image.
    compgen -G 'apps/database/postgres/migrations/*.sql' >/dev/null \
      || die 'apps/database/postgres/migrations holds no migration, so there is nothing to check'
    report=$(migrator run --dry-run) || {
      rc=$?; [[ -z $report ]] || printf '%s\n' "$report" >&2
      err 'the database history does not match the migration files; see the error above'; exit "$rc"
    }
    unknown=$(printf '%s\n' "$report" | grep -v -e '^Can apply ' -e '^$' || true)
    [[ -z $unknown ]] || {
      printf '%s\n' "$unknown" >&2
      die 'sqlx migrate run --dry-run printed a line ctl does not recognise, so it cannot tell whether migrations are pending; see the line above'
    }
    pending=$(printf '%s\n' "$report" | grep '^Can apply ' || true)
    [[ -z $pending ]] || { printf '%s\n' "$pending" >&2; die 'database migrations are pending; apply them with ctl db migrate up'; }
    ok 'database migrations are current' ;;
esac

# Non-relational storage keeps its own initializer; the migration image handles PostgreSQL only.
if [[ $mode == up && -f apps/database/neo4j/init.cypher && " ${DATA_SVCS[*]} " == *" neo4j "* ]]; then
  source "$CTL_ROOT/scripts/common/_runtime.sh"
  runtime_run neo4j-init
fi
if [[ $mode == up && -f apps/database/seaweedfs/init.sh && " ${DATA_SVCS[*]} " == *" seaweedfs "* ]]; then
  source "$CTL_ROOT/scripts/common/_runtime.sh"
  runtime_run seaweedfs-init
fi
