# The migration image: the SQLx command-line tool and nothing else. It holds no migration: each run
# mounts the checkout's migrations folder at /migrate/migrations, read-only. So every project and
# worktree on a machine with this same Dockerfile runs one image, and a new migration needs no build.
# ctl names it sqlx-migrate:<SQLX_VERSION>-<hash of this file> (migrate_image_resolve in
# scripts/common/_images.sh), so a changed Dockerfile gets its own image instead of replacing the one
# other projects run. ctl builds it on the machine that runs it. The first build downloads the Rust
# image and compiles sqlx-cli, which takes minutes; Docker keeps that step, so later builds take seconds.
ARG SQLX_VERSION=0.9.1
FROM rust:1.100.0-alpine3.24 AS build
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
# A fixed user that is not root. It reads the mounted files, which git checks out readable by everyone.
USER 65532:65532
WORKDIR /migrate
# A program that cannot start in this image fails the build, not the first deploy.
RUN ["/sqlx", "--version"]
# DATABASE_URL names the database. `run` applies the pending files, each in its own transaction.
ENTRYPOINT ["/sqlx", "migrate"]
CMD ["run"]
