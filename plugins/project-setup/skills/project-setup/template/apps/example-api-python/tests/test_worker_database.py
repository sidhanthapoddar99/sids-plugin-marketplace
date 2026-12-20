"""Each pytest-xdist worker gets a database of its own, or fails."""

import os
from urllib.parse import urlsplit

import asyncpg
import pytest
from conftest import worker_index


async def test_this_worker_reads_its_own_database(conn: asyncpg.Connection, worker_id: str) -> None:
    urls = os.environ["TEST_WORKER_DATABASE_URLS"].split()
    own = urls[worker_index(worker_id, len(urls))]
    assert await conn.fetchval("SELECT current_database()") == urlsplit(own).path.lstrip("/")


@pytest.mark.parametrize("worker", ["gw2", "gwx", "", "other"])
def test_a_worker_without_a_server_fails(worker: str) -> None:
    with pytest.raises(pytest.fail.Exception, match="no test database"):
        worker_index(worker, 2)
