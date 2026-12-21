"""The database fixtures of the api's tests.

The project's fastgate resource file gives each pytest-xdist worker a migrated database of its own and
removes it when the run ends. Its commands set TEST_WORKER_DATABASE_URLS: one URL per worker, in
worker order, separated by spaces. Each URL's search path finds the app's tables, because the tests
name them without a schema.
"""

import os
import re
from collections.abc import AsyncIterator
from urllib.parse import urlsplit

import asyncpg
import pytest


def worker_index(worker: str, servers: int) -> int:
    """The entry worker gw<n> takes in TEST_WORKER_DATABASE_URLS. A run without workers takes the
    first. Any other name or a missing entry fails, because a guess shares another worker's rows."""
    index = 0 if worker == "master" else int(worker[2:]) if re.fullmatch(r"gw\d+", worker) else -1
    if not 0 <= index < servers:
        pytest.fail(
            f"no test database for {worker}: TEST_WORKER_DATABASE_URLS lists {servers}. "
            "Run this suite with fastgate, whose resource file sets it",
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


@pytest.fixture(scope="session")
def database_url(worker_id: str) -> str:
    """This worker's own migrated database. Read it here, never at import."""
    urls = os.environ.get("TEST_WORKER_DATABASE_URLS", "").split()
    return urls[worker_index(worker_id, len(urls))]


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
