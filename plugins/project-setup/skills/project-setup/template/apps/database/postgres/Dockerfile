# The migration image: the SQLx command-line tool and this project's SQL files, nothing else.
# ctl builds it on the machine that runs it. The first build compiles sqlx-cli, which takes a few
# minutes; Docker keeps that layer, so a later build that only adds a migration compiles nothing.
# The same image migrates every database whatever the backends' language: ctl db migrate, Compose's
# migrate one-shot and the test database (scripts/test/_test-database.sh) all run it.
FROM rust:1.100.0-slim-trixie AS build
# Postgres only, with rustls for a server that requires TLS. No sqlx.toml support, so no file in
# the image can change how migrations resolve or which table holds their history.
RUN cargo install sqlx-cli --version 0.9.1 --locked --no-default-features --features postgres,rustls \
    --root /out

FROM debian:13.8-slim
COPY --from=build /out/bin/sqlx /usr/local/bin/sqlx
RUN useradd --system --no-create-home --shell /usr/sbin/nologin migrate
USER migrate
# sqlx reads ./migrations by default, so the files sit under the working directory.
WORKDIR /migrate
COPY migrations ./migrations
# An image whose binary cannot start fails to build, not on its first deploy.
RUN ["sqlx", "--version"]
# DATABASE_URL names the database. `run` applies the pending files, each in its own transaction.
ENTRYPOINT ["sqlx", "migrate"]
CMD ["run"]
