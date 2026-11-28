"""ctl env loading: every ${NAME} in the root .env file resolves before compose or an app sees it.

The suite runs the real shell library (scripts/common/_lib.sh) in a scratch root, so it proves the
loader itself and not a copy of it. Compose keeps a value the shell hands it as it is, so a
reference left unresolved becomes a volume named `${DATA_DIR}/postgres` or a database URL that
holds `${POSTGRES_USER}` as text.
"""

import os
import subprocess
from pathlib import Path

import pytest

ENV_FILES = (".env",)


LIB = Path(__file__).resolve().parents[2] / "template/scripts/common/_lib.sh"

# source the library, load the root .env file the way every ctl verb does, then print the asked keys
SCRIPT = (
    'source "$1"; shift; cd "$CTL_ROOT"; require_env; '
    'for k in "$@"; do printf "%s=%s\\n" "$k" "${!k}"; done'
)

Files = dict[str, str]
Values = dict[str, str]


def load_env(
    root: Path, files: Files, keys: list[str], shell: Values | None = None
) -> tuple[subprocess.CompletedProcess[str], Values]:
    for name in ENV_FILES:
        (root / name).write_text(files.get(name, ""))
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", str(root)), "NO_COLOR": "1"}
    env.update(shell or {})
    env["CTL_ROOT"] = str(root)
    result = subprocess.run(
        ["bash", "-c", SCRIPT, "bash", str(LIB), *keys],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    values = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    return result, values


DATA = """\
DATA_DIR=./data
LOGS_DIR=./logs
BACKUP_DIR=${LOGS_DIR}/backups
POSTGRES_DIR=${DATA_DIR}/postgres
"""

SECRETS = """\
POSTGRES_USER=app
POSTGRES_PASSWORD=pw
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=app
DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}
"""

PROXY = """\
ENGINE_HOST=localhost
ENGINE_PORT=8080
ENGINE_URL=http://${ENGINE_HOST}:${ENGINE_PORT}
"""


def test_nested_paths_resolve(tmp_path: Path) -> None:
    result, values = load_env(tmp_path, {".env": DATA}, ["BACKUP_DIR", "POSTGRES_DIR"])
    assert result.returncode == 0, result.stderr
    assert values == {"BACKUP_DIR": "./logs/backups", "POSTGRES_DIR": "./data/postgres"}


def test_a_key_set_in_the_shell_wins_and_is_what_gets_expanded(tmp_path: Path) -> None:
    shell = {"DATA_DIR": "/srv/app/data"}
    result, values = load_env(tmp_path, {".env": DATA}, ["DATA_DIR", "POSTGRES_DIR"], shell)
    assert result.returncode == 0, result.stderr
    assert values == {"DATA_DIR": "/srv/app/data", "POSTGRES_DIR": "/srv/app/data/postgres"}


def test_references_across_setting_groups(tmp_path: Path) -> None:
    files = {".env": SECRETS + PROXY}
    result, values = load_env(tmp_path, files, ["DATABASE_URL", "ENGINE_URL"])
    assert result.returncode == 0, result.stderr
    assert values == {
        "DATABASE_URL": "postgresql://app:pw@localhost:5432/app",
        "ENGINE_URL": "http://localhost:8080",
    }


def test_shell_text_in_a_value_stays_literal_and_never_runs(tmp_path: Path) -> None:
    files = {".env": "DATA_DIR=./d $(touch marker) &\\x\nPOSTGRES_DIR=${DATA_DIR}/postgres\n"}
    result, values = load_env(tmp_path, files, ["POSTGRES_DIR"])
    assert result.returncode == 0, result.stderr
    assert values["POSTGRES_DIR"] == "./d $(touch marker) &\\x/postgres"
    assert not (tmp_path / "marker").exists()


def test_a_reference_to_an_unset_key_fails_and_names_the_key(tmp_path: Path) -> None:
    files = {".env": "POSTGRES_DIR=${DATA_DIR}/postgres\n"}
    result, _ = load_env(tmp_path, files, ["POSTGRES_DIR"])
    assert result.returncode != 0
    assert "POSTGRES_DIR" in result.stderr and "DATA_DIR" in result.stderr


@pytest.mark.parametrize("body", ["DATA_DIR=${DATA_DIR}\n", "A_DIR=${B_DIR}\nB_DIR=${A_DIR}\n"])
def test_a_cycle_fails(tmp_path: Path, body: str) -> None:
    result, _ = load_env(tmp_path, {".env": body}, [])
    assert result.returncode != 0
    assert "cycle" in result.stderr


def test_an_indented_line_is_never_a_key(tmp_path: Path) -> None:
    body = "DATA_DIR=./data\n                 # a continuation comment\n  NOT_A_KEY=1\nLOGS_DIR=${DATA_DIR}/logs\n"
    (tmp_path / ".env.template").write_text(body)
    result, _ = load_env(tmp_path, {".env": body}, [])
    assert result.returncode == 0, result.stderr
    keys = subprocess.run(
        ["bash", "-c", f'source "{LIB}"; env_keys "$1" | paste -sd, -', "bash", str(tmp_path / ".env")],
        env={"PATH": os.environ["PATH"], "CTL_ROOT": str(tmp_path), "NO_COLOR": "1"},
        capture_output=True, text=True, check=False,
    )
    assert keys.stdout.strip() == "DATA_DIR,LOGS_DIR"


def test_forward_references_and_empty_process_override(tmp_path: Path) -> None:
    body = "API_URL=http://${API_HOST}:${API_PORT}\nAPI_HOST=localhost\nAPI_PORT=8000\nDEBUG=1\n"
    result, values = load_env(
        tmp_path, {".env": body}, ["API_URL", "DEBUG"], {"API_PORT": "9000", "DEBUG": ""}
    )
    assert result.returncode == 0, result.stderr
    assert values == {"API_URL": "http://localhost:9000", "DEBUG": ""}


def test_crlf_comments_and_literal_quotes(tmp_path: Path) -> None:
    body = '# DEBUGGING\r\n###########\r\nDEBUG=0  # comment\r\nLABEL="literal"\r\n'
    result, values = load_env(tmp_path, {".env": body}, ["DEBUG", "LABEL"])
    assert result.returncode == 0, result.stderr
    assert values == {"DEBUG": "0", "LABEL": '"literal"'}


def test_a_value_keeps_every_equals_sign(tmp_path: Path) -> None:
    # base64 padding: `IFS='=' read` would drop the last `=` of a value that ends in exactly one
    body = "PAD1=dGVzdA=\nPAD2=dGVzdDE==\nPAIR=a=b\nEQ==\nBARE\nLAST=x="
    result, values = load_env(tmp_path, {".env": body}, ["PAD1", "PAD2", "PAIR", "EQ", "BARE", "LAST"])
    assert result.returncode == 0, result.stderr
    assert values == {"PAD1": "dGVzdA=", "PAD2": "dGVzdDE==", "PAIR": "a=b", "EQ": "=", "BARE": "", "LAST": "x="}


URL_TEMPLATE = (
    "POSTGRES_USER=app\nPOSTGRES_PASSWORD=\nPOSTGRES_DB=app\nREDIS_PASSWORD=\nAPI_PREFIX=/api\n"
    "DATABASE_URL=postgresql://${POSTGRES_USER}:${POSTGRES_PASSWORD}@localhost:5432/${POSTGRES_DB}\n"
    "PAGE_URL=http://localhost${API_PREFIX}\n"
)


@pytest.mark.parametrize("password", ["p@ss", "a:b", "a/b", "a?b", "a#b", "50%", "two words", "x[1]"])
def test_a_password_a_url_takes_unencoded_must_be_url_safe(tmp_path: Path, password: str) -> None:
    (tmp_path / ".env.template").write_text(URL_TEMPLATE)
    (tmp_path / "docker").mkdir()
    (tmp_path / "docker/compose.base.yaml").write_text(
        "services:\n  cache:\n    environment:\n      REDIS_URL: redis://:${REDIS_PASSWORD}@redis:6379/0\n")
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "NO_COLOR": "1", "CTL_ROOT": str(tmp_path)}
    script = 'source "$1"; cd "$CTL_ROOT"; require_env; url_credential_problems'
    for body, named in [
        (f"POSTGRES_PASSWORD={password}\nREDIS_PASSWORD=Ab1.~_-\n", "POSTGRES_PASSWORD"),
        (f"POSTGRES_PASSWORD=Ab1\nREDIS_PASSWORD={password}\n", "REDIS_PASSWORD"),
    ]:
        (tmp_path / ".env").write_text(URL_TEMPLATE.replace("POSTGRES_PASSWORD=\nPOSTGRES_DB=app\nREDIS_PASSWORD=\n", "POSTGRES_DB=app\n") + body)
        result = subprocess.run(["bash", "-c", script, "bash", str(LIB)], env=env, cwd=tmp_path,
                                text=True, capture_output=True)
        assert result.returncode == 0, result.stderr
        lines = result.stdout.splitlines()
        assert len(lines) == 1 and lines[0].startswith(named + " holds a character"), result.stdout
        assert password not in result.stdout


def test_safe_credentials_and_a_path_in_a_url_pass(tmp_path: Path) -> None:
    (tmp_path / ".env.template").write_text(URL_TEMPLATE)
    (tmp_path / ".env").write_text(URL_TEMPLATE.replace("POSTGRES_PASSWORD=", "POSTGRES_PASSWORD=aZ09._~-"))
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "NO_COLOR": "1", "CTL_ROOT": str(tmp_path)}
    script = 'source "$1"; cd "$CTL_ROOT"; require_env; url_credential_problems'
    result = subprocess.run(["bash", "-c", script, "bash", str(LIB)], env=env, cwd=tmp_path, text=True, capture_output=True)
    assert result.returncode == 0 and result.stdout == "", result.stdout + result.stderr


def test_compose_uses_one_explicit_root_env_file(tmp_path: Path) -> None:
    from test_stack import run_lib

    (tmp_path / ".env").write_text("API_PORT=8000\n")
    result = run_lib(tmp_path, 'require_env; compose_argv -f docker/compose.base.yaml config -q')
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == [
        "docker", "compose", "--project-directory", str(tmp_path),
        "--env-file", str(tmp_path / ".env"), "-f", "docker/compose.base.yaml", "config", "-q",
    ]


def test_missing_root_env_fails_with_setup_instruction(tmp_path: Path) -> None:
    from test_stack import run_lib

    result = run_lib(tmp_path, "require_env")
    assert result.returncode != 0
    assert ".env missing" in result.stderr
    assert "ctl setup" in result.stderr


# The RUST section: ctl hands CTL_RUST_DEBUG to Cargo as CARGO_PROFILE_DEV_DEBUG, which the test
# profile inherits. Both loaders that come before a Cargo command apply it: require_env (ctl dev)
# and the test settings (ctl test, ctl gate). "unset" means Cargo.toml decides.
SETTINGS = LIB.parent / "_test-settings.sh"
RUST_LOADERS = {
    "require_env": 'source "$1"; cd "$CTL_ROOT"; require_env',
    "test_settings_load": 'source "$1"; source "$2"; cd "$CTL_ROOT"; test_settings_load',
}


def rust_debug(
    root: Path, loader: str, env_file: str, shell: Values | None = None
) -> subprocess.CompletedProcess[str]:
    (root / ".env").write_text(env_file)
    env = {"PATH": os.environ["PATH"], "HOME": os.environ.get("HOME", str(root)), "NO_COLOR": "1"}
    env.update(shell or {})
    env["CTL_ROOT"] = str(root)
    script = RUST_LOADERS[loader] + '; printf "%s\\n" "${CARGO_PROFILE_DEV_DEBUG-unset}"'
    return subprocess.run(
        ["bash", "-c", script, "bash", str(LIB), str(SETTINGS)],
        env=env, capture_output=True, text=True, check=False,
    )


@pytest.mark.parametrize("loader", RUST_LOADERS)
@pytest.mark.parametrize(("env_file", "shell", "expected"), [
    ("CTL_RUST_DEBUG=full\n", {}, "full"),
    ("CTL_RUST_DEBUG=\n", {}, "unset"),
    ("", {}, "unset"),
    ("CTL_RUST_DEBUG=full\n", {"CARGO_PROFILE_DEV_DEBUG": "0"}, "0"),
    ("CTL_RUST_DEBUG=full\n", {"CTL_RUST_DEBUG": "limited"}, "limited"),
], ids=["from-the-file", "empty", "absent", "shell-cargo-variable-wins", "shell-key-wins"])
def test_the_rust_section_reaches_cargo_and_the_shell_wins(
    tmp_path: Path, loader: str, env_file: str, shell: Values, expected: str
) -> None:
    result = rust_debug(tmp_path, loader, env_file, shell)
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines()[-1] == expected


@pytest.mark.parametrize("loader", RUST_LOADERS)
def test_a_debug_level_cargo_refuses_stops_naming_the_key_and_the_values(tmp_path: Path, loader: str) -> None:
    result = rust_debug(tmp_path, loader, "CTL_RUST_DEBUG=maximum\n")
    assert result.returncode != 0
    assert "CTL_RUST_DEBUG=maximum" in result.stderr
    assert "line-tables-only" in result.stderr
