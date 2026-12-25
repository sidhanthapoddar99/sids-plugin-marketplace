"""The database fixtures of the api's tests.

fastgate's PostgreSQL service (`.fastgate/resources/database.yaml` with `pg.sh`) prepares one
throwaway server with the migrated database `start_data` and exports `ADMIN_URL`. The test group
passes `env: { DATABASE_URL: "{ADMIN_URL}" }`, and this session fixture clones `start_data` once per
pytest-xdist worker owned by the plain `tests` login, then drops it when the worker exits.
"""

import asyncio
import os
import re
import uuid
from collections.abc import AsyncIterator, Iterator
from urllib.parse import urlsplit, urlunsplit

import asyncpg
import pytest


def worker_database_name(worker: str, suffix: str) -> str:
    """A unique database name for one pytest-xdist worker, or fail on an unexpected worker name."""
    if worker != "master" and not re.fullmatch(r"gw\d+", worker):
        pytest.fail(f"unexpected pytest-xdist worker name: {worker!r}", pytrace=False)
    return f"test_{worker}_{suffix}"


def worker_database_url(admin_url: str, db_name: str) -> str:
    """Point `admin_url` at `db_name` using the plain `tests` login (no superuser)."""
    parts = urlsplit(admin_url)
    password = f":{parts.password}" if parts.password is not None else ""
    port = f":{parts.port}" if parts.port is not None else ""
    host = parts.hostname or "127.0.0.1"
    netloc = f"tests{password}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, f"/{db_name}", parts.query, ""))


async def connect(url: str) -> asyncpg.Connection:
    """A connection to <url>. A failure fails the test with a message alone, because a traceback
    prints the arguments of asyncpg's frames, and those hold the password."""
    try:
        return await asyncpg.connect(url, timeout=60)
    except Exception as problem:  # any connect failure; its type and message carry no password
        parts = urlsplit(url)
        where = f"{parts.hostname}:{parts.port}{parts.path}"
        reason = f"{type(problem).__name__}: {problem}"
        pytest.fail(f"cannot connect to the test database {where}: {reason}", pytrace=False)


async def _run_admin(admin_url: str, statement: str) -> None:
    connection = await connect(admin_url)
    try:
        await connection.execute(statement)
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def database_url(worker_id: str) -> Iterator[str]:
    """This worker's own migrated database, cloned from `start_data`."""
    admin = os.environ.get("DATABASE_URL", "").strip()
    if not admin:
        pytest.fail(
            'DATABASE_URL is not set. Run this suite with fastgate (database.postgres with '
            'env: { DATABASE_URL: "{ADMIN_URL}" })',
            pytrace=False,
        )
    name = worker_database_name(worker_id, uuid.uuid4().hex)
    asyncio.run(_run_admin(admin, f'CREATE DATABASE "{name}" TEMPLATE start_data OWNER tests'))
    try:
        yield worker_database_url(admin, name)
    finally:
        asyncio.run(_run_admin(admin, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))


@pytest.fixture
async def conn(database_url: str) -> AsyncIterator[asyncpg.Connection]:
    """A connection to this worker's database, inside a transaction the test never commits, so the
    next test sees the migrated schema and nothing an earlier test wrote."""
    connection = await connect(database_url)
    transaction = connection.transaction()
    await transaction.start()
    try:
        yield connection
    finally:
        await transaction.rollback()
        await connection.close()
