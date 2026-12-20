"""The database fixtures of the api's tests.

fastgate starts a PostgreSQL server for each pytest-xdist worker, gives it a migrated database of
its own, and drops it when the run ends. TEST_WORKER_DATABASE_URLS lists one URL per worker, in
worker order. One server per worker, because Docker Desktop forwards only about 175 new connections
a second to one container.
"""

import asyncio
import os
import re
from collections.abc import AsyncIterator
from urllib.parse import quote, urlsplit

import asyncpg
import pytest


def worker_index(worker: str, servers: int) -> int:
    """The entry worker gw<n> takes in TEST_WORKER_DATABASE_URLS. A run without workers takes the
    first. Any other name or a missing entry fails, because a guess shares another worker's rows."""
    index = 0 if worker == "master" else int(worker[2:]) if re.fullmatch(r"gw\d+", worker) else -1
    if not 0 <= index < servers:
        pytest.fail(
            f"no test database for {worker}: TEST_WORKER_DATABASE_URLS lists {servers}. "
            "Run this suite with fastgate, which starts one server per worker",
            pytrace=False,
        )
    return index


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


async def with_search_path(url: str) -> str:
    """<url> with the schema the migrations filled as its search path. fastgate renames that schema
    in every copy, and the one that holds sqlx's history table is it."""
    connection = await connect(url)
    try:
        rows = await connection.fetch(
            "SELECT schemaname FROM pg_tables WHERE tablename = '_sqlx_migrations'"
        )
    finally:
        await connection.close()
    if len(rows) != 1:
        pytest.fail(f"{len(rows)} schemas hold _sqlx_migrations; one was expected", pytrace=False)
    return f"{url.partition('?')[0]}?options={quote('-csearch_path=' + rows[0][0])}"


@pytest.fixture(scope="session")
def database_url(worker_id: str) -> str:
    """This worker's own migrated database. Read it here, never at import."""
    urls = os.environ.get("TEST_WORKER_DATABASE_URLS", "").split()
    return asyncio.run(with_search_path(urls[worker_index(worker_id, len(urls))]))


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
