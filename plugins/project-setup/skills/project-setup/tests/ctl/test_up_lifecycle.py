"""Simulated Docker lifecycle tests using recording shims; no daemon is exercised."""

import gzip
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
COMMON = TEMPLATE / "scripts/common"
UP = TEMPLATE / "scripts/container/up.sh"

SHIM = r'''
import json
import os
import sys
import time
from pathlib import Path

root = Path(os.environ["CTL_ROOT"])
args = sys.argv[1:]
with (root / "calls.jsonl").open("a") as stream:
    stream.write(json.dumps(args) + "\n")
fixture = json.loads((root / "fixture.json").read_text())
services = fixture["model"]["services"]
if args[0] == "container":   # the container log archive (_container-logs.sh)
    archived = fixture.get("archived", {})   # container id -> service
    if args[1] == "ls":
        print("\n".join(archived))
    elif args[1] == "inspect":
        print("\n".join(f"{ident}\t{archived[ident]}\t1\tFalse" for ident in args[4:]))
    elif args[1] == "logs":
        print("2026-12-04T10:00:00.000000000Z " + archived[args[-1]] + " said hello")
    sys.exit(0)
if args[0] == "inspect":
    for container in args[3:]:
        service = container.removeprefix("scoped-")
        counter = root / (service + ".count")
        count = int(counter.read_text()) if counter.exists() else 0
        counter.write_text(str(count + 1))
        frames = fixture.get("states", {}).get(service, [{"Status": "running"}])
        state = frames[min(count, len(frames) - 1)]
        if state["Status"] == "running":
            state.setdefault("Health", {"Status": "healthy"})
        print(json.dumps(state))
    sys.exit(0)
if args[0] == "info":
    sys.exit(0)
images = fixture.get("images", {})   # repository -> [{"tag": ..., "created": ...}]
if args[0] == "image":
    if args[1] == "ls":
        print("\n".join(f"{args[-1]}:{image['tag']}" for image in images.get(args[-1], [])))
    elif args[1] == "inspect":
        found = [{"Created": image["created"]} for ref in args[2:] for image in images[ref.rsplit(":", 1)[0]]
                 if image["tag"] == ref.rsplit(":", 1)[1]]
        print(json.dumps(found))
    elif args[1] == "rm":
        sys.exit(fixture.get("rm_exit", 0))
    sys.exit(0)
if args[0] == "ps":   # docker ps: the containers that use an image
    ancestor = next(part.removeprefix("ancestor=") for part in args if part.startswith("ancestor="))
    if ancestor in fixture.get("in_use", []):
        print("f1x7ure0c0n7")
    sys.exit(0)
commands = {"config", "version", "build", "up", "run", "ps", "stop", "logs"}
command = next((part for part in args if part in commands), "")
if command == "config":
    if "--services" in args:
        print("\n".join(services))
    elif "--format" in args:
        print(json.dumps(fixture["model"]))
elif command == "build":
    if "--help" in args:
        print("--with-dependencies" if fixture.get("build_supported", True) else "build")
    else:
        sys.exit(fixture.get("build_exit", 0))
elif command == "up":
    time.sleep(fixture.get("up_delay", 0))
    sys.exit(fixture.get("up_exit", 0))
elif command == "run":
    time.sleep(fixture.get("run_delay", 0))
    sys.exit(fixture.get("run_exit", 0))
elif command == "ps" and "--services" in args:
    print("\n".join(fixture.get("running", services)))
elif command == "ps":
    service = args[-1]
    if service not in fixture.get("missing", []):
        print("scoped-" + service)
elif command == "logs":
    print("fixture log stream", flush=True)
    if "logs_exit" in fixture:
        time.sleep(fixture.get("logs_delay", 0))
        sys.exit(fixture["logs_exit"])
    while True:
        time.sleep(0.1)
'''


def fixture_env(root: Path, services: dict, *, declared_checks: bool = True, **options: object) -> dict[str, str]:
    if declared_checks:
        services = {
            name: {"healthcheck": {"test": ["CMD", "fixture-ready"]}, **service}
            for name, service in services.items()
        }
    (root / "docker").mkdir()
    (root / "docker/compose.fixture.yaml").write_text("services: {}\n")
    (root / ".env").write_text("FIXTURE_ONLY=1\n")
    (root / "fixture.json").write_text(json.dumps({"model": {"name": "fixture", "services": services}, **options}))
    binary = root / "bin"
    binary.mkdir()
    docker = binary / "docker"
    docker.write_text(f"#!{sys.executable}\n" + SHIM)
    docker.chmod(0o755)
    return {
        "PATH": str(binary) + os.pathsep + os.environ["PATH"],
        "HOME": str(root),
        "CTL_ROOT": str(root),
        "NO_COLOR": "1",
    }


def command(*services: str, attach: int = 0, timeout: int = 3, schema: str = "", build: bool = True) -> list[str]:
    return [
        "bash", "-c",
        'set -euo pipefail; source "$1/_lib.sh"; source "$1/_compose_start.sh"; '
        'read -r -a SCHEMA_SVCS <<< "$2" || true; '
        'mapfile -t compose_base < <(compose_argv -f docker/compose.fixture.yaml); '
        'shift 2; compose_start "$@"',
        "bash", str(COMMON), schema, *([] if build else ["--no-build"]), str(attach), str(timeout), *services,
    ]


def run(env: dict[str, str], *services: str, **options: object) -> subprocess.CompletedProcess:
    return subprocess.run(command(*services, **options), env=env, text=True, capture_output=True, timeout=12)


def calls(root: Path, name: str) -> list[list[str]]:
    return [
        args for line in (root / "calls.jsonl").read_text().splitlines()
        if name in (args := json.loads(line)) and "--help" not in args
    ]


def test_build_failure_never_activates(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {"build": "."}}, build_exit=17)
    result = run(env, "api")
    assert result.returncode == 17, result.stderr
    assert not calls(tmp_path, "up")


def test_build_closure_precedes_activation_and_runtime_scope(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {
        "api": {"build": {"additional_contexts": {"base": "service:builder"}},
                "depends_on": {"db": {"condition": "service_healthy"}}},
        "db": {"build": ".", "healthcheck": {"test": ["CMD", "ready"]}},
        "builder": {"build": "."},
        "other": {"build": "."},
    }, states={"db": [{"Status": "running", "Health": {"Status": "healthy"}}]})
    result = run(env, "api")
    assert result.returncode == 0, result.stderr
    recorded = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    build = calls(tmp_path, "build")[0]
    activation = calls(tmp_path, "up")[0]
    assert build[-3:] == ["build", "--with-dependencies", "api"]
    assert activation[-4:] == ["up", "-d", "--no-build", "api"]
    assert recorded.index(build) < recorded.index(activation)
    assert {entry[-1] for entry in calls(tmp_path, "ps")} == {"api", "db"}
    assert all("--project-directory" in entry for entry in calls(tmp_path, "ps"))
    assert all(entry[-1].startswith("scoped-") for entry in calls(tmp_path, "inspect"))


def test_all_services_build_without_subset(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}, "web": {}})
    assert run(env).returncode == 0
    assert calls(tmp_path, "build")[0][-2:] == ["build", "--with-dependencies"]
    assert {entry[-1] for entry in calls(tmp_path, "ps")} == {"api", "web"}


SCHEMA_MODEL = {
    "api": {"depends_on": {"migrate": {"condition": "service_completed_successfully"}}},
    "migrate": {},
}


def test_a_migration_runs_to_its_end_before_the_start_up_limit_begins(tmp_path: Path) -> None:
    # The migration takes longer than the whole start-up limit, and the start still succeeds.
    env = fixture_env(tmp_path, SCHEMA_MODEL, run_delay=2.5,
                      states={"migrate": [{"Status": "exited", "ExitCode": 0}]})
    result = run(env, "api", timeout=2, schema="migrate")
    assert result.returncode == 0, result.stderr
    recorded = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    schema = calls(tmp_path, "run")
    assert [entry[-4:] for entry in schema] == [["run", "--rm", "-T", "migrate"]]
    assert recorded.index(schema[0]) < recorded.index(calls(tmp_path, "up")[0])


def test_container_logs_are_kept_before_the_migration_and_the_up_recreate_anything(tmp_path: Path) -> None:
    ident = "a" * 64
    env = fixture_env(tmp_path, SCHEMA_MODEL, archived={ident: "api"},
                      states={"migrate": [{"Status": "exited", "ExitCode": 0}]})
    result = run(env, "api", schema="migrate")
    assert result.returncode == 0, result.stderr
    recorded = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    copied = recorded.index(["container", "logs", "--timestamps", ident])
    assert copied < recorded.index(calls(tmp_path, "run")[0]) < recorded.index(calls(tmp_path, "up")[0])
    [archive] = (tmp_path / "logs/containers").glob("2*/api.log.gz")
    assert b"api said hello" in gzip.decompress(archive.read_bytes())


def test_a_container_log_archive_that_fails_never_stops_the_start(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, archived={"not-an-id": "api"})
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs/containers").write_text("a file where the folder should be\n")
    result = run(env, "api")
    assert result.returncode == 0, result.stderr
    assert calls(tmp_path, "up")


def test_a_failed_migration_starts_no_app(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, SCHEMA_MODEL, run_exit=3)
    result = run(env, "api", schema="migrate")
    assert result.returncode == 3, result.stderr
    assert "migrate failed (status 3), so no app was started" in result.stderr
    assert not calls(tmp_path, "up")


def test_a_service_outside_the_schema_list_is_not_run_first(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, SCHEMA_MODEL, states={"migrate": [{"Status": "exited", "ExitCode": 0}]})
    assert run(env, "api").returncode == 0
    assert not calls(tmp_path, "run")


def test_missing_build_dependency_support_fails_before_activation(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, build_supported=False)
    result = run(env)
    assert result.returncode != 0
    assert "--with-dependencies is required" in result.stderr
    assert not calls(tmp_path, "build")
    assert not calls(tmp_path, "up")


@pytest.mark.parametrize("explicit", [True, False])
@pytest.mark.parametrize("exit_code", [0, 9])
def test_oneshot_completion_is_explicit_or_a_dependency_condition(
    tmp_path: Path, explicit: bool, exit_code: int,
) -> None:
    services = {"schema": {}}
    if not explicit:
        services["api"] = {"depends_on": {"schema": {"condition": "service_completed_successfully"}}}
    env = fixture_env(tmp_path, services, states={"schema": [
        {"Status": "running"}, {"Status": "exited", "ExitCode": exit_code},
    ]})
    result = run(env, schema="schema" if explicit else "")
    assert (result.returncode == 0) == (exit_code == 0), result.stderr
    assert not calls(tmp_path, "stop")


def test_zero_exit_of_long_running_service_is_failure(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, states={"api": [{"Status": "exited", "ExitCode": 0}]})
    assert run(env).returncode != 0


@pytest.mark.parametrize("state", [{"Status": "running", "Health": None}, {"Status": "running", "Health": {"Status": "starting"}}])
def test_declared_healthcheck_requires_health_and_times_out(tmp_path: Path, state: dict) -> None:
    env = fixture_env(tmp_path, {"api": {"healthcheck": {"test": ["CMD", "ready"]}}}, states={"api": [state]})
    result = run(env, timeout=1)
    assert result.returncode != 0
    assert "timed out" in result.stderr or "not ready" in result.stderr


def test_activation_wait_is_bounded(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, up_delay=30)
    before = time.monotonic()
    result = run(env, timeout=1)
    assert result.returncode != 0
    assert time.monotonic() - before < 5
    assert not calls(tmp_path, "stop")


def test_missing_replica_is_not_ready(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {"deploy": {"replicas": 2}}})
    assert run(env, timeout=1).returncode != 0


@pytest.mark.parametrize("service", [{}, {"healthcheck": {}}, {"healthcheck": {"disable": True}}, {"healthcheck": {"test": ["NONE"]}}])
def test_required_long_running_service_needs_declared_readiness(tmp_path: Path, service: dict) -> None:
    env = fixture_env(tmp_path, {"api": service}, declared_checks=False)
    result = run(env)
    assert result.returncode != 0
    assert "needs an enabled Compose readiness healthcheck" in result.stderr
    assert not calls(tmp_path, "build")
    assert not calls(tmp_path, "up")


def test_unhealthy_container_fails_readiness(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, states={"api": [
        {"Status": "running", "Health": {"Status": "unhealthy"}},
    ]})
    assert run(env).returncode != 0


@pytest.mark.parametrize("required", [True, False])
def test_optional_dependency_failure_only_blocks_when_required(tmp_path: Path, required: bool) -> None:
    env = fixture_env(tmp_path, {
        "api": {"depends_on": {"cache": {"required": required, "condition": "service_started"}}},
        "cache": {},
    }, states={"cache": [{"Status": "exited", "ExitCode": 4}]})
    result = run(env, "api")
    assert (result.returncode == 0) == (not required)
    if not required:
        assert "optional dependency cache" in result.stderr


def test_explicitly_selected_optional_dependency_is_required(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {
        "api": {"depends_on": {"cache": {"required": False}}}, "cache": {},
    }, missing=["cache"])
    assert run(env, "api", "cache", timeout=1).returncode != 0


def test_required_path_wins_over_optional_path(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {
        "api": {"depends_on": {"cache": {"required": False}, "worker": {}}},
        "worker": {"depends_on": {"cache": {}}}, "cache": {},
    }, missing=["cache"])
    assert run(env, "api", timeout=1).returncode != 0


def test_absent_optional_service_does_not_trigger_global_lookup(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {
        "api": {"depends_on": {"cache": {"required": False}}}, "cache": {},
    }, missing=["cache"])
    result = run(env, "api")
    assert result.returncode == 0, result.stderr
    assert [entry[-1] for entry in calls(tmp_path, "inspect")] == ["scoped-api"]


@pytest.mark.parametrize("exit_code", [0, 7])
def test_foreground_log_exit_is_propagated(tmp_path: Path, exit_code: int) -> None:
    env = fixture_env(tmp_path, {"api": {}}, logs_exit=exit_code)
    result = run(env, attach=1)
    assert result.returncode == (exit_code or 1), result.stderr
    assert "fixture log stream" in result.stdout
    assert not calls(tmp_path, "stop")


def test_foreground_successful_oneshot_logs_can_end_normally(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"schema": {}}, declared_checks=False, logs_exit=0,
                      states={"schema": [{"Status": "exited", "ExitCode": 0}]})
    result = run(env, attach=1, schema="schema")
    assert result.returncode == 0, result.stderr


def test_foreground_runtime_failure_does_not_roll_back(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, states={"api": [
        {"Status": "running"}, {"Status": "exited", "ExitCode": 8},
    ]})
    result = run(env, attach=1)
    assert result.returncode != 0
    assert not calls(tmp_path, "stop")


def test_log_stream_success_cannot_hide_container_exit(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, logs_exit=0, logs_delay=0.2, states={"api": [
        {"Status": "running"}, {"Status": "running"}, {"Status": "exited", "ExitCode": 0},
    ]})
    result = run(env, attach=1)
    assert result.returncode != 0
    assert not calls(tmp_path, "stop")


@pytest.mark.parametrize("phase", ["up", "logs"])
def test_foreground_interrupt_stops_only_selected_project_services(tmp_path: Path, phase: str) -> None:
    env = fixture_env(tmp_path, {"api": {"depends_on": {"db": {}}}, "db": {}, "other": {}},
                      up_delay=30 if phase == "up" else 0)
    process = subprocess.Popen(command("api", attach=1), env=env, text=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if (tmp_path / "calls.jsonl").exists() and calls(tmp_path, phase):
                break
            time.sleep(0.05)
        else:
            pytest.fail(f"foreground {phase} never started")
        os.killpg(process.pid, signal.SIGINT)
        process.communicate(timeout=5)
        assert process.returncode != 0
        stopped = calls(tmp_path, "stop")
        assert len(stopped) == 1
        assert stopped[0][-5:] == ["stop", "--timeout", "5", "api", "db"]
        assert "--project-directory" in stopped[0]
    finally:
        if process.poll() is None:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()


def test_up_dry_run_never_builds_or_activates(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}})
    result = subprocess.run(["bash", str(UP), "--config", "fixture", "--nqa", "--dry-run"],
                            env=env, text=True, capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert "dry-run" in result.stdout
    assert not calls(tmp_path, "build")
    assert not calls(tmp_path, "up")


def test_up_runs_the_lifecycle_helper(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, build_exit=17)
    result = subprocess.run(["bash", str(UP), "--config", "fixture", "--nqa", "-y"],
                            env=env, text=True, capture_output=True, timeout=5)
    assert result.returncode == 17, result.stderr
    assert not calls(tmp_path, "up")


def test_up_rejects_blank_storage_before_any_docker_call(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}})
    env["DATA_DIR"] = ""
    result = subprocess.run(["bash", str(UP), "--config", "fixture", "--nqa", "-y"],
                            env=env, text=True, capture_output=True, timeout=5)
    assert result.returncode != 0
    assert "DATA_DIR is blank" in result.stderr
    assert not (tmp_path / "calls.jsonl").exists()


def test_no_build_start_makes_no_build_call(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {"build": "."}, "db": {}}, build_exit=17, build_supported=False)
    result = run(env, "api", "db", build=False)
    assert result.returncode == 0, result.stderr
    recorded = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    assert not [entry for entry in recorded if "build" in entry]
    assert calls(tmp_path, "up")[0][-5:] == ["up", "-d", "--no-build", "api", "db"]


def test_up_no_build_starts_without_building(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}}, build_exit=17)
    result = subprocess.run(["bash", str(UP), "--config", "fixture", "--nqa", "-y", "--no-build"],
                            env=env, text=True, capture_output=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert not calls(tmp_path, "build")
    assert calls(tmp_path, "up")
    assert "build --with-dependencies" not in result.stdout


def test_a_stored_no_build_flag_is_refused(tmp_path: Path) -> None:
    env = fixture_env(tmp_path, {"api": {}})
    (tmp_path / "docker/presets.yaml").write_text('fast: "--config fixture --no-build"\n')
    result = subprocess.run(["bash", str(UP), "preset", "fast", "-y"],
                            env=env, text=True, capture_output=True, timeout=5)
    assert result.returncode != 0
    assert "'--no-build'" in result.stderr
    assert not (tmp_path / "calls.jsonl").exists()
