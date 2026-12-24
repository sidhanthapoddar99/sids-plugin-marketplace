"""ctl dev builds a compiled app once at its start, never on an edit, and again only for --build."""

import os
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest


TEMPLATE = Path(__file__).resolve().parents[2] / "template"
# Serves the text of the "binary" the build wrote, as read at its own start.
SERVER = '''
import http.server, sys
port, binary, listener = sys.argv[1:]
text = open(binary, "rb").read()
class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(text)
    def log_message(self, *args): pass
server = http.server.HTTPServer(("127.0.0.1", int(port)), Handler)
import os; open(listener, "w").write(str(os.getpid()))
server.serve_forever()
'''

# A stand-in cargo for the template's own _apps.sh. A build fails on a source that says "broken", and
# otherwise writes a program that serves the source. Like the real one, `run` compiles first. The file
# next-edit is an edit that lands the moment a build has finished.
CARGO = """#!/usr/bin/env bash
set -eu
verb=$1; shift
echo "$verb" >> "$CTL_ROOT/cargo-calls"
target=${CARGO_TARGET_DIR:-apps/example-engine-rust/target}
while (( $# )); do case "$1" in --target-dir) target=$2; shift 2 ;; *) shift ;; esac; done
cd "$CTL_ROOT"
if grep -q broken source; then echo "error: could not compile" >&2; exit 101; fi
mkdir -p "$target/debug"
cp source "$target/debug/text"
printf '#!/bin/sh\\nexec "%s" "%s" "%s" "%s" "%s"\\n' "$FIXTURE_PYTHON" "$CTL_ROOT/server.py" "$ENGINE_PORT" \\
  "$(realpath "$target")/debug/text" "$CTL_ROOT/listener" > "$target/debug/api.new"
chmod +x "$target/debug/api.new"; mv "$target/debug/api.new" "$target/debug/api"
if [[ -f next-edit ]]; then mv next-edit source; fi
if [[ $verb == run ]]; then exec "$target/debug/api"; fi
"""


class Project:
    def __init__(self, root: Path) -> None:
        self.root, self.logs = root, root / "logs"
        shutil.copytree(TEMPLATE / "scripts", root / "scripts")
        (root / ".env").write_text(f"LOGS_DIR={self.logs}\n")
        (root / ".env.template").write_text("LOGS_DIR=./logs\n")
        (root / "server.py").write_text(SERVER)
        (root / "source").write_text("one")
        with socket.socket() as handle:
            handle.bind(("127.0.0.1", 0))
            self.port = handle.getsockname()[1]
        with (root / "scripts/common/_lib.sh").open("a") as stream:
            stream.write('\nrequire_tools() { :; }\ndocker() { return 1; }\n'
                         'port_pid() { local p; p=$(cat "$CTL_ROOT/listener" 2>/dev/null) || return 0; '
                         'if [[ -d /proc/$p ]]; then echo "$p"; fi; }\n')
        serve = shlex.join([sys.executable, str(root / "server.py"), str(self.port),
                            str(root / "binary"), str(root / "listener")])
        probe = shlex.join([sys.executable, "-c",
                            f"import urllib.request; urllib.request.urlopen('http://127.0.0.1:{self.port}/', timeout=.5)"])
        # A source that says "broken" fails the build before it writes the binary.
        build = "echo build >> builds; ! grep -q broken source && cp source binary"
        (root / "scripts/dev/_apps.sh").write_text(
            "app_names() { printf '%s\\n' engine page; }\nrust_app_names() { echo engine; }\n"
            "app_tools() { :; }\n"
            f"app_port() {{ echo {self.port}; }}\n"
            f"app_cmd() {{ printf '%s' {shlex.quote(serve)}; }}\n"
            f"app_build_cmd() {{ if [[ $1 == engine ]]; then printf '%s' {shlex.quote(build)}; fi; }}\n"
            f"app_ready_cmd() {{ printf '%s' {shlex.quote(probe)}; }}\n"
            "app_ready_timeout() { echo 5; }\n")
        self.env = {"PATH": os.environ["PATH"], "CTL_ROOT": str(root), "NO_COLOR": "1", "DATA_SVCS": ""}

    def command(self, *args: str) -> list[str]:
        return ["bash", str(self.root / "scripts/dev/dev.sh"), "--no-core", "--nqa", *args]

    def dev(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(self.command(*args), env=self.env, capture_output=True, text=True,
                              check=False, timeout=20)

    def builds(self) -> int:
        path = self.root / "builds"
        return len(path.read_text().splitlines()) if path.exists() else 0

    def served(self) -> str:
        with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=2) as answer:
            return answer.read().decode()

    def pid(self) -> int:
        return int((self.root / "listener").read_text())


@pytest.fixture
def project(tmp_path):
    made = Project(tmp_path / "project space")
    yield made
    subprocess.run(["bash", "-c", 'source "$1"; for r in "$2"/run/*.process; do [[ -d $r ]] && process_stop "$r"; done',
                    "bash", str(TEMPLATE / "scripts/common/_process.sh"), str(made.logs)],
                   capture_output=True, timeout=20, check=False)


def test_edits_build_nothing_until_build_is_asked(project: Project) -> None:
    started = project.dev("engine", "--detach")
    assert started.returncode == 0, started.stderr
    assert (project.builds(), project.served()) == (1, "one")
    for number in range(20):
        (project.root / "source").write_text(f"edit {number}")
    time.sleep(1)
    assert (project.builds(), project.served()) == (1, "one")
    # A second plain start reuses the running app and builds nothing either.
    assert project.dev("engine", "--detach").returncode == 0
    assert project.builds() == 1

    rebuilt = project.dev("--build")
    assert rebuilt.returncode == 0, rebuilt.stderr
    assert (project.builds(), project.served()) == (2, "edit 19")


def test_failed_build_keeps_the_running_app(project: Project) -> None:
    assert project.dev("engine", "--detach").returncode == 0
    pid = project.pid()
    (project.root / "source").write_text("broken")
    result = project.dev("--build", "engine")
    assert result.returncode != 0
    assert "the build of engine failed" in result.stderr
    assert (project.pid(), project.served()) == (pid, "one")


def test_failed_first_build_starts_nothing(project: Project) -> None:
    (project.root / "source").write_text("broken")
    assert project.dev("engine", "--detach").returncode != 0
    assert not (project.root / "listener").exists()
    assert not list((project.logs / "run").glob("*.process"))


def test_build_starts_an_app_that_is_down(project: Project) -> None:
    result = project.dev("--build")
    assert result.returncode == 0, result.stderr
    assert (project.builds(), project.served()) == (1, "one")


def test_build_refuses_an_app_without_a_build_step(project: Project) -> None:
    result = project.dev("--build", "page")
    assert result.returncode != 0
    assert "has no build step: it reloads by itself, or its start command builds it" in result.stderr
    assert project.builds() == 0


def test_build_refuses_a_foreign_listener(project: Project) -> None:
    (project.root / "binary").write_text("foreign")
    other = subprocess.Popen([sys.executable, str(project.root / "server.py"), str(project.port),
                              str(project.root / "binary"), str(project.root / "listener")], start_new_session=True)
    try:
        deadline = time.monotonic() + 5
        while not (project.root / "listener").exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        result = project.dev("--build")
        assert result.returncode != 0
        assert "a process ctl did not start" in result.stderr
        assert other.poll() is None
    finally:
        other.kill()
        other.wait()


def test_build_leaves_a_foreground_session_alone(project: Project) -> None:
    session = subprocess.Popen(project.command("engine"), env=project.env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True, start_new_session=True)
    try:
        for line in session.stdout:
            if "host processes ready" in line:
                break
        result = project.dev("--build")
        assert result.returncode != 0
        assert "foreground ctl dev" in result.stderr
        assert project.builds() == 1
        assert session.poll() is None
        assert project.served() == "one"
    finally:
        session.send_signal(signal.SIGINT)
        session.communicate(timeout=20)


def test_dry_run_prints_the_build_and_runs_none(project: Project) -> None:
    result = project.dev("--build", "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "echo build" in result.stdout
    assert project.builds() == 0


@pytest.mark.parametrize("target", [None, "target folder"])
def test_an_edit_after_the_build_cannot_stop_the_restart(project: Project, tmp_path: Path, target: str | None) -> None:
    """The template's own engine starts the program the build wrote, so the restart compiles nothing."""
    shutil.copy(TEMPLATE / "scripts/dev/_apps.sh", project.root / "scripts/dev/_apps.sh")
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "cargo").write_text(CARGO)
    (tools / "cargo").chmod(0o755)
    project.env |= {"PATH": f"{tools}:{os.environ['PATH']}", "FIXTURE_PYTHON": sys.executable,
                    "ENGINE_HOST": "127.0.0.1", "ENGINE_PORT": str(project.port)}
    if target:
        project.env["CARGO_TARGET_DIR"] = str(tmp_path / target)
    started = project.dev("engine", "--detach")
    assert started.returncode == 0, started.stderr
    assert project.served() == "one"

    (project.root / "source").write_text("two")
    (project.root / "next-edit").write_text("broken")
    rebuilt = project.dev("--build", "engine")
    assert rebuilt.returncode == 0, rebuilt.stderr
    assert (project.root / "source").read_text() == "broken"
    assert project.served() == "two"
    assert (project.root / "cargo-calls").read_text().split() == ["build", "build"]


def test_the_template_ships_no_compiling_watcher() -> None:
    for path in [TEMPLATE / ".mise.toml", *(TEMPLATE / "scripts").rglob("*")]:
        if path.is_file():
            text = path.read_text(errors="ignore")
            for tool in ("watchexec", "cargo-watch", "cargo watch", "bacon"):
                assert tool not in text, f"{path} names {tool}"
