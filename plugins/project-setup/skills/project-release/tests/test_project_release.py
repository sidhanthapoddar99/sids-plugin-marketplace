"""The project-release skill's add-ons: the workflow files, scripts/add.sh and the curl installer.

The workflows are checked for the rules every one follows (actions pinned by commit, read-only default
permissions, the scripts they run, the release shape) and with actionlint when it can run. add.sh runs
for real on a scratch repo made from the project-setup template. The installer runs under the system
sh (dash on Debian and Ubuntu) against a local HTTP server that plays GitHub's releases API and its
downloads, with uname faked per test, so each system, each refusal and the checksum are proven.
"""

import hashlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
import threading
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[1]
SETUP_TEMPLATE = SKILL.parent / "project-setup/template"
WORKFLOWS = SKILL / "template/.github/workflows"
ADD = SKILL / "scripts/add.sh"
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "TEST FIXTURE", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "TEST FIXTURE", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}


# ── the workflow files ───────────────────────────────────────────────────────────────────────────

WORKFLOW_FILES = sorted(WORKFLOWS.glob("*.yml"))
RELEASE_FILES = [p for p in WORKFLOW_FILES if p.name.startswith("release-")]


def test_the_template_holds_the_gate_and_every_release_kind():
    assert [f.name for f in WORKFLOW_FILES] == ["gate.yml", "release-crate.yml", "release-files.yml",
                                                "release-image.yml", "release-npm.yml", "release-pypi.yml"]


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=lambda p: p.name)
def test_every_action_is_pinned_by_commit_and_permissions_start_read_only(path):
    text = path.read_text()
    uses = re.findall(r"uses:\s*(\S+)", text)
    assert uses
    for ref in uses:
        assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), f"{path.name}: {ref} is not pinned to a commit"
    assert "\npermissions:\n  contents: read\n" in text
    assert "persist-credentials: false" in text
    assert "secrets." not in text.replace("secrets.GITHUB_TOKEN", "")


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=lambda p: p.name)
def test_every_script_a_workflow_runs_ships_in_the_project_setup_template(path):
    for script in re.findall(r"(scripts/release/[\w.-]+\.sh)", path.read_text()):
        assert (SETUP_TEMPLATE / script).is_file(), f"{path.name} runs {script}, which the template lacks"


@pytest.mark.parametrize("path", RELEASE_FILES, ids=lambda p: p.name)
def test_a_release_waits_for_the_gate_publishes_once_and_tags_after_publishing(path):
    text = path.read_text()
    kind = path.stem.removeprefix("release-")
    assert re.search(rf"^  RELEASE: {kind}\s", text, re.M), "ctl release status reads RELEASE"
    assert re.search(r"^  PART: <part>\s", text, re.M)
    assert "workflows: [gate]" in text and "github.event.workflow_run.conclusion == 'success'" in text
    assert "github.event.workflow_run.event == 'push'" in text
    assert "scripts/release/published.sh" in text and "needs.plan.outputs.state == 'new'" in text
    assert "RELEASE_SHA: ${{ needs.plan.outputs.sha }}" in text and "GITHUB_SHA:" not in text
    assert text.rstrip().splitlines()[-1].lstrip().startswith("run: bash scripts/release/github-release.sh")


def test_the_files_workflow_names_files_the_way_the_installer_reads_them():
    text = (WORKFLOWS / "release-files.yml").read_text()
    assert 'name="$PART-$VERSION-$OS-$ARCH"' in text and '"$GITHUB_WORKSPACE/dist/$name.tar.gz"' in text
    installer = (SKILL / "template/scripts/release/install.sh").read_text()
    assert 'suffix="-$os-$arch.tar.gz"' in installer and '"/$PART-$version$suffix"' in installer
    for os_name, arch in (("linux", "amd64"), ("linux", "arm64"), ("darwin", "arm64"), ("windows", "amd64")):
        assert f"os: {os_name}," in text and re.search(rf"os: {os_name},\s+arch: {arch}", text)


def actionlint() -> list[str] | None:
    found = shutil.which("actionlint")
    if found and subprocess.run([found, "-version"], capture_output=True).returncode == 0:
        return [found]
    if shutil.which("mise") and subprocess.run(["mise", "exec", "actionlint@latest", "--", "actionlint", "-version"],
                                               capture_output=True).returncode == 0:
        return ["mise", "exec", "actionlint@latest", "--", "actionlint"]
    return None


@pytest.mark.skipif(actionlint() is None, reason="actionlint is not installed (mise exec actionlint@latest)")
def test_actionlint_passes_every_workflow():
    result = subprocess.run([*actionlint(), "-no-color", *map(str, WORKFLOW_FILES)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


# ── add.sh ───────────────────────────────────────────────────────────────────────────────────────

def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", *args], env={**os.environ, **GIT_ENV},
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A repo made from the project-setup template's ctl and scripts/, with two parts."""
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy(SETUP_TEMPLATE / "ctl", root / "ctl")
    shutil.copytree(SETUP_TEMPLATE / "scripts", root / "scripts")
    versions = root / "scripts/release/versions.sh"
    versions.write_text(versions.read_text().replace(
        "VERSION_PARTS=(\n)", 'VERSION_PARTS=(\n  "cli apps/cli/Cargo.toml"\n  "ui apps/packages/ui/package.json"\n)'))
    (root / "apps/cli").mkdir(parents=True)
    (root / "apps/cli/Cargo.toml").write_text('[package]\nname = "cli"\nversion = "1.4.0"\n')
    (root / "apps/packages/ui").mkdir(parents=True)
    (root / "apps/packages/ui/package.json").write_text('{ "name": "@acme/ui", "version": "0.3.0" }\n')
    git(root, "init", "-q", "-b", "trunk")
    git(root, "remote", "add", "origin", "https://github.com/acme/tool.git")
    return root


def add(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(ADD), *args, "--repo", str(root)], capture_output=True, text=True,
                          env={**os.environ, **GIT_ENV}, timeout=60)


def env_value(text: str, key: str) -> str:
    return re.search(rf"^  {key}: (\S+)", text, re.M).group(1)


def test_add_writes_a_release_workflow_with_the_part_the_values_and_the_branch(project):
    result = add(project, "files", "cli", "BIN=cli", "DIR=apps/cli")
    assert result.returncode == 0, result.stderr
    text = (project / ".github/workflows/release-cli.yml").read_text()
    assert (env_value(text, "PART"), env_value(text, "BIN"), env_value(text, "DIR"), env_value(text, "TOOL")) == \
        ("cli", "cli", "apps/cli", "rust")
    assert "branches: [trunk]" in text and "branches: [main]" not in text
    assert "# [ADAPT] the part's name in VERSION_PARTS" in text, "the comment stays"
    assert "add.sh gate" in result.stdout, "a release without the gate is pointed at it"


def test_add_lists_what_is_still_to_fill(project):
    result = add(project, "image", "cli")
    assert result.returncode == 0
    for key in ("IMAGE: ghcr.io/<owner>/<image>", "CONTEXT: apps/<app>", "LICENSE: <SPDX id, such as MIT>"):
        assert key in result.stdout


def test_add_refuses_an_unknown_part_kind_key_and_an_existing_file(project):
    assert "no part named web" in add(project, "npm", "web").stderr
    assert "unknown kind" in add(project, "maven", "cli").stderr
    assert "has no env key NOPE" in add(project, "crate", "cli", "NOPE=1").stderr
    assert add(project, "gate").returncode == 0
    again = add(project, "gate")
    assert again.returncode == 1 and "exists" in again.stderr
    assert not (project / ".github/workflows/release-web.yml").exists()


def test_add_refuses_a_repo_without_the_release_helpers(project):
    (project / "scripts/release/published.sh").unlink()
    result = add(project, "gate")
    assert result.returncode == 1 and "take scripts/release/ from the project-setup template" in result.stderr


def test_a_workflow_from_add_passes_ctl_check_and_shows_in_release_status(project):
    assert add(project, "crate", "cli", "CRATE=cli", "DIR=apps/cli").returncode == 0
    script = project / "scripts/config/check.sh"
    text = subprocess.run(["bash", str(script)], cwd=project, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, env={**os.environ, **GIT_ENV, "NO_COLOR": "1", "CTL_ROOT": str(project)}).stdout
    section = text[text.index("▸ releases"):text.index("▸", text.index("▸ releases") + 1)]
    assert "1 release workflow(s), each naming a known part" in section, section


# ── the curl installer ───────────────────────────────────────────────────────────────────────────

def tarball(member: str, body: bytes) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo(member)
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))
    return data.getvalue()


class GitHub:
    """Plays GET /repos/acme/tool/releases and the release downloads under /dl/<tag>/<file>."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.releases: list[dict] = []
        self.auth: list[str] = []
        hub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                hub.auth.append(self.headers.get("Authorization", ""))
                if self.path.startswith("/repos/acme/tool/releases"):
                    body = json.dumps(hub.releases).encode()
                elif self.path in hub.files:
                    body = hub.files[self.path]
                else:
                    self.send_response(404); self.end_headers(); return
                self.send_response(200); self.end_headers(); self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.downloads = f"http://localhost:{self.server.server_port}"   # another host name, as on GitHub
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def release(self, tag: str, version: str, systems: list[str], *, bad_sum: str | None = None):
        assets, sums = [], []
        for system in systems:
            name = f"cli-{version}-{system}.tar.gz"
            body = tarball("cli", f"#!/bin/sh\necho cli {version} {system}\n".encode())
            self.files[f"/dl/{tag}/{name}"] = body
            digest = "0" * 64 if name == bad_sum else hashlib.sha256(body).hexdigest()
            sums.append(f"{digest}  {name}\n")
            assets.append({"name": name, "browser_download_url": f"{self.downloads}/dl/{tag}/{name}"})
        self.files[f"/dl/{tag}/SHA256SUMS"] = "".join(sums).encode()
        assets.append({"name": "SHA256SUMS", "browser_download_url": f"{self.downloads}/dl/{tag}/SHA256SUMS"})
        self.releases.insert(0, {"tag_name": tag, "assets": assets})


@pytest.fixture
def github():
    hub = GitHub()
    yield hub
    hub.server.shutdown()


@pytest.fixture
def installer(project) -> Path:
    assert add(project, "install", "cli", "BIN=cli").returncode == 0
    return project / "scripts/release/install-cli.sh"


def install(installer: Path, tmp_path: Path, github: GitHub, system: str = "Linux x86_64", *args: str,
            env: dict | None = None) -> subprocess.CompletedProcess:
    fake = tmp_path / "fake"
    fake.mkdir(exist_ok=True)
    kernel, machine = system.split()
    (fake / "uname").write_text(f'#!/bin/sh\ncase $1 in -s) echo {kernel} ;; -m) echo {machine} ;; esac\n')
    (fake / "uname").chmod(0o755)
    # As curl | sh runs it: the script on stdin, so $0 is sh and the file's folder is unknown.
    return subprocess.run(["sh", "-s", "--", *args], input=installer.read_text(), capture_output=True, text=True,
                          env={"PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(tmp_path / "home"),
                               "INSTALL_API": github.url, **(env or {})}, timeout=60)


def test_add_fills_the_installer_from_the_origin_remote(installer):
    text = installer.read_text()
    assert 'REPO="acme/tool"' in text and 'PART="cli"' in text and 'BIN="cli"' in text
    assert "raw.githubusercontent.com/acme/tool/trunk/scripts/release/install-cli.sh" in text
    assert "<owner>" not in text and "<part>" not in text and "<program>" not in text


@pytest.mark.parametrize("system, built", [("Linux x86_64", "linux-amd64"), ("Linux aarch64", "linux-arm64"),
                                           ("Darwin arm64", "darwin-arm64")])
def test_the_installer_installs_the_newest_build_for_this_system(installer, tmp_path, github, system, built):
    github.release("cli/v1.3.0", "1.3.0", ["linux-amd64", "linux-arm64", "darwin-arm64"])
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64", "linux-arm64", "darwin-arm64"])
    result = install(installer, tmp_path, github, system)
    assert result.returncode == 0, result.stderr
    program = tmp_path / "home/.local/bin/cli"
    assert program.stat().st_mode & 0o111
    assert subprocess.run([str(program)], capture_output=True, text=True).stdout == f"cli 1.4.0 {built}\n"
    assert "installed cli 1.4.0" in result.stdout and "is not on PATH" in result.stdout


def test_the_installer_takes_a_named_version_a_folder_and_skips_other_parts(installer, tmp_path, github):
    github.release("cli/v1.3.0", "1.3.0", ["linux-amd64"])
    github.release("ui/v9.0.0", "9.0.0", [])
    github.release("cli/v1.4.0", "1.4.0", ["darwin-arm64"])   # the newest has no linux file
    target = tmp_path / "bin"
    result = install(installer, tmp_path, github, "Linux x86_64", "--dir", str(target))
    assert result.returncode == 0, result.stderr
    assert "cli 1.3.0 linux-amd64" in (target / "cli").read_text()
    named = install(installer, tmp_path, github, "Linux x86_64", "--version", "v1.3.0", "--dir", str(target))
    assert named.returncode == 0 and "installed cli 1.3.0" in named.stdout


def test_the_installer_refuses_a_wrong_checksum_and_installs_nothing(installer, tmp_path, github):
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"], bad_sum="cli-1.4.0-linux-amd64.tar.gz")
    result = install(installer, tmp_path, github)
    assert result.returncode == 1 and "does not match its checksum" in result.stderr
    assert not (tmp_path / "home/.local/bin/cli").exists()


@pytest.mark.parametrize("system, args, says", [
    ("FreeBSD amd64", [], "covers Linux and macOS"),
    ("Linux riscv64", [], "no build for riscv64"),
    ("Linux x86_64", ["--version", "2.0.0"], "no cli 2.0.0 for linux-amd64"),
    ("Linux x86_64", ["--version", "latest"], "is not a version"),
    ("Linux x86_64", ["--bogus"], "unknown argument --bogus"),
])
def test_the_installer_refuses_what_it_cannot_install(installer, tmp_path, github, system, args, says):
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    result = install(installer, tmp_path, github, system, *args)
    assert result.returncode == 1 and says in result.stderr


def test_the_installer_sends_a_token_only_to_the_api(installer, tmp_path, github):
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    assert install(installer, tmp_path, github, env={"GITHUB_TOKEN": "s3cret"}).returncode == 0
    assert github.auth == ["Bearer s3cret", "", ""], "the API gets the token; the two downloads do not"
