"""The migration image itself: the published SQLx image, pulled for real and run against a real PostgreSQL.

Every other CTL regression test runs a recording docker. This one proves what those stand-ins assume about sqlx-cli:
the three outputs `ctl db migrate check` reads (nothing for a current database, `Can apply` lines for
pending files, an error on stdout with a failing exit for a changed or missing applied file), the
transaction behaviour the guide states, and the shape of the image (no shell, no migration inside, a
user that is not root, under 50 MB). The image is the one docker/compose.base.yaml names, downloaded once
when the machine lacks it. CTL_TEST_MIGRATION_IMAGE names another image instead, to prove a new build of
images/psg-sqlx-migrate/Dockerfile before it is published:

    docker build -t psg-sqlx-migrate:candidate plugins/project-setup/images/psg-sqlx-migrate
    CTL_TEST_MIGRATION_IMAGE=psg-sqlx-migrate:candidate pytest tests/ctl/test_migration_image.py

It needs a running Docker and is skipped, with the reason, without one. CTL_TEST_POSTGRES_IMAGE picks the
server image; the template's own pgvector image is a <version> placeholder here. The migrations folders
live under ~/.cache/ctl-test-migration-image (CTL_TEST_MOUNT_DIR), because Docker Desktop shares the
home folder with its VM but not /tmp; each test removes its own.
"""

import json
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import pytest
import yaml

SKILL = Path(__file__).resolve().parents[2]
MIGRATE_SERVICE = yaml.safe_load((SKILL / "template/docker/compose.base.yaml").read_text())["services"]["migrate"]
COMPOSE_IMAGE = MIGRATE_SERVICE["image"]
# The query the migrate service adds to its DATABASE_URL: the search_path that keeps the history in public.
MIGRATE_QUERY = MIGRATE_SERVICE["environment"]["DATABASE_URL"].partition("?")[2]
CANDIDATE = os.environ.get("CTL_TEST_MIGRATION_IMAGE")
DOCKERFILE = SKILL.parents[1] / "images/psg-sqlx-migrate/Dockerfile"
POSTGRES = os.environ.get("CTL_TEST_POSTGRES_IMAGE", "postgres:19-alpine")
MOUNTS = Path(os.environ.get("CTL_TEST_MOUNT_DIR", Path.home() / ".cache/ctl-test-migration-image"))


def docker(*args: str, check: bool = True, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=timeout)
    if check:
        assert result.returncode == 0, f"docker {' '.join(args)}: {result.stdout}{result.stderr}"
    return result


@pytest.fixture(scope="module")
def image() -> str:
    if not shutil.which("docker") or subprocess.run(["docker", "info"], capture_output=True).returncode:
        pytest.skip("Docker is not running, so the real migration image cannot run")
    name = CANDIDATE or COMPOSE_IMAGE
    if docker("image", "inspect", name, check=False).returncode:
        docker("pull", "-q", name, timeout=600)
    return name


@pytest.fixture(scope="module")
def server(image: str):
    """One PostgreSQL on tmpfs, reached by the host name postgres on its own network, as compose does."""
    network = f"ctl-test-migrate-{uuid.uuid4().hex[:8]}"
    docker("network", "create", network)
    container = docker("run", "-d", "--rm", "--network", network, "--network-alias", "postgres",
                       "--memory", "1g", "--cpus", "2", "--tmpfs", "/var/lib/postgresql:rw,size=512m",
                       "-e", "POSTGRES_USER=t", "-e", "POSTGRES_PASSWORD=p", "-e", "POSTGRES_DB=d",
                       POSTGRES, "-c", "fsync=off", timeout=600).stdout.strip()
    try:
        for _ in range(300):
            if docker("exec", container, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "t", "-d", "d",
                      check=False).returncode == 0:
                break
        else:
            pytest.fail("the test PostgreSQL never became ready")
        yield {"network": network, "container": container}
    finally:
        docker("rm", "-f", container, check=False)
        docker("network", "rm", network, check=False)


class Database:
    """A database of its own on the shared server, and a migrations folder of its own."""

    def __init__(self, server: dict, image: str, folder: Path) -> None:
        self.server, self.image, self.folder = server, image, folder
        self.name = f"m_{uuid.uuid4().hex[:12]}"
        self.folder.mkdir(mode=0o755)
        self.folder.chmod(0o755)
        self.sql(f"CREATE DATABASE {self.name}", database="d")

    def put(self, name: str, text: str) -> None:
        path = self.folder / name
        path.write_text(text)
        path.chmod(0o644)

    def sql(self, statement: str, database: str | None = None) -> str:
        return docker("exec", self.server["container"], "psql", "-At", "-v", "ON_ERROR_STOP=1", "-U", "t",
                      "-d", database or self.name, "-c", statement).stdout.strip()

    def migrate(self, *args: str, mount: list[str] | None = None, url: str | None = None):
        mount = mount if mount is not None else [
            "--mount", f"type=bind,source={self.folder},target=/migrate/migrations,readonly"]
        return docker("run", "--rm", "--memory", "256m", "--cpus", "1", "--network", self.server["network"],
                      "-e", f"DATABASE_URL={url or f'postgresql://t:p@postgres:5432/{self.name}'}",
                      *mount, self.image, *args, check=False)


@pytest.fixture
def db(server: dict, image: str):
    MOUNTS.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp(prefix="test-", dir=MOUNTS))
    try:
        yield Database(server, image, home / "migrations")
    finally:
        shutil.rmtree(home, ignore_errors=True)


def test_the_image_holds_only_sqlx_as_a_user_that_is_not_root(image: str) -> None:
    info = docker("image", "inspect", image, "--format", "{{.Size}} {{.Config.User}} {{json .Config.Entrypoint}}")
    size, user, entrypoint = info.stdout.split()
    assert int(size) < 50 * 1024 * 1024
    assert user == "65532:65532"
    assert entrypoint == '["/sqlx","migrate"]'
    assert docker("run", "--rm", "--entrypoint", "/bin/sh", image, "-c", "true", check=False).returncode != 0
    version = re.search(r"^ARG SQLX_VERSION=(\S+)$", DOCKERFILE.read_text(), re.M).group(1)
    assert docker("run", "--rm", "--entrypoint", "/sqlx", image, "--version").stdout.strip() == f"sqlx-cli {version}"


def test_the_published_image_serves_amd64_and_arm64(image: str) -> None:
    if CANDIDATE:
        pytest.skip("CTL_TEST_MIGRATION_IMAGE names a local build, which has one platform")
    listing = docker("buildx", "imagetools", "inspect", COMPOSE_IMAGE, "--format", "{{json .Manifest}}", timeout=120)
    platforms = {f"{m['platform']['os']}/{m['platform']['architecture']}"
                 for m in json.loads(listing.stdout)["manifests"]}
    assert {"linux/amd64", "linux/arm64"} <= platforms


def test_the_pin_is_its_version_tag_and_the_newest_stable(image: str) -> None:
    """The version tag never moves, so it must name the pinned digest; stable must too, or new projects start behind."""
    if CANDIDATE:
        pytest.skip("CTL_TEST_MIGRATION_IMAGE names a local build, which the registry has not tagged")
    name, pinned = COMPOSE_IMAGE.split("@")
    repository, version = name.rsplit(":", 1)

    def registry_digest(tag: str) -> str:
        listing = docker("buildx", "imagetools", "inspect", f"{repository}:{tag}", "--format", "{{json .Manifest}}", timeout=120)
        return json.loads(listing.stdout)["digest"]

    assert registry_digest(version) == pinned, f"{repository}:{version} names another image than the pinned digest"
    assert registry_digest("stable") == pinned, \
        "stable has moved on: put its version and digest in the migrate service's image line in docker/compose.base.yaml"


def test_the_callers_own_user_reads_what_the_default_user_cannot(db: Database) -> None:
    """ctl runs the container as its caller (MIGRATE_USER), so a strict umask cannot hide the files."""
    volume = f"ctl-test-migrate-{uuid.uuid4().hex[:8]}"
    docker("volume", "create", volume)
    try:
        docker("run", "--rm", "-v", f"{volume}:/m", "--entrypoint", "sh", POSTGRES, "-c",
               "echo 'CREATE TABLE owned (id int);' > /m/10_owned.sql && chown -R 4321:4321 /m "
               "&& chmod 700 /m && chmod 600 /m/10_owned.sql")
        mount = ["-v", f"{volume}:/migrate/migrations:ro"]
        assert db.migrate("run", mount=mount).returncode != 0                      # the image's default user
        owner = db.migrate("run", mount=["--user", "4321:4321", *mount])           # the files' own user
        assert owner.returncode == 0, owner.stdout + owner.stderr
        assert db.sql("SELECT to_regclass('owned') IS NOT NULL") == "t"
    finally:
        docker("volume", "rm", "-f", volume, check=False)


def test_a_fresh_database_gets_every_file_and_a_repeat_does_nothing(db: Database) -> None:
    db.put("10_start.sql", "CREATE TABLE a (id int);\n")
    db.put("20_add_users.sql", "CREATE TABLE b (id int);\n")
    result = db.migrate("run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert db.sql("SELECT string_agg(version || ':' || description, ',' ORDER BY version) "
                  "FROM _sqlx_migrations WHERE success") == "10:start,20:add users"
    repeat = db.migrate("run")
    assert (repeat.returncode, repeat.stdout) == (0, "")
    info = db.migrate("info")
    assert info.returncode == 0 and info.stdout.count("installed") == 2


def test_the_history_stays_in_public_when_a_migration_creates_a_schema_named_like_the_role(db: Database) -> None:
    """PostgreSQL's default search_path is "$user", public. Once a migration creates a schema named like the
    role, sqlx's unqualified CREATE TABLE IF NOT EXISTS _sqlx_migrations makes a second, empty history there,
    and the next run applies every file again. The migrate service's search_path keeps the history in public."""
    assert "search_path" in MIGRATE_QUERY, "the migrate service's DATABASE_URL pins no search_path"
    db.put("1_schema.sql", "CREATE SCHEMA t;\n")   # t is the server's role
    db.put("2_items.sql", "CREATE TABLE public.items (id int);\n")
    pinned = f"postgresql://t:p@postgres:5432/{db.name}?{MIGRATE_QUERY}"
    first = db.migrate("run", url=pinned)
    assert first.returncode == 0, first.stdout + first.stderr
    repeat = db.migrate("run", url=pinned)
    assert (repeat.returncode, repeat.stdout) == (0, ""), repeat.stdout + repeat.stderr
    histories = "SELECT string_agg(schemaname || '.' || tablename, ',' ORDER BY schemaname) FROM pg_tables WHERE tablename = '_sqlx_migrations'"
    assert db.sql(histories) == "public._sqlx_migrations"
    # Without the pin the same database fails: the trap is real, so the pin is what passes above.
    assert db.migrate("run").returncode != 0
    assert db.sql(histories) == "public._sqlx_migrations,t._sqlx_migrations"


def test_the_test_database_migrates_with_the_same_search_path_as_the_migrate_service() -> None:
    worker = (SKILL / "template/scripts/test/_test-database.sh").read_text()
    assert MIGRATE_QUERY and f"$TEST_DATABASE_TEMPLATE?{MIGRATE_QUERY}\"" in worker


def test_the_dry_run_prints_what_ctl_db_migrate_check_reads(db: Database) -> None:
    """migrate.sh check accepts only an empty report or `Can apply ` lines; anything else fails it."""
    db.put("10_start.sql", "CREATE TABLE a (id int);\n")
    assert db.migrate("run").returncode == 0
    current = db.migrate("run", "--dry-run")
    assert (current.returncode, current.stdout.strip()) == (0, "")
    db.put("30_add_projects.sql", "CREATE TABLE c (id int);\n")
    pending = db.migrate("run", "--dry-run")
    assert pending.returncode == 0
    assert re.fullmatch(r"Can apply 30/migrate add projects \(\S+\)", pending.stdout.strip()), pending.stdout
    assert db.sql("SELECT to_regclass('c') IS NULL") == "t"


@pytest.mark.parametrize("change", ["changed", "missing"])
def test_a_changed_or_missing_applied_file_fails_the_dry_run_with_its_error_on_stdout(db: Database, change: str) -> None:
    db.put("10_start.sql", "CREATE TABLE a (id int);\n")
    db.put("20_next.sql", "CREATE TABLE b (id int);\n")
    assert db.migrate("run").returncode == 0
    if change == "changed":
        db.put("10_start.sql", "CREATE TABLE a (id bigint);\n")
    else:
        (db.folder / "20_next.sql").unlink()
    result = db.migrate("run", "--dry-run")
    assert result.returncode != 0
    assert "previously applied but" in result.stdout   # stdout: check prints its captured report back
    info = db.migrate("info")
    assert info.returncode == 0   # info exits 0 even here, which is why check never uses it


def test_a_failed_file_leaves_nothing_and_no_history_row(db: Database) -> None:
    db.put("10_bad.sql", "CREATE TABLE d (id int);\nSELECT 1/0;\n")
    assert db.migrate("run").returncode != 0
    assert db.sql("SELECT to_regclass('d') IS NULL") == "t"
    assert db.sql("SELECT count(*) FROM _sqlx_migrations") == "0"
    db.put("10_bad.sql", "CREATE TABLE d (id int);\n")
    assert db.migrate("run").returncode == 0


def test_a_no_transaction_file_runs_create_index_concurrently(db: Database) -> None:
    db.put("10_start.sql", "CREATE TABLE a (id int);\n")
    db.put("20_index.sql", "-- no-transaction\nCREATE INDEX CONCURRENTLY a_id ON a (id);\n")
    result = db.migrate("run")
    assert result.returncode == 0, result.stdout + result.stderr
    assert db.sql("SELECT count(*) FROM pg_indexes WHERE indexname = 'a_id'") == "1"


def test_a_file_name_without_a_version_is_refused_and_nothing_runs(db: Database) -> None:
    db.put("first_start.sql", "CREATE TABLE e (id int);\n")
    result = db.migrate("run")
    assert result.returncode != 0
    assert "first_start.sql" in result.stdout
    assert db.sql("SELECT to_regclass('e') IS NULL") == "t"


def test_no_mounted_folder_is_an_error_never_a_run_that_applies_nothing(db: Database) -> None:
    result = db.migrate("run", mount=[])
    assert result.returncode != 0
    assert "resolving migrations" in result.stdout


def test_an_unreadable_file_is_an_error_naming_it(db: Database) -> None:
    # A Docker volume, because Docker Desktop shares host files readable whatever their mode.
    volume = f"ctl-test-migrate-{uuid.uuid4().hex[:8]}"
    docker("volume", "create", volume)
    try:
        docker("run", "--rm", "-v", f"{volume}:/m", "--entrypoint", "sh", POSTGRES, "-c",
               "echo 'SELECT 1;' > /m/10_secret.sql && chmod 600 /m/10_secret.sql && chmod 755 /m")
        result = db.migrate("run", mount=["-v", f"{volume}:/migrate/migrations:ro"])
        assert result.returncode != 0
        assert "10_secret.sql" in result.stdout
        # sqlx reads every file before it connects, so the database is not even given its history table
        assert db.sql("SELECT to_regclass('_sqlx_migrations') IS NULL") == "t"
    finally:
        docker("volume", "rm", "-f", volume, check=False)


def test_tls_is_compiled_in(db: Database) -> None:
    db.put("10_start.sql", "SELECT 1;\n")
    result = db.migrate("run", url=f"postgresql://t:p@postgres:5432/{db.name}?sslmode=require")
    assert result.returncode != 0
    # sqlx built without TLS fails with "built without TLS support enabled" instead
    assert "server does not support TLS" in result.stdout, result.stdout
