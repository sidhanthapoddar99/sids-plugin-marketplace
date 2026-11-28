"""Render the shipped Compose models without starting containers."""

import json
import os
import re
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
PUBLISHED_DOCKERFILE = Path(__file__).resolve().parents[4] / "images/psg-sqlx-migrate/Dockerfile"


@pytest.fixture
def compose_root(tmp_path: Path) -> Path:
    if not shutil.which("docker"):
        pytest.skip("Docker CLI unavailable")
    version = subprocess.run(["docker", "compose", "version"], capture_output=True, check=False)
    if version.returncode:
        pytest.skip("Docker Compose unavailable")
    shutil.copytree(TEMPLATE / "docker", tmp_path / "docker")
    shutil.copytree(TEMPLATE / "apps/database/postgres", tmp_path / "apps/database/postgres")   # the migrations migrate mounts
    shutil.copy(TEMPLATE / ".env.template", tmp_path / ".env")
    with (tmp_path / ".env").open("a") as handle:
        handle.write("UNDECLARED_SECRET=synthetic-private-sentinel\n")
    return tmp_path


def render_env(root: Path) -> dict[str, str]:
    return {
        "PATH": os.environ["PATH"], "HOME": str(root), "CTL_ROOT": str(root), "NO_COLOR": "1",
        "COMPOSE_PROJECT_NAME": "env-contract-test", "REGISTRY": "ghcr.io/example", "TAG": "test",
        "POSTGRES_PASSWORD": "synthetic-password", "WEB_LANDING_PORT": "4301",
        "PUBLIC_URL": "https://example.test", "HTTP_PORT": "8085", "HTTPS_PORT": "8445",
    }


def render(root: Path, *files: str, **overrides: str) -> dict:
    env = {**render_env(root), **overrides}
    command = 'source "$1"; shift; cd "$CTL_ROOT"; require_env; compose_cmd "$@" config --format json'
    args = ["bash", "-c", command, "bash", str(TEMPLATE / "scripts/common/_lib.sh")]
    for name in files:
        args.extend(["-f", f"docker/compose.{name}.yaml"])
    result = subprocess.run(args, env=env, capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("config", ["base"])
def test_configs_render_without_undeclared_secrets(compose_root: Path, config: str) -> None:
    model = render(compose_root, config)
    assert model["services"]
    assert "synthetic-private-sentinel" not in json.dumps(model)
    for service in model["services"].values():
        assert "env_file" not in service
        assert "synthetic-password" not in json.dumps(service.get("build", {}).get("args", {}))


@pytest.mark.parametrize("modifier", ["expose_web", "expose", "expose_db", "env_override", "public"])
def test_modifiers_render_and_use_process_overrides(compose_root: Path, modifier: str) -> None:
    model = render(compose_root, "base", f"m.{modifier}")
    assert "synthetic-private-sentinel" not in json.dumps(model)
    assert model["services"]["postgres"]["environment"]["POSTGRES_PASSWORD"] == "synthetic-password"
    if modifier == "expose_web":
        assert model["services"]["web"]["ports"][0]["published"] == "4301"
    if modifier == "env_override":
        assert model["services"]["api"]["environment"]["DATABASE_URL"] == (
            "postgresql://app:synthetic-password@localhost:5432/app"
        )


@pytest.mark.parametrize("value", ["state", "state with spaces"])
@pytest.mark.parametrize("config", ["base"])
def test_compose_normalizes_bare_relative_storage(compose_root: Path, value: str, config: str) -> None:
    env_file = compose_root / ".env"
    env_file.write_text(env_file.read_text().replace("DATA_DIR=${BASE_DIR}/data", f"DATA_DIR={value}"))
    model = render(compose_root, config)
    mount = model["services"]["postgres"]["volumes"][0]
    assert mount["type"] == "bind"
    assert mount["source"] == str(compose_root / value / "postgres/pgdata")


@pytest.mark.parametrize(("base", "shell"), [(".", None), ("./state", None), ("/srv/app", None),
                                             (".", "/srv/override")])
def test_ctl_and_raw_compose_mount_the_same_storage(compose_root: Path, base: str, shell: str | None) -> None:
    """Compose expands ${BASE_DIR} inside the --env-file itself; ctl expands it in the shell first."""
    env_file = compose_root / ".env"
    env_file.write_text(env_file.read_text().replace("\nBASE_DIR=.\n", f"\nBASE_DIR={base}\n"))
    overrides = {"BASE_DIR": shell} if shell else {}
    model = render(compose_root, "base", **overrides)
    through_ctl = model["services"]["postgres"]["volumes"][0]["source"]
    # Compose cannot tell who runs it: ctl sets MIGRATE_USER, the user the migration container runs as.
    image = {"MIGRATE_USER": model["services"]["migrate"]["user"]}
    raw = subprocess.run(
        ["docker", "compose", "--project-directory", str(compose_root), "--env-file", str(env_file),
         "-f", "docker/compose.base.yaml", "config", "--format", "json"],
        cwd=compose_root, env={**render_env(compose_root), **overrides, **image}, capture_output=True, text=True,
        check=False,
    )
    assert raw.returncode == 0, raw.stderr
    direct = json.loads(raw.stdout)["services"]["postgres"]["volumes"][0]["source"]
    home = Path(shell or base) if (shell or base).startswith("/") else compose_root / base
    assert through_ctl == direct == str(Path(os.path.normpath(home)) / "data/postgres/pgdata")



def test_the_migration_image_is_the_published_one_and_mounts_the_checkouts_migrations(compose_root: Path) -> None:
    """The published image, its version tag pinned by digest, outside REGISTRY and TAG; the SQL comes from the checkout."""
    migrate = render(compose_root, "base")["services"]["migrate"]
    match = re.fullmatch(r"ghcr\.io/sidhanthapoddar99/psg-sqlx-migrate:(\d+\.\d+\.\d+)@sha256:[0-9a-f]{64}", migrate["image"])
    assert match, migrate["image"]
    # the tag is the version the image's Dockerfile builds, so the line says which sqlx-cli runs
    assert f"\nARG SQLX_VERSION={match.group(1)}\n" in PUBLISHED_DOCKERFILE.read_text()
    assert "build" not in migrate                                  # downloaded, never built here
    assert migrate.get("pull_policy", "missing") == "missing"      # a missing image downloads once
    uid = os.getuid()
    assert migrate["user"] == ("65532:65532" if uid == 0 else f"{uid}:{os.getgid()}")
    [mount] = migrate["volumes"]
    assert mount["type"] == "bind" and mount["read_only"] is True
    assert mount["source"] == str(compose_root / "apps/database/postgres/migrations")
    assert mount["target"] == "/migrate/migrations"
    assert mount["bind"]["create_host_path"] is False   # a missing folder fails, never migrates nothing


def test_raw_compose_cannot_guess_the_migration_user(compose_root: Path) -> None:
    raw = subprocess.run(
        ["docker", "compose", "--project-directory", str(compose_root), "--env-file", str(compose_root / ".env"),
         "-f", "docker/compose.base.yaml", "config", "--format", "json"],
        cwd=compose_root, env=render_env(compose_root), capture_output=True, text=True, check=False,
    )
    assert raw.returncode != 0
    assert "ctl sets it to the user running ctl" in raw.stderr

def test_compose_rejects_blank_storage_before_invoking_docker(tmp_path: Path) -> None:
    marker = tmp_path / "docker-invoked"
    script = 'source "$1"; marker=$2; docker() { : > "$marker"; }; export DATA_DIR=""; compose_cmd config'
    result = subprocess.run(
        ["bash", "-c", script, "bash", str(TEMPLATE / "scripts/common/_lib.sh"), str(marker)],
        env={"PATH": os.environ["PATH"], "CTL_ROOT": str(tmp_path)},
        capture_output=True, text=True, check=False,
    )
    assert result.returncode != 0
    assert "DATA_DIR is blank" in result.stderr
    assert not marker.exists()


def test_dev_preset_selects_only_data_core_with_loopback_ports(compose_root: Path) -> None:
    presets = yaml.safe_load((compose_root / "docker/presets.yaml").read_text())
    arguments = shlex.split(presets["dev"])
    assert arguments[arguments.index("--config") + 1] == "base"
    assert "+expose_db" in arguments
    selected = set(arguments[arguments.index("--services") + 1].split(","))
    # The data core is the engines alone; ctl dev runs the schema step through ctl db migrate.
    assert selected == {"postgres", "redis", "neo4j", "seaweedfs"}
    model = render(compose_root, "base", "m.expose_db")
    dependencies = set(selected)
    for service in selected:
        dependencies.update(model["services"][service].get("depends_on", {}))
    assert dependencies == selected
    assert not selected.intersection({"api", "engine", "web", "dashboard", "migrate", "neo4j-init", "seaweedfs-init"})
    for service in selected:
        # ctl dev db starts the core with --no-build, so every engine is a pulled image
        assert "build" not in model["services"][service]
        assert model["services"][service]["ports"]
        assert all(port["host_ip"] == "127.0.0.1" for port in model["services"][service]["ports"])


def test_base_is_self_contained_without_development_proxy(compose_root: Path) -> None:
    model = render(compose_root, "base")
    assert set(model["services"]) == {"api", "engine", "web", "dashboard", "postgres", "redis", "neo4j", "seaweedfs", "migrate", "neo4j-init", "seaweedfs-init"}
    assert all(not service.get("ports") and service.get("network_mode") != "host" for service in model["services"].values())
    assert not (compose_root / "docker/compose.db.yaml").exists()
    assert not (compose_root / "docker/compose.dev.yaml").exists()


def test_seaweedfs_listens_only_through_s3_and_is_healthy_only_when_it_accepts_writes(compose_root: Path) -> None:
    model = render(compose_root, "base", "m.expose_db", S3_ACCESS_KEY="synthetic-access", S3_SECRET_KEY="synthetic-secret")
    store = model["services"]["seaweedfs"]
    # weed is process 1 without an init, and it never reaps what a health check leaves behind
    assert store["init"] is True
    command = store["command"] if isinstance(store["command"], list) else shlex.split(store["command"])
    assert {"-ip=127.0.0.1", "-ip.bind=127.0.0.1", "-s3.ip.bind=0.0.0.0"} <= set(command)
    assert [(port["target"], port["host_ip"]) for port in store["ports"]] == [(8333, "127.0.0.1")]
    assert store["environment"] == {"AWS_ACCESS_KEY_ID": "synthetic-access", "AWS_SECRET_ACCESS_KEY": "synthetic-secret"}
    assert [volume["target"] for volume in store["volumes"]] == ["/data"]
    assert store["volumes"][0]["source"].endswith("/data/seaweedfs")
    probe = " ".join(store["healthcheck"]["test"])
    assert not re.search(r"(^|[^A-Za-z0-9_.-])timeout([^A-Za-z0-9_.-]|$)", probe)
    assert "--max-time" in probe and "/dir/lookup?collection=_readiness_probe" in probe and "= 404" in probe
    init = model["services"]["seaweedfs-init"]
    assert init["depends_on"]["seaweedfs"]["condition"] == "service_healthy"
    assert init["image"] == store["image"]
    api = model["services"]["api"]
    assert api["environment"]["S3_ENDPOINT"] == "http://seaweedfs:8333"
    assert api["depends_on"]["seaweedfs-init"]["condition"] == "service_completed_successfully"
