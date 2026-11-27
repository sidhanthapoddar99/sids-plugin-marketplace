# The migration image: the SQLx command-line tool and nothing else. It holds no migration: each run
# mounts the checkout's migrations folder at /migrate/migrations, read-only. So every project and
# worktree on a machine with this same Dockerfile runs one image, and a new migration needs no build.
# ctl names it sqlx-migrate:<SQLX_VERSION>-<hash of this file> (migrate_image_resolve in
# scripts/common/_images.sh), so a changed Dockerfile gets its own image instead of replacing the one
# other projects run. ctl builds it on the machine that runs it, with docker build and only when no
# image has its name (migrate_image_ensure), never through compose. The first build downloads the Rust
# image and compiles sqlx-cli, about a minute on 8 CPUs; after that no ctl verb builds it again.
# The versions were the current releases when the template was last updated, not a requirement: an
# agent that copies or updates the template moves them to the current stable release. The Rust image
# names a minor line, because any patch of it builds the same tool. SQLX_VERSION is exact, because
# `ctl db migrate check` reads sqlx's output and the plugin's tests/ctl/test_migration_image.py proves
# that output for one version: after moving it, run that test with CTL_TEST_MIGRATION_DIR set to this
# folder.
ARG SQLX_VERSION=0.9.1
FROM rust:1.100-alpine AS build
ARG SQLX_VERSION
# Postgres only, with rustls for a server that requires TLS; its root certificates are compiled in, so
# the image needs no certificate files. No sqlx.toml support, so no file can change how migrations
# resolve or which table holds their history. Rust on Alpine links the program statically against
# musl, so it runs with no system library at all.
RUN cargo install sqlx-cli --version "$SQLX_VERSION" --locked --no-default-features --features postgres,rustls \
    --root /out

# An empty base: the one program, with no shell and no package manager.
FROM scratch
COPY --from=build /out/bin/sqlx /sqlx
# A user that is not root, for a bare docker run. ctl runs the container as its caller's own user
# instead (MIGRATE_USER), so it reads every migration the caller can, whatever the umask.
USER 65532:65532
WORKDIR /migrate
# A program that cannot start in this image fails the build, not the first deploy.
RUN ["/sqlx", "--version"]
# DATABASE_URL names the database. `run` applies the pending files, each in its own transaction.
ENTRYPOINT ["/sqlx", "migrate"]
CMD ["run"]
