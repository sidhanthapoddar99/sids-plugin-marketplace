"""Exercise setup and conformance checks in isolated generated repositories."""

import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

from test_stack import run_lib, run_worker

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
SETUP = TEMPLATE / "scripts/config/setup.sh"
CHECK = TEMPLATE / "scripts/config/check.sh"


def test_setup_creates_one_file_and_preserves_values_on_rerun(tmp_path: Path) -> None:
    shutil.copy(TEMPLATE / ".env.template", tmp_path)
    (tmp_path / ".mise.toml").write_text('python = "<version>"\n')
    first = run_worker(tmp_path, SETUP)
    assert first.returncode == 1
    assert "toolchains were not installed" in first.stderr
    # .env.template.synced records the template .env matched, so the next run can tell its comments apart.
    assert sorted(path.name for path in tmp_path.glob(".env*")) == [".env", ".env.template", ".env.template.synced"]
    original = (tmp_path / ".env").read_text()
    assert "POSTGRES_PASSWORD= " not in original
    assert "JWT_SIGNING_KEY= " not in original
    assert "# OPENAI_API_KEY=" in original
    assert "DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}" in original
    assert (tmp_path / ".env.template").read_text() == (TEMPLATE / ".env.template").read_text()
    with (tmp_path / ".env.template").open("a") as handle:
        handle.write("NEW_DEBUG_FLAG=0\n")
    second = run_worker(tmp_path, SETUP)
    assert second.returncode == 1
    assert (tmp_path / ".env").read_text() == original + "NEW_DEBUG_FLAG=0\n"
    schema = run_lib(tmp_path, "check_env_schema")
    assert schema.returncode == 0, schema.stderr
    resolved = run_lib(tmp_path, 'require_env; [[ $DATABASE_URL != *\'${\'* && $BACKUP_DIR == ./logs/backups ]]')
    assert resolved.returncode == 0, resolved.stderr


def scaffold_check(root: Path, body: str) -> None:
    (root / "apps/api").mkdir(parents=True)
    (root / "apps/api/config.yaml").write_text("server:\n  port: ${API_PORT}\n")
    (root / ".env.template").write_text(body)
    (root / "AGENTS.md").write_text("# Brief\n")
    (root / "CLAUDE.md").write_text("@AGENTS.md\n")
    (root / "scripts").mkdir()
    set_up_fastgate(root)
    subprocess.run(["git", "init", "-q", str(root)], check=True)


# A fastgate config set up as the fastgate skill's starter sets one up: the template ships only the
# steps, as comments, so a test that needs a passing `ctl check` writes the set-up files itself.
FASTGATE_CONFIG = "min-version: 0.9.0\n\ngate:\n  without: [lint, typecheck]\n"
def set_up_fastgate(root: Path) -> None:
    (root / ".fastgate").mkdir(exist_ok=True)
    (root / ".fastgate/fastgate.yaml").write_text(FASTGATE_CONFIG)


def test_check_accepts_mixed_setting_kinds_and_blank_secrets(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\nDEBUG=0\nBASE_DIR=.\nDATA_DIR=${BASE_DIR}/data\nJWT_SIGNING_KEY=\n")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("setup", "failure"),
    [
        (lambda root: (root / "CLAUDE.md").unlink(), "CLAUDE.md missing — write it as the one line '@AGENTS.md'"),
        (lambda root: (root / "CLAUDE.md").write_text("Read AGENTS.md first.\n"), "CLAUDE.md must be exactly '@AGENTS.md'"),
        (lambda root: ((root / "CLAUDE.md").unlink(), (root / "CLAUDE.md").symlink_to("AGENTS.md")), "CLAUDE.md missing"),
        (lambda root: ((root / "apps/api/AGENTS.md").write_text("# API\n")), "apps/api/CLAUDE.md missing"),
        (lambda root: ((root / "apps/web").mkdir(), (root / "apps/web/CLAUDE.md").write_text("@AGENTS.md\n")), "apps/web/CLAUDE.md has no AGENTS.md beside it"),
        (lambda root: (root / "AGENTS.md").write_text("# Brief\n" + "line\n" * 200), "AGENTS.md has 201 lines; the limit is 200"),
        (lambda root: (root / "AGENTS.md").write_text("# Brief\nDecided on 2026-10-20.\n"), "AGENTS.md:2 holds a date"),
        (lambda root: ((root / "apps/api/AGENTS.md").write_text("x" * 33000 + "\n"), (root / "apps/api/CLAUDE.md").write_text("@AGENTS.md\n")), "the limit is 32768"),
    ],
)
def test_check_enforces_the_brief(tmp_path: Path, setup, failure: str) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    setup(tmp_path)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert failure in result.stderr


def edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, (path, old)
    path.write_text(text.replace(old, new))


def test_check_asks_only_that_fastgate_is_set_up_and_new_enough(tmp_path: Path) -> None:
    """The config's shape is fastgate's, so ctl check holds it to a min-version that is
    new enough and to nothing else."""
    scaffold_check(tmp_path, "API_PORT=8000\n")
    config = tmp_path / ".fastgate/fastgate.yaml"
    assert run_worker(tmp_path, CHECK).returncode == 0
    (tmp_path / "apps/api/pyproject.toml").write_text('[project]\nname = "api"\n[tool.ruff]\n')
    assert run_worker(tmp_path, CHECK).returncode == 0, "the gate's rungs are fastgate's to judge"
    for line in ("min-version: 0.9.1", 'min-version: "0.10.0"  # note', "min-version: '1.0.0'"):
        config.write_text(f"{line}\ngate:\n  without: [lint, typecheck]\n")
        assert run_worker(tmp_path, CHECK).returncode == 0, line
    config.write_text("min-version: 0.8.1\ngate:\n  without: [lint, typecheck]\n")
    assert "min-version 0.8.1 is older than 0.9.0" in run_worker(tmp_path, CHECK).stderr
    config.write_text("gate:\n  without: [lint, typecheck]\n")
    assert ".fastgate/fastgate.yaml sets no min-version" in run_worker(tmp_path, CHECK).stderr
    config.unlink()
    assert ".fastgate/fastgate.yaml missing" in run_worker(tmp_path, CHECK).stderr
    (tmp_path / "fastgate.toml").write_text('[general]\nmin-version = "0.8.1"\n')
    legacy = run_worker(tmp_path, CHECK)
    assert legacy.returncode != 0
    assert "fastgate 0.9.0" in legacy.stderr
    assert "fastgate config migrate" in legacy.stderr
    assert ".fastgate/fastgate.yaml missing" not in legacy.stderr


def test_check_names_the_template_fastgate_config_as_not_set_up(tmp_path: Path) -> None:
    """The template ships .fastgate/fastgate.yaml as comments only, the steps to set it up, so a fresh
    copy is red with one line until someone follows them, never green with nothing run."""
    scaffold_check(tmp_path, "API_PORT=8000\n")
    shutil.copy(TEMPLATE / ".fastgate/fastgate.yaml", tmp_path / ".fastgate/fastgate.yaml")
    assert not (TEMPLATE / "fastgate.toml").exists(), "fastgate 0.9.0 uses .fastgate/fastgate.yaml"
    assert [p.name for p in (TEMPLATE / ".fastgate").iterdir()] == ["fastgate.yaml"], \
        "the fastgate skill owns the config's shape, so the template ships only the setup guide"
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert ".fastgate/fastgate.yaml is not set up yet: follow the steps in its comments" in result.stderr
    assert "min-version" not in result.stderr, "nothing else of the fastgate rules runs on a file not set up"


def test_check_warns_about_long_source_files_without_failing(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / "apps/api/big.py").write_text("x = 1\n" * 501)
    (tmp_path / "apps/api/generated").mkdir()
    (tmp_path / "apps/api/generated/schema.ts").write_text("x;\n" * 900)
    (tmp_path / "apps/api/routeTree.gen.ts").write_text("x;\n" * 900)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "apps/api/big.py has 501 lines — consider a split" in result.stderr
    assert "1 file(s) over 500 lines (a warning; the check still passes)" in result.stdout
    assert "schema.ts" not in result.stderr
    assert "routeTree.gen.ts" not in result.stderr
    with (tmp_path / "AGENTS.md").open("a") as brief:
        brief.write("## Exceptions to the standard layout\n\n- size-cap apps/api/big.py: one generated-by-hand table.\n")
    result = run_worker(tmp_path, CHECK)
    assert "big.py" not in result.stderr, result.stderr


def test_check_refuses_code_that_names_a_doc_page_or_tracker_issue(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / "apps/api/main.py").write_text("# see references/02_env.md\nx = 1\n# data/tasks/2026-01-01-auth/issue.md\n")
    (tmp_path / "apps/api/README.md").write_text("Rules: references/02_env.md\n")
    result = run_worker(tmp_path, CHECK)
    assert "apps/api/main.py:1 names a doc page or tracker issue" in result.stderr
    assert "apps/api/main.py:3 names a doc page or tracker issue" in result.stderr
    assert "README.md" not in result.stderr


def test_check_reads_every_source_file_with_one_wc_and_one_grep(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A process for each file takes seconds in a large repo, so more files must not start more processes."""
    root, tools = tmp_path / "repo", tmp_path / "tools"
    root.mkdir()
    tools.mkdir()
    scaffold_check(root, "API_PORT=8000\n")
    calls = tmp_path / "calls"
    for tool in ("wc", "grep"):
        real = shutil.which(tool)
        (tools / tool).write_text(f'#!/bin/sh\necho {tool} >> "{calls}"\nexec {real} "$@"\n')
        (tools / tool).chmod(0o755)

    monkeypatch.setenv("PATH", f"{tools}:{os.environ['PATH']}")

    def started() -> int:
        calls.write_text("")
        result = run_worker(root, CHECK)
        assert result.returncode == 0, result.stdout + result.stderr
        return len(calls.read_text().splitlines())

    (root / "apps/api/first.py").write_text("x = 1\n")
    one = started()
    for number in range(60):
        (root / f"apps/api/more{number}.py").write_text("x = 1\n")
    assert started() == one


def test_the_template_installs_the_rust_lint_tools() -> None:
    """A rustup with the minimal profile installs neither unless .mise.toml names it."""
    rust = tomllib.loads((TEMPLATE / ".mise.toml").read_text())["tools"]["rust"]
    assert set(rust["components"].split(",")) == {"clippy", "rustfmt"}


def test_check_reads_names_with_spaces_and_only_text(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    api = tmp_path / "apps/api"
    (api / "too long.py").write_text("x = 1\n" * 501)
    (api / "fits.py").write_text("x = 1\n" * 500)
    (api / "a pointer: here.py").write_text("x = 1\n# see references/02_env.md\n")
    (api / "picture.bin").write_bytes(b"\0references/02_env.md\n")
    (api / "recorded.py").write_text("# see references/02_env.md\n" * 2)
    with (tmp_path / "AGENTS.md").open("a") as brief:
        brief.write("## Exceptions to the standard layout\n\n- doc-pointer apps/api/recorded.py: it names one on purpose.\n")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 1
    assert "apps/api/too long.py has 501 lines" in result.stderr
    assert "fits.py" not in result.stderr
    assert "apps/api/a pointer: here.py:2 names a doc page or tracker issue" in result.stderr
    assert "picture.bin" not in result.stderr
    assert "recorded.py" not in result.stderr


@pytest.mark.skipif(os.geteuid() == 0, reason="root reads every file, whatever its mode")
def test_check_names_a_file_it_cannot_read_and_still_reads_the_others(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    api = tmp_path / "apps/api"
    (api / "closed.py").write_text("x = 1\n")
    (api / "closed.py").chmod(0)
    (api / "long.py").write_text("x = 1\n" * 501)
    (api / "pointer.py").write_text("# see references/02_env.md\n")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 1
    assert "a source file could not be read" in result.stderr
    assert "apps/api/closed.py" in result.stderr
    assert "apps/api/long.py has 501 lines" in result.stderr
    assert "the check still passes" not in result.stdout
    assert "the doc pointer rule did not finish" in result.stderr
    assert "apps/api/pointer.py:1 names a doc page or tracker issue" in result.stderr
    assert "▸ compose files" in result.stdout, "the later rules run too"


MARKED = "one\n<<<<<<< HEAD\nmine\n=======\ntheirs\n>>>>>>> other\n"


def test_check_names_each_conflict_marker(tmp_path: Path) -> None:
    """No commit exists here, and one file is staged while the other is untracked."""
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/a page: one.md").write_text(MARKED)
    subprocess.run(["git", "-C", str(tmp_path), "add", "docs"], check=True)
    (tmp_path / "settings.yaml").write_text(MARKED)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 1
    for hit in ("docs/a page: one.md:2", "docs/a page: one.md:6", "settings.yaml:2", "settings.yaml:6"):
        assert f"{hit} holds a merge conflict marker" in result.stderr
    assert result.stderr.count("holds a merge conflict marker") == 4
    assert "▸ compose files" in result.stdout, "the later rules run too"


def test_check_names_a_marker_during_a_real_merge_conflict(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    git = ["git", "-C", str(tmp_path), "-c", "user.name=fixture", "-c", "user.email=fixture@invalid"]
    (tmp_path / "note.md").write_text("base\n")
    subprocess.run([*git, "checkout", "-qb", "main"], check=True)
    git_commit(tmp_path, "base")
    subprocess.run([*git, "checkout", "-qb", "other"], check=True)
    (tmp_path / "note.md").write_text("theirs\n")
    git_commit(tmp_path, "theirs")
    subprocess.run([*git, "checkout", "-q", "main"], check=True)
    (tmp_path / "note.md").write_text("mine\n")
    git_commit(tmp_path, "mine")
    assert subprocess.run([*git, "merge", "-q", "other"], capture_output=True, check=False).returncode != 0
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 1
    assert "note.md:1 holds a merge conflict marker" in result.stderr
    assert result.stderr.count("holds a merge conflict marker") == 2


def test_check_leaves_what_only_looks_like_a_conflict(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / "heading.md").write_text("Heading\n=======\n\n    <<<<<<< HEAD\n<<<<<<<<<<\n>>> 1 + 1\n")
    (tmp_path / "picture.bin").write_bytes(b"\0\n<<<<<<< HEAD\n")
    (tmp_path / ".gitignore").write_text("ignored.md\n")
    (tmp_path / "ignored.md").write_text(MARKED)
    (tmp_path / "recorded.md").write_text(MARKED)
    with (tmp_path / "AGENTS.md").open("a") as brief:
        brief.write("## Exceptions to the standard layout\n\n- conflict-marker recorded.md: it shows one.\n")
    # A person's own git settings must not change what the rule reads.
    for key, value in {"grep.column": "true", "color.grep": "always", "grep.patternType": "fixed"}.items():
        subprocess.run(["git", "-C", str(tmp_path), "config", key, value], check=True)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no file holds a merge conflict marker" in result.stdout


def git_commit(root: Path, message: str) -> None:
    identity = ["-c", "user.name=fixture", "-c", "user.email=fixture@invalid"]
    subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(root), *identity, "commit", "-qm", message], check=True)


def test_check_refuses_an_edit_to_a_migration_on_the_default_branch(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "main"], check=True)
    migrations = tmp_path / "apps/database/postgres/migrations"
    migrations.mkdir(parents=True)
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    git_commit(tmp_path, "base")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "work"], check=True)
    (migrations / "2_next.sql").write_text("CREATE TABLE b (id int);\n")
    result = run_worker(tmp_path, CHECK)
    assert "none on main changed · new ones sort last" in result.stdout, result.stdout + result.stderr
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id bigint);\n")
    git_commit(tmp_path, "edit")
    result = run_worker(tmp_path, CHECK)
    assert "1_start.sql is on main, so a database may have applied it" in result.stderr
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    (migrations / "2_next.sql").unlink()
    git_commit(tmp_path, "restore")
    assert "1_start.sql" not in run_worker(tmp_path, CHECK).stderr


def test_check_lets_a_file_beside_the_migrations_change(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "main"], check=True)
    migrations = tmp_path / "apps/database/postgres/migrations"
    (migrations / "notes").mkdir(parents=True)
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    (migrations / "README.md").write_text("How migrations are written.\n")
    (migrations / "notes/9_draft.sql").write_text("-- a draft, not a migration\n")
    git_commit(tmp_path, "base")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "work"], check=True)
    (migrations / "README.md").write_text("How migrations are written, and why.\n")
    (migrations / "notes/9_draft.sql").unlink()
    (migrations / "2_next.sql").write_text("CREATE TABLE b (id int);\n")
    git_commit(tmp_path, "docs")
    result = run_worker(tmp_path, CHECK)
    assert "none on main changed · new ones sort last" in result.stdout, result.stdout + result.stderr
    assert "README.md" not in result.stderr and "9_draft" not in result.stderr, result.stderr


def test_check_refuses_a_migration_file_git_ignores(tmp_path: Path) -> None:
    """SQLx applies every .sql file in the folder, so an ignored one runs here and never reaches git."""
    scaffold_check(tmp_path, "API_PORT=8000\n")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "main"], check=True)
    migrations = tmp_path / "apps/database/postgres/migrations"
    migrations.mkdir(parents=True)
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    with (tmp_path / ".gitignore").open("a") as ignore:
        ignore.write("*.local.sql\nscratch/\n")
    git_commit(tmp_path, "base")
    (migrations / "scratch").mkdir()
    (migrations / "scratch/9_draft.sql").write_text("SELECT 1;\n")   # a subfolder SQLx never reads
    assert "git ignores it" not in run_worker(tmp_path, CHECK).stderr
    (migrations / "2_extra.local.sql").write_text("CREATE TABLE extra (id int);\n")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert "apps/database/postgres/migrations/2_extra.local.sql: git ignores it, but SQLx applies every .sql file" in result.stderr
    assert "9_draft.sql" not in result.stderr


def test_check_refuses_a_migration_sqlx_cannot_read_or_whose_version_is_taken(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    migrations = tmp_path / "apps/database/postgres/migrations"
    migrations.mkdir(parents=True)
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    (migrations / "second_no_version.sql").write_text("CREATE TABLE b (id int);\n")
    (migrations / "3_reversible.up.sql").write_text("CREATE TABLE c (id int);\n")
    (migrations / "04_padded.sql").write_text("CREATE TABLE d (id int);\n")
    (migrations / "4_same_version.sql").write_text("CREATE TABLE e (id int);\n")
    (migrations / "README.md").write_text("Not a migration, so SQLx skips it.\n")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert "second_no_version.sql is not named <version>_<description>.sql" in result.stderr
    assert "3_reversible.up.sql is not named <version>_<description>.sql" in result.stderr
    assert "share version 4" in result.stderr
    assert "1_start.sql" not in result.stderr and "README.md" not in result.stderr
    assert "every migration is named and numbered once" not in result.stdout


def test_check_refuses_a_new_migration_that_sorts_before_one_on_the_default_branch(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "main"], check=True)
    migrations = tmp_path / "apps/database/postgres/migrations"
    migrations.mkdir(parents=True)
    (migrations / "10_start.sql").write_text("CREATE TABLE a (id int);\n")
    git_commit(tmp_path, "base")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "work"], check=True)
    # main gains a newer migration after the branch began, as another merge would give it
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", "main"], check=True)
    (migrations / "30_later.sql").write_text("CREATE TABLE c (id int);\n")
    git_commit(tmp_path, "later")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-q", "work"], check=True)
    (migrations / "20_mid.sql").write_text("CREATE TABLE b (id int);\n")
    result = run_worker(tmp_path, CHECK)
    assert "20_mid.sql is new but sorts before 30, the newest migration on main" in result.stderr
    (migrations / "20_mid.sql").rename(migrations / "40_mid.sql")
    result = run_worker(tmp_path, CHECK)
    assert "sorts before" not in result.stderr, result.stderr
    assert "none on main changed · new ones sort last" in result.stdout, result.stdout + result.stderr


def test_check_refuses_an_applied_migration_renamed_with_the_same_bytes(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "main"], check=True)
    migrations = tmp_path / "apps/database/postgres/migrations"
    migrations.mkdir(parents=True)
    (migrations / "1_start.sql").write_text("CREATE TABLE a (id int);\n")
    git_commit(tmp_path, "base")
    subprocess.run(["git", "-C", str(tmp_path), "checkout", "-qb", "work"], check=True)
    (migrations / "1_start.sql").rename(migrations / "1_begin.sql")
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert "1_start.sql is on main, so a database may have applied it" in result.stderr


def test_check_accepts_an_agents_file_with_its_claude_import(tmp_path: Path) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / "apps/api/AGENTS.md").write_text("# API\n")
    (tmp_path / "apps/api/CLAUDE.md").write_text("@AGENTS.md\n")
    result = run_worker(tmp_path, CHECK)
    assert "2 AGENTS.md file(s)" in result.stdout, result.stdout + result.stderr
    assert "CLAUDE.md" not in result.stderr


@pytest.mark.parametrize(
    ("body", "failure"),
    [
        ("API_PORT=8000\nAPI_PORT=9000\n", "duplicate key API_PORT"),
        ("API_PORT=8000\nJWT_SIGNING_KEY=fixture-secret\n", "JWT_SIGNING_KEY must be blank"),
        ("DEBUG=0\n", "not in .env.template"),
        ("", "not in .env.template"),
    ],
)
def test_check_rejects_invalid_contract(tmp_path: Path, body: str, failure: str) -> None:
    scaffold_check(tmp_path, body)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert failure in result.stderr
    assert "fixture-secret" not in result.stdout + result.stderr


@pytest.mark.parametrize("name", [".env", ".env.local", ".env.extra.template"])
def test_check_rejects_tracked_env_except_root_template(tmp_path: Path, name: str) -> None:
    scaffold_check(tmp_path, "API_PORT=8000\n")
    (tmp_path / name).write_text("API_PORT=9000\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", name, ".env.template"], check=True)
    result = run_worker(tmp_path, CHECK)
    assert result.returncode != 0
    assert f"{name} is tracked by git" in result.stderr


def test_root_template_is_trackable_and_local_env_is_ignored(tmp_path: Path) -> None:
    shutil.copy(TEMPLATE / ".gitignore", tmp_path)
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    result = subprocess.run(
        ["git", "-C", str(tmp_path), "check-ignore", ".env", ".env.local", ".env.template", "apps/web/.env.template"],
        capture_output=True, text=True, check=False,
    )
    assert result.stdout.splitlines() == [".env", ".env.local", "apps/web/.env.template"]


STORAGE = "BASE_DIR=.\nDATA_DIR=${BASE_DIR}/data\nLOGS_DIR=${BASE_DIR}/logs\nBACKUP_DIR=${LOGS_DIR}/backups\n"


def run_check(root: Path, local_env: str | None = None,
              folders: tuple[str, ...] = ("data", "logs/backups")) -> subprocess.CompletedProcess[str]:
    """Run ctl check with docker reported as stopped, so only the repo and env rules decide. With a local
    .env, the storage folders it names are created first, as ctl setup env creates them; {root} in a
    folder or in the .env is the repo root."""
    if local_env is not None:
        (root / ".env").write_text(local_env.replace("{root}", str(root)))
        for folder in folders:
            (root / folder.replace("{root}", str(root))).mkdir(parents=True, exist_ok=True)
    fake = root.parent / "fake-bin"
    fake.mkdir(exist_ok=True)
    (fake / "docker").write_text("#!/bin/sh\nexit 1\n")
    (fake / "docker").chmod(0o755)
    (root / "scripts/common").symlink_to(TEMPLATE / "scripts/common", target_is_directory=True)
    env = {"PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(root), "NO_COLOR": "1", "CTL_ROOT": str(root)}
    return subprocess.run(["bash", str(CHECK)], env=env, capture_output=True, text=True, check=False)


@pytest.mark.parametrize("storage", [
    STORAGE,
    "BASE_DIR=/srv/app\nDATA_DIR=${BASE_DIR}\nLOGS_DIR=${BASE_DIR}/logs\nBACKUP_DIR=${BASE_DIR}/backups\n",
    "",
], ids=["shipped", "other-derivations", "no-storage-keys"])
def test_check_accepts_storage_derived_from_base_dir(tmp_path: Path, storage: str) -> None:
    root = tmp_path / "repo"
    scaffold_check(root, "API_PORT=8000\n" + storage)
    result = run_check(root)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "derive from BASE_DIR" in result.stdout


@pytest.mark.parametrize(("storage", "failure"), [
    (STORAGE.replace("${BASE_DIR}/data", "./data"), "DATA_DIR=./data does not derive from ${BASE_DIR}"),
    (STORAGE.replace("${LOGS_DIR}/backups", "./logs/backups"), "BACKUP_DIR=./logs/backups does not derive"),
    ("DATA_DIR=${BASE_DIR}/data\nBASE_DIR=.\n", "DATA_DIR reads ${BASE_DIR}, which is not declared above it"),
    ("BACKUP_DIR=${LOGS_DIR}/backups\nBASE_DIR=.\nLOGS_DIR=${BASE_DIR}/logs\n",
     "BACKUP_DIR reads ${LOGS_DIR}, which is not declared above it"),
], ids=["data-literal", "backup-literal", "base-below", "logs-below"])
def test_check_rejects_a_template_path_that_leaves_base_dir(tmp_path: Path, storage: str, failure: str) -> None:
    root = tmp_path / "repo"
    scaffold_check(root, "API_PORT=8000\n" + storage)
    result = run_check(root)
    assert result.returncode != 0
    assert failure in result.stderr


@pytest.mark.parametrize(("local", "folders", "failure"), [
    (STORAGE, ("data", "logs/backups"), None),
    (STORAGE.replace("BASE_DIR=.", "BASE_DIR={root}/srv/app").replace("${BASE_DIR}/data", "{root}/mnt/fast/data"),
     ("{root}/srv/app/logs/backups", "{root}/mnt/fast/data"), None),
    (STORAGE.replace("BASE_DIR=.", "BASE_DIR=/srv/app").replace("${BASE_DIR}/logs", "./logs"), (),
     "LOGS_DIR=./logs resolves to {root}/logs, outside BASE_DIR (/srv/app)"),
    (STORAGE.replace("BASE_DIR=.", "BASE_DIR=./state").replace("${BASE_DIR}/data", "./data"), (),
     "DATA_DIR=./data resolves to {root}/data, outside BASE_DIR ({root}/state)"),
], ids=["derived", "absolute-is-deliberate", "stale-logs", "stale-data"])
def test_check_names_a_local_relative_path_left_behind_by_base_dir(
    tmp_path: Path, local: str, folders: tuple[str, ...], failure: str | None
) -> None:
    root = tmp_path / "repo"
    scaffold_check(root, "API_PORT=8000\n" + STORAGE)
    result = run_check(root, "API_PORT=8000\n" + local, folders)
    if failure is None:
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        assert result.returncode != 0
        assert failure.format(root=root) in result.stderr


@pytest.mark.parametrize(("local", "failure"), [
    ("CTL_RUST_DEBUG=line-tables-only\n", None),
    ("CTL_RUST_DEBUG=\n", None),
    ("CTL_RUST_DEBUG=maximum\n", "CTL_RUST_DEBUG=maximum is not a debug level Cargo accepts"),
], ids=["a-level", "empty", "refused"])
def test_check_names_a_rust_debug_level_cargo_would_refuse(tmp_path: Path, local: str, failure: str | None) -> None:
    root = tmp_path / "repo"
    scaffold_check(root, "API_PORT=8000\n" + STORAGE + "CTL_RUST_DEBUG=\n")
    result = run_check(root, "API_PORT=8000\n" + STORAGE + local)
    if failure is None:
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        assert result.returncode != 0
        assert failure in result.stderr


@pytest.mark.parametrize(("keep", "failure"), [
    ("", None), ("60", None), ("0", None),
    ("sixty", "CONTAINER_LOGS_KEEP_DAYS=sixty is not a whole number of days"),
    ("-5", "CONTAINER_LOGS_KEEP_DAYS=-5 is not a whole number of days"),
], ids=["empty", "days", "keep-all", "word", "negative"])
def test_check_names_a_container_log_retention_that_is_no_whole_number(
    tmp_path: Path, keep: str, failure: str | None
) -> None:
    root = tmp_path / "repo"
    scaffold_check(root, "API_PORT=8000\n" + STORAGE + "CONTAINER_LOGS_KEEP_DAYS=\n")
    result = run_check(root, STORAGE + f"CONTAINER_LOGS_KEEP_DAYS={keep}\n")
    if failure is None:
        assert result.returncode == 0, result.stdout + result.stderr
    else:
        assert result.returncode != 0
        assert failure in result.stderr
