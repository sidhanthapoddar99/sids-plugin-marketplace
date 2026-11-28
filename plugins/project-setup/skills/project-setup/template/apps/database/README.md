# Database ownership

Relational schema changes are SQL migrations, applied by the SQLx command-line tool whatever
the backends' language. It runs from a published image of about 11 MB that holds nothing else,
`ghcr.io/sidhanthapoddar99/psg-sqlx-migrate`, which `docker/compose.base.yaml` names by its version
and digest, so every machine runs the same bytes; no
host CLI is needed. Each run mounts `postgres/migrations/` read-only, so a new migration needs no
build, and one download serves every project on the machine. It runs as your own user, so it reads
every migration you can.

| Folder | Holds | Applied by |
|---|---|---|
| `postgres/` | SQL in `migrations/`, named `<version>_<description>.sql` | `ctl db migrate` and Compose's `migrate` one-shot |
| `neo4j/` | `init.cypher` constraints and indexes | `neo4j-init` one-shot |
| `redis/` | `redis.conf` | mounted by Compose |
| `seaweedfs/` | `init.sh`, which creates the apps' bucket (`S3_BUCKET`) when it is missing | `seaweedfs-init` one-shot |

`ctl db migrate new "add_projects"` creates one SQL file named for the current UTC time, without
connecting to a database. Write the SQL, then apply it with `ctl db migrate`. Use `status` to list
migrations or `check` to verify currency. The tool connects to PostgreSQL inside the Compose
network. Production applications wait for the migration service; they do not migrate at startup.

Each file runs in its own transaction, with the history row that records it. A file whose first
line is `-- no-transaction` runs without one, for a statement PostgreSQL refuses inside a
transaction such as `CREATE INDEX CONCURRENTLY`. Keep such a file to that one statement, because
PostgreSQL runs a file of several statements as one implicit transaction. A failed one is not
recorded and runs again from the top, so make it safe to re-run: drop an index left `INVALID`
first. SQLx records each version and a SHA-384 of its file's bytes in `_sqlx_migrations`, and
refuses a database whose applied file changed or is gone. `.gitattributes` in `migrations/` keeps
the files' line endings LF on every checkout, because a CRLF copy hashes differently. Correct applied SQL with a new migration; forward-only changes avoid
pretending that every data change can be undone. Backups, restores and explicitly authorized
resets are separate operations.
