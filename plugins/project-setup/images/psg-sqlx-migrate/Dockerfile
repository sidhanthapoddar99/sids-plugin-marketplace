# psg-sqlx-migrate: the migration image every project-setup project runs. It holds the SQLx command-line
# tool and nothing else: no migration, no shell, no package manager. Each run mounts the project's
# apps/database/postgres/migrations at /migrate/migrations, read-only, so one downloaded copy serves
# every project and worktree on a machine, and a new migration needs no build.
#
# Published by .github/workflows/psg-sqlx-migrate.yml, for linux/amd64 and linux/arm64, when this file
# changes on main: as ghcr.io/sidhanthapoddar99/psg-sqlx-migrate:<SQLX_VERSION>, a tag that never moves,
# and as <major.minor>, stable and latest, which move to each new version. A version already published is
# never built again, so a change here ships only with a new SQLX_VERSION. A project's compose file names
# the version tag with its digest after it, so a later publish never changes what a project runs.
#
# The versions were the current releases when this file was last updated, not a requirement: move them
# to the current stable release. The Rust image names a minor line, because any patch of it builds the
# same tool. SQLX_VERSION is exact, because it is the published tag and `ctl db migrate check` reads the
# tool's output; tests/ctl/test_migration_image.py proves that output for this file, so run it before
# publishing a new version.
ARG SQLX_VERSION=0.9.1
FROM rust:1.100-alpine AS build
ARG SQLX_VERSION
# Postgres only, with rustls for a server that requires TLS; its root certificates are compiled in, so
# the image needs no certificate files. No sqlx.toml support, so no file can change how migrations
# resolve or which table holds their history. Rust on Alpine links the program statically against
# musl, so it runs with no system library at all.
RUN cargo install sqlx-cli --version "$SQLX_VERSION" --locked --no-default-features --features postgres,rustls \
    --root /out

# An empty base: the one program.
FROM scratch
COPY --from=build /out/bin/sqlx /sqlx
# A user that is not root, for a bare docker run. ctl runs the container as its caller's own user
# instead (MIGRATE_USER), so it reads every migration the caller can, whatever the umask.
USER 65532:65532
WORKDIR /migrate
# A program that cannot start in this image fails the build, not a project's first migration.
RUN ["/sqlx", "--version"]
# DATABASE_URL names the database. `run` applies the pending files, each in its own transaction.
ENTRYPOINT ["/sqlx", "migrate"]
CMD ["run"]
