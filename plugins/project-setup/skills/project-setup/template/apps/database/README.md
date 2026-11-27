# Database ownership

Relational schema changes are SQL migrations, applied by the SQLx command-line tool whatever
the backends' language. The migration `Dockerfile` pins the tool and compiles it into an image of
about 11 MB that holds nothing else; no host CLI is needed. Each run mounts `postgres/migrations/`
read-only, so every project on the machine with the same `Dockerfile` shares one image, and a new
migration needs no build. `ctl` builds the image only when it is missing, and runs it as your own
user, so it reads every migration you can.

| Folder | Holds | Applied by |
|---|---|---|
| `postgres/` | SQL in `migrations/`, named `<version>_<description>.sql`, and the migration `Dockerfile` with its `.dockerignore` | `ctl db migrate` and Compose's `migrate` one-shot |
| `neo4j/` | `init.cypher` constraints and indexes | `neo4j-init` one-shot |
| `redis/` | `redis.conf` | mounted by Compose |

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
