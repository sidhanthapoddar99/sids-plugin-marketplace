"""The container log archive (scripts/common/_container-logs.sh), against a recording docker stand-in.

Docker deletes a container's logs with the container, so ctl up, down and clean copy them to
LOGS_DIR/containers/<UTC stamp>/ first. These tests prove what lands where, that a second archive
copies only the new lines, that nothing it meets fails its caller, and the retention.
"""

import gzip
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
COMMON = TEMPLATE / "scripts/common"
STAMP = "%Y%m%d-%H%M%S"

SHIM = r'''
import json
import os
import sys
from pathlib import Path

root = Path(os.environ["CTL_ROOT"])
args = sys.argv[1:]
with (root / "calls.jsonl").open("a") as stream:
    stream.write(json.dumps(args) + "\n")
fixture = json.loads((root / "fixture.json").read_text())
containers = {c["id"]: c for c in fixture.get("containers", [])}
if args[:2] == ["container", "ls"]:
    if fixture.get("ls_exit"):
        sys.exit(fixture["ls_exit"])
    assert "--filter" in args and args[args.index("--filter") + 1] == "label=com.docker.compose.project=fixture"
    print("\n".join(containers))
elif args[:2] == ["container", "inspect"]:
    for ident in args[4:]:
        c = containers[ident]
        print("\t".join([ident, c["service"], c.get("number", "1"), c.get("oneoff", "False")]))
elif args[:2] == ["container", "logs"]:
    c = containers[args[-1]]
    if c.get("fail"):
        print("Error response from daemon: configured logging driver does not support reading", file=sys.stderr)
        sys.exit(1)
    since = args[args.index("--since") + 1] if "--since" in args else ""
    for stamp, text in c["lines"]:
        if stamp >= since:
            print(f"{stamp} {text}")
else:
    sys.exit(f"unexpected docker call: {args}")
'''


def project(root: Path, containers: list[dict], **options: object) -> dict[str, str]:
    root.mkdir(exist_ok=True)
    (root / "fixture.json").write_text(json.dumps({"containers": containers, **options}))
    binary = root / "bin"
    binary.mkdir(exist_ok=True)
    (binary / "docker").write_text(f"#!{sys.executable}\n" + SHIM)
    (binary / "docker").chmod(0o755)
    return {"PATH": f"{binary}{os.pathsep}{os.environ['PATH']}", "HOME": str(root), "CTL_ROOT": str(root),
            "BASE_DIR": str(root), "NO_COLOR": "1"}


def archive(env: dict[str, str], name: str = "fixture", **extra: str) -> subprocess.CompletedProcess[str]:
    script = 'set -euo pipefail; source "$1/_lib.sh"; source "$1/_container-logs.sh"; container_logs_archive "$2"; echo "rc=$?"'
    return subprocess.run(["bash", "-c", script, "bash", str(COMMON), name], env={**env, **extra},
                          capture_output=True, text=True, timeout=30)


def runs(root: Path) -> list[Path]:
    return sorted(path for path in (root / "logs/containers").glob("*") if path.name != ".since")


def read(path: Path) -> list[str]:
    return gzip.decompress(path.read_bytes()).decode().splitlines()


def container(ident: str, service: str, *lines: tuple[str, str], **labels: str) -> dict:
    return {"id": ident * 64, "service": service, "lines": list(lines), **labels}


T1, T2, T3 = "2026-12-04T10:00:00.000000001Z", "2026-12-04T10:00:01.500000000Z", "2026-12-04T10:05:00.000000000Z"


def test_each_container_gets_one_file_named_by_service_replica_or_run(tmp_path: Path) -> None:
    env = project(tmp_path, [
        container("a", "api", (T1, "api started"), (T2, "GET /health 200")),
        container("b", "api", (T1, "second replica"), number="2"),
        container("c", "migrate", (T1, "Applied 1/migrate init"), oneoff="True"),
        container("d", "postgres", (T1, "database system is ready")),
    ])
    result = archive(env)
    assert result.returncode == 0 and "rc=0" in result.stdout, result.stderr
    [run] = runs(tmp_path)
    datetime.strptime(run.name, STAMP)
    assert sorted(path.name for path in run.iterdir()) == [
        "api-2.log.gz", "api.log.gz", "migrate-run-cccccccccccc.log.gz", "postgres.log.gz"]
    assert read(run / "api.log.gz") == [f"{T1} api started", f"{T2} GET /health 200"]
    assert "container logs: 4 kept in logs/containers/" in result.stdout


def test_a_second_archive_copies_only_the_lines_since_the_last_one(tmp_path: Path) -> None:
    env = project(tmp_path, [container("a", "postgres", (T1, "ready"), (T2, "checkpoint"))])
    archive(env)
    assert (tmp_path / "logs/containers/.since" / ("a" * 64)).read_text().strip() == T2
    project(tmp_path, [container("a", "postgres", (T1, "ready"), (T2, "checkpoint"), (T3, "shutdown"))])
    archive(env)
    first, second = runs(tmp_path)   # a second run in the same second gets a folder of its own
    assert read(first / "postgres.log.gz") == [f"{T1} ready", f"{T2} checkpoint"]
    # The read is inclusive, so the boundary line repeats and no line is ever lost.
    assert read(second / "postgres.log.gz") == [f"{T2} checkpoint", f"{T3} shutdown"]
    calls = [json.loads(line) for line in (tmp_path / "calls.jsonl").read_text().splitlines()]
    logs = [call for call in calls if call[:2] == ["container", "logs"]]
    assert "--since" not in logs[0] and logs[1][logs[1].index("--since") + 1] == T2


def test_nothing_new_leaves_no_folder(tmp_path: Path) -> None:
    env = project(tmp_path, [container("a", "redis")])
    result = archive(env)
    assert "rc=0" in result.stdout, result.stderr
    assert runs(tmp_path) == []
    assert "kept in" not in result.stdout


def test_a_container_docker_cannot_read_is_named_and_the_rest_are_kept(tmp_path: Path) -> None:
    env = project(tmp_path, [container("a", "api", (T1, "up")), container("b", "web", fail=True)])
    result = archive(env)
    assert "rc=0" in result.stdout, result.stderr
    assert "container logs of web not archived: docker could not read them" in result.stderr
    [run] = runs(tmp_path)
    assert [path.name for path in run.iterdir()] == ["api.log.gz"]


@pytest.mark.parametrize(("env_change", "warning"), [
    ({"ls_exit": 1}, "docker could not list the containers of fixture"),
    ({}, "compose named no project"),
], ids=["docker-fails", "no-project"])
def test_an_archive_that_cannot_run_warns_and_never_fails_its_caller(
    tmp_path: Path, env_change: dict, warning: str
) -> None:
    env = project(tmp_path, [container("a", "api", (T1, "up"))], **env_change)
    result = archive(env, name="fixture" if env_change else "")
    assert result.returncode == 0 and "rc=0" in result.stdout, result.stderr
    assert warning in result.stderr
    assert runs(tmp_path) == []


def aged(root: Path, days: float) -> Path:
    path = root / "logs/containers" / (datetime.now(timezone.utc) - timedelta(days=days)).strftime(STAMP)
    path.mkdir(parents=True)
    (path / "api.log.gz").write_bytes(gzip.compress(b"old\n"))
    return path


@pytest.mark.parametrize(("keep", "kept_days"), [
    ("", [1, 59]), ("7", [1]), ("0", [1, 59, 61, 400]),
], ids=["default-60", "seven", "zero-keeps-all"])
def test_retention_deletes_run_folders_older_than_the_setting(tmp_path: Path, keep: str, kept_days: list) -> None:
    env = project(tmp_path, [])
    folders = {days: aged(tmp_path, days) for days in (1, 59, 61, 400)}
    other = tmp_path / "logs/containers/notes"
    other.mkdir()
    result = archive(env, CONTAINER_LOGS_KEEP_DAYS=keep)
    assert "rc=0" in result.stdout, result.stderr
    assert sorted(days for days, path in folders.items() if path.exists()) == kept_days
    assert other.exists()


def test_a_retention_that_is_no_number_deletes_nothing_and_says_so(tmp_path: Path) -> None:
    env = project(tmp_path, [])
    old = aged(tmp_path, 400)
    result = archive(env, CONTAINER_LOGS_KEEP_DAYS="forever")
    assert "rc=0" in result.stdout, result.stderr
    assert old.exists()
    assert "CONTAINER_LOGS_KEEP_DAYS=forever is not a whole number of days, so no container log archive was deleted" in result.stderr


DOWN_SHIM = r'''
args = sys.argv[1:]
if args[0] == "container":
    pass   # handled by the archive shim below
elif args[0] == "info":
    sys.exit(0)
elif "compose" in args[:1] and "config" in args:
    print(json.dumps({"name": "fixture", "services": {}}))
    sys.exit(0)
elif "compose" in args[:1] and "down" in args:
    with (root / "calls.jsonl").open("a") as stream:
        stream.write(json.dumps(args) + "\n")
    sys.exit(0)
'''


def test_ctl_down_keeps_the_logs_before_compose_removes_the_containers(tmp_path: Path) -> None:
    import shutil
    root = tmp_path / "repo"
    env = project(root, [container("a", "api", (T1, "api started"))])
    shim = SHIM.replace("fixture = json.loads", DOWN_SHIM + "fixture = json.loads", 1)
    # The down branch runs before the archive's own dispatch, and must not reach its catch-all.
    shim = shim.replace('\nelse:\n    sys.exit(f"unexpected docker call: {args}")\n',
                        '\nelif args[0] != "info" and "compose" not in args[:1]:\n    sys.exit(f"unexpected docker call: {args}")\n')
    (root / "bin/docker").write_text(f"#!{sys.executable}\n" + shim)
    shutil.copy(TEMPLATE / "ctl", root / "ctl")
    shutil.copytree(TEMPLATE / "scripts", root / "scripts")
    (root / "docker").mkdir()
    shutil.copy(TEMPLATE / "docker/compose.base.yaml", root / "docker/compose.base.yaml")
    (root / ".env").write_text("BASE_DIR=.\nLOGS_DIR=${BASE_DIR}/logs\n")
    result = subprocess.run(["bash", str(root / "ctl"), "down", "--remove-orphans"], env={**env, "WORKTREE_ONLY": "0"},
                            cwd=root, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    calls = [json.loads(line) for line in (root / "calls.jsonl").read_text().splitlines()]
    copied = calls.index(["container", "logs", "--timestamps", "a" * 64])
    down = next(i for i, call in enumerate(calls) if "down" in call)
    assert copied < down and calls[down][-2:] == ["down", "--remove-orphans"]
    [run] = runs(root)
    assert read(run / "api.log.gz") == [f"{T1} api started"]
