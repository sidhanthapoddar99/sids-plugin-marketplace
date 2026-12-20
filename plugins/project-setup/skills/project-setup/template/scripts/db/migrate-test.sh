#!/usr/bin/env bash
# db/migrate-test.sh — build fastgate's test template with the migration image production runs.
#
# fastgate runs it as `build-template` of a [database.<name>] table in fastgate.toml:
#   schemas = ["app"]
#   inputs = ["apps/database/postgres/migrations/*.sql", "scripts/db/migrate-test.sh", "docker/compose.base.yaml"]
#   build-template = ["bash", "scripts/db/migrate-test.sh"]
#   build-env = { DATABASE_URL = "{url}" }
# fastgate starts the server, hands this script the URL of an empty database, and copies the result
# for the tests. It makes the schema itself and renames it in each copy, so name one of your own:
# `public` is refused, because PostgreSQL already has it. Migrations that name no schema land in it
# through the URL's search path; one that writes `public.` does not fit this suite.
#
# Two things need care:
#   The network    Docker Desktop does not forward a port Docker picked to another container, so the
#                  migration container joins the server's own network. The URL's port finds the server.
#   The extensions fastgate builds as an ordinary role, and an extension such as pgvector needs a
#                  superuser. So each extension the migrations name is created first, as the server's
#                  superuser, and the migration's own CREATE EXTENSION IF NOT EXISTS finds it there.
#
# It reads no .env: fastgate clears the environment, and the test server has nothing to do with it.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
MIGRATIONS=apps/database/postgres/migrations COMPOSE=docker/compose.base.yaml
die() { printf '✗ %s\n' "$*" >&2; exit 1; }

[[ ${DATABASE_URL:-} =~ ^postgres(ql)?://[^@]+@([^/@]+):([0-9]+)/([^?]+)(\?.*)?$ ]] \
  || die "DATABASE_URL is not the postgresql:// URL fastgate gives build-template; run this through fastgate"
host="${BASH_REMATCH[2]}:${BASH_REMATCH[3]}" port=${BASH_REMATCH[3]} database=${BASH_REMATCH[4]}
compgen -G "$MIGRATIONS/*.sql" >/dev/null || die "$MIGRATIONS holds no migration, so there is no schema to build"
image=$(awk '/^  migrate:/{f=1; next} /^  [^ ]/{f=0} f && $1 == "image:" {print $2; exit}' "$COMPOSE")
[[ -n $image && $image != *'<'* ]] || die "$COMPOSE names no image for the migrate service"

mapfile -t servers < <(docker ps --filter "publish=$port" --format '{{.ID}}')
(( ${#servers[@]} == 1 )) || die "${#servers[@]} containers publish port $port, so the test server cannot be told apart"
server=${servers[0]}

# The extensions the migrations create, once each. A comment line names none. fastgate sets its own
# role on every session of this database, and SET ROLE NONE goes back to the superuser who signed in.
while IFS= read -r extension; do
  docker exec "$server" sh -c 'exec psql -q -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" \
    -c "SET client_min_messages = warning" -c "SET ROLE NONE" -c "CREATE EXTENSION IF NOT EXISTS \"$2\" SCHEMA \"$3\""' \
    sh "$database" "$extension" "${FASTGATE_DB_SCHEMAS%%[, ]*}" \
    || die "the test server cannot create the extension $extension; does the [database] image carry it?"
done < <(sed 's/--.*//' "$MIGRATIONS"/*.sql | tr '\n' ' ' \
  | grep -oiE 'create[[:space:]]+extension[[:space:]]+(if[[:space:]]+not[[:space:]]+exists[[:space:]]+)?"?[a-z0-9_-]+' \
  | sed -E 's/.*[[:space:]]"?//' | sort -u)

docker run --rm --network "container:$server" --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$PWD/$MIGRATIONS,target=/migrate/migrations,readonly" \
  -e DATABASE_URL="${DATABASE_URL/@$host/@127.0.0.1:5432}" "$image" run
