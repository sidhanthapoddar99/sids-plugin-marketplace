"""Each pytest-xdist worker gets a database of its own owned by the plain `tests` login."""

from urllib.parse import urlsplit

import asyncpg
import pytest
from conftest import worker_database_name, worker_database_url


async def test_this_worker_reads_its_own_database(
    conn: asyncpg.Connection, database_url: str
) -> None:
    expected = urlsplit(database_url).path.lstrip("/")
    assert await conn.fetchval("SELECT current_database()") == expected
    assert await conn.fetchval("SELECT current_user") == "tests"


@pytest.mark.parametrize("worker", ["master", "gw0", "gw12"])
def test_valid_worker_names_get_a_database_name(worker: str) -> None:
    assert worker_database_name(worker, "abc123") == f"test_{worker}_abc123"


@pytest.mark.parametrize("worker", ["gwx", "", "other"])
def test_an_unexpected_worker_name_fails(worker: str) -> None:
    with pytest.raises(pytest.fail.Exception, match="unexpected pytest-xdist worker name"):
        worker_database_name(worker, "abc123")


def test_worker_url_switches_to_the_tests_login_and_copy_name() -> None:
    admin = "postgres://postgres:secret@127.0.0.1:54321/app"
    assert (
        worker_database_url(admin, "test_gw0_abc123")
        == "postgres://tests:secret@127.0.0.1:54321/test_gw0_abc123"
    )
