#!/usr/bin/env bash
# db/migrate-test.sh — build fastgate's test template with the migration image production runs.
#
# fastgate runs it as `build-template` of a [database.<name>] table in fastgate.toml:
#   schemas = ["app"]
#   inputs = ["apps/database/postgres/migrations/*.sql", "scripts/db/migrate-test.sh", "docker/compose.base.yaml"]
#   build-template = ["bash", "scripts/db/migrate-test.sh"]
#   build-env = { DATABASE_URL = "{url}", DATABASE_CONTAINER = "{container}" }
# fastgate starts the server, hands this script the URL of an empty database and the server's
# container, and copies the result for the tests. It makes the schema itself and renames it in each
# copy, so name one of your own: `public` is refused, because PostgreSQL already has it. Migrations
# that name no schema land in it through the URL's search path; one that writes `public.` does not
# fit this suite.
#
# The migration container joins the server's own network, because Docker Desktop does not forward a
# port Docker picked to another container. fastgate builds as a superuser, so a migration's
# CREATE EXTENSION works as it does on the project's own image.
#
# It reads no .env: fastgate clears the environment, and the test server has nothing to do with it.
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.."
MIGRATIONS=apps/database/postgres/migrations COMPOSE=docker/compose.base.yaml
die() { printf '✗ %s\n' "$*" >&2; exit 1; }

[[ ${DATABASE_URL:-} =~ ^postgres(ql)?://[^@]+@([^/@]+)/ ]] && [[ -n ${DATABASE_CONTAINER:-} ]] \
  || die "DATABASE_URL and DATABASE_CONTAINER are what fastgate gives build-template; run this through fastgate"
host=${BASH_REMATCH[2]}
compgen -G "$MIGRATIONS/*.sql" >/dev/null || die "$MIGRATIONS holds no migration, so there is no schema to build"
image=$(awk '/^  migrate:/{f=1; next} /^  [^ ]/{f=0} f && $1 == "image:" {print $2; exit}' "$COMPOSE")
[[ -n $image && $image != *'<'* ]] || die "$COMPOSE names no image for the migrate service"

docker run --rm --network "container:$DATABASE_CONTAINER" --user "$(id -u):$(id -g)" \
  --mount "type=bind,source=$PWD/$MIGRATIONS,target=/migrate/migrations,readonly" \
  -e DATABASE_URL="${DATABASE_URL/@$host/@127.0.0.1:5432}" "$image" run
