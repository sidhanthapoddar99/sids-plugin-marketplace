# api — FastAPI

Identity, business logic, everything that writes to Postgres. Owns auth and issues JWTs.

Run from here: `uv sync && uv run uvicorn app.main:app --reload`. Reads the root `.env` (skip-if-set) and `config.yaml`. Run through `ctl dev api` so they are loaded.
Env keys: see `config.yaml`. Test: `fastgate run api`, once fastgate is set up for it (the steps in `.fastgate/fastgate.yaml`). fastgate starts a throwaway PostgreSQL (`database.postgres` with `pg.sh`), and `tests/conftest.py` clones `start_data` for each pytest-xdist worker, so the development database is never touched.

## Layout

```
app/
├── main.py  config.py  db.py    composition · the one loader · the pool
├── core/                        cross-cutting: security, redis, rate limit
├── health/                      /health and /ready
└── <domain>/                    users/ workspaces/ … one slice each
    ├── models.py                request/response schemas (the contract)
    ├── repository.py            SQL; takes a connection, caller owns the transaction
    ├── service.py               the rules; the domain's public surface
    └── router.py                thin HTTP: parse, auth, call, return
tests/                           database tests; a unit test sits beside its file in app/
└── conftest.py                  `database_url`, this worker's own database, and `conn`, rolled back per test
```

`router → service → repository` inside a slice. Across slices, `service → service` only. A backend with a handful of endpoints stays flat (`routes.py`, `models.py`) until the second domain appears.
