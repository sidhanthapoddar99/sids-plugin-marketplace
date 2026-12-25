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
import yaml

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
    assert [f.name for f in WORKFLOW_FILES] == ["gate.yml", "release-crate.yml", "release-desktop.yml", "release-files.yml",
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
    # Only the desktop workflow reads secrets: Apple's, for signing, in the one step that signs.
    allowed = {"GITHUB_TOKEN"} | ({"APPLE_CERTIFICATE_P12", "APPLE_CERTIFICATE_PASSWORD", "APPLE_API_KEY_P8",
                                   "APPLE_API_KEY_ID", "APPLE_API_ISSUER"} if path.name == "release-desktop.yml" else set())
    assert set(re.findall(r"secrets\.(\w+)", text)) <= allowed
    if path.name == "release-desktop.yml":
        step = text[text.index("- name: Sign, package and notarize"):text.index("- uses: actions/upload-artifact", text.index("- name: Sign, package and notarize"))]
        assert text.count("secrets.APPLE_") == step.count("secrets.APPLE_") == 5


@pytest.mark.parametrize("path", WORKFLOW_FILES, ids=lambda p: p.name)
def test_every_script_a_workflow_runs_ships_in_the_project_setup_template(path):
    for script in re.findall(r"(scripts/release/[\w.-]+\.sh)", path.read_text()):
        assert (SETUP_TEMPLATE / script).is_file(), f"{path.name} runs {script}, which the template lacks"


@pytest.mark.parametrize("path", RELEASE_FILES, ids=lambda p: p.name)
def test_a_release_waits_for_the_gate_publishes_once_and_tags_after_publishing(path):
    text = path.read_text()
    kind = path.stem.removeprefix("release-")
    assert re.search(rf"^  RELEASE: {kind}\s", text, re.M), "ctl check reads RELEASE"
    assert re.search(r"^  PART: <part>\s", text, re.M) and re.search(r"^  TAG_PREFIX: <part>/v\s", text, re.M)
    assert "workflows: [gate]" in text and "github.event.workflow_run.conclusion == 'success'" in text
    assert "github.event.workflow_run.event == 'push'" in text
    assert "bash scripts/release/plan.sh \"$TAG_PREFIX\" \"$version\"" in text and "needs.plan.outputs.state == 'new'" in text
    # The group is the file, not the name: two parts of one kind never share a queue, where GitHub
    # would cancel the older waiting run.
    assert "&& github.workflow_ref || github.run_id" in text and "&& github.workflow ||" not in text
    assert "RELEASE_SHA: ${{ needs.plan.outputs.sha }}" in text and "GITHUB_SHA:" not in text
    assert text.rstrip().splitlines()[-1].lstrip().startswith('run: bash scripts/release/github-release.sh "$PART" "$TAG_PREFIX" "$VERSION"')
    assert "      VERSION: ${{ needs.plan.outputs.version }}" in text


def test_the_desktop_workflow_names_its_linux_files_the_way_the_installer_reads_them():
    text = (WORKFLOWS / "release-desktop.yml").read_text()
    assert '"$GITHUB_WORKSPACE/dist/$PART-$VERSION-linux-$ARCH.tar.gz"' in text
    assert "{ arch: amd64," in text and "{ arch: arm64," in text
    assert "$PART-$VERSION-darwin-universal.dmg" in text and "$PART-$VERSION-windows-amd64.zip" in text
    # A release needs all three systems built, or the version's release would lack one.
    assert "needs.linux.result == 'success' && needs.macos.result == 'success' && needs.windows.result == 'success'" in text


def test_add_writes_a_desktop_workflow(project):
    result = add(project, "desktop", "cli", "BIN=acme", "DIR=apps/cli", "APP_NAME=Acme Notes", "BUNDLE_ID=com.acme.notes")
    assert result.returncode == 0, result.stderr
    text = (project / ".github/workflows/release-cli.yml").read_text()
    assert (env_value(text, "RELEASE"), env_value(text, "BIN")) == ("desktop", "acme")
    assert "  APP_NAME: Acme Notes " in text and "\nname: release-cli\n" in text
    assert "still to fill" not in result.stdout


def test_the_files_workflow_names_files_the_way_the_installer_reads_them():
    text = (WORKFLOWS / "release-files.yml").read_text()
    assert 'name="$PART-$VERSION-$OS-$ARCH"' in text and '"$GITHUB_WORKSPACE/dist/$name.tar.gz"' in text
    installer = (SKILL / "template/scripts/release/install.sh").read_text()
    assert 'suffix="-$os-$arch.tar.gz"' in installer and '"/$PART-$version$suffix"' in installer
    for os_name, arch in (("linux", "amd64"), ("linux", "arm64"), ("darwin", "arm64"), ("darwin", "amd64"),
                          ("windows", "amd64")):
        assert f"os: {os_name}," in text and re.search(rf"os: {os_name},\s+arch: {arch}", text)


def actionlint() -> list[str] | None:
    """actionlint with shellcheck beside it, so the run: scripts are checked too; without shellcheck
    actionlint skips them silently, and the test would prove less than it says."""
    if shutil.which("mise"):
        cmd = ["mise", "exec", "actionlint@latest", "shellcheck@latest", "--"]
        if subprocess.run([*cmd, "shellcheck", "--version"], capture_output=True).returncode == 0:
            return [*cmd, "actionlint"]
    found, check = shutil.which("actionlint"), shutil.which("shellcheck")
    if found and check and subprocess.run([check, "--version"], capture_output=True).returncode == 0:
        return [found]
    return None


@pytest.mark.skipif(actionlint() is None, reason="actionlint and shellcheck are not installed (mise exec actionlint@latest shellcheck@latest)")
def test_actionlint_and_shellcheck_pass_every_workflow():
    result = subprocess.run([*actionlint(), "-no-color", *map(str, WORKFLOW_FILES)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


# ── add.sh ───────────────────────────────────────────────────────────────────────────────────────

def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", *args], env={**os.environ, **GIT_ENV},
                          check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """A repo made from the project-setup template's ctl and scripts/, with a crate and an npm package."""
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copy(SETUP_TEMPLATE / "ctl", root / "ctl")
    shutil.copytree(SETUP_TEMPLATE / "scripts", root / "scripts")
    (root / "apps/cli/src").mkdir(parents=True)
    (root / "apps/cli/src/main.rs").write_text("fn main() {}\n")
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
    assert "\nname: release-cli\n" in text, "named for its part, not its kind"
    assert env_value(text, "TAG_PREFIX") == "cli/v" and "# [ADAPT] the part's name" in text, "the comment stays"
    assert "add.sh gate" in result.stdout, "a release without the gate is pointed at it"


@pytest.mark.parametrize("branch", ["release/2.x", "fix&co", "a\\b"])
def test_add_takes_a_branch_name_as_it_is(project, branch):
    assert add(project, "gate", f"BRANCH={branch}").returncode == 0
    assert f"branches: [{branch}]" in (project / ".github/workflows/gate.yml").read_text()


def test_add_writes_a_value_with_an_ampersand_as_it_is(project):
    assert add(project, "install", "cli", "BIN=a&b").returncode == 0
    assert 'BIN="a&b"' in (project / "scripts/release/install-cli.sh").read_text()


def test_add_lists_what_is_still_to_fill(project):
    result = add(project, "image", "cli")
    assert result.returncode == 0
    for key in ("IMAGE: ghcr.io/<owner>/<image>", "CONTEXT: apps/<app>", "LICENSE: <SPDX id, such as MIT>"):
        assert key in result.stdout


def test_add_refuses_a_missing_part_an_unknown_kind_or_key_and_an_existing_file(project):
    assert "needs the part's name" in add(project, "npm").stderr
    assert "unknown kind" in add(project, "maven", "cli").stderr
    assert "has no env key NOPE" in add(project, "crate", "cli", "NOPE=1").stderr
    assert add(project, "gate").returncode == 0
    again = add(project, "gate")
    assert again.returncode == 1 and "exists" in again.stderr
    assert not (project / ".github/workflows/release-.yml").exists()


def test_add_refuses_a_repo_without_the_release_helpers(project):
    (project / "scripts/release/published.sh").unlink()
    result = add(project, "gate")
    assert result.returncode == 1 and "take scripts/release/ from the project-setup template" in result.stderr


def test_add_refuses_a_repo_whose_release_helpers_are_older(project):
    (project / "scripts/release/versions.sh").write_text("")      # its plan.sh and github-release.sh take other arguments
    result = add(project, "gate")
    assert result.returncode == 1 and "from an older project-setup template" in result.stderr


def test_a_workflow_from_add_passes_ctl_check(project):
    assert add(project, "crate", "cli", "CRATE=cli", "DIR=apps/cli").returncode == 0
    script = project / "scripts/config/check.sh"
    text = subprocess.run(["bash", str(script)], cwd=project, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                          text=True, env={**os.environ, **GIT_ENV, "NO_COLOR": "1", "CTL_ROOT": str(project)}).stdout
    section = text[text.index("▸ releases"):text.index("▸", text.index("▸ releases") + 1)]
    assert "1 release workflow(s), each filled in" in section, section


@pytest.mark.parametrize("line, want", [
    ("min-version: 0.9.0\n", "0.9.0"),
    ('min-version: "0.9.2"  # note\n', "0.9.2"),
    ("min-version: '1.0.0'\n", "1.0.0"),
])
def test_gate_workflow_installs_the_min_version_from_fastgate_yaml(tmp_path: Path, line: str, want: str):
    flow = yaml.safe_load((WORKFLOWS / "gate.yml").read_text())
    [step] = [s for s in flow["jobs"]["gate"]["steps"] if s.get("name") == "Install fastgate"]
    (tmp_path / ".fastgate").mkdir()
    (tmp_path / ".fastgate/fastgate.yaml").write_text(line)
    fake = tmp_path / "fake"
    fake.mkdir()
    seen = tmp_path / "seen"
    (fake / "curl").write_text(f'#!/bin/sh\necho "curl $*" >> "{seen}"\necho "echo sh \\$*"\n')
    (fake / "curl").chmod(0o755)
    gh_path = tmp_path / "github_path"
    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]], cwd=tmp_path, capture_output=True, text=True,
        env={"PATH": f"{fake}:{os.environ['PATH']}", "HOME": str(tmp_path), "GITHUB_PATH": str(gh_path)},
    )
    assert result.returncode == 0, result.stderr
    assert f"fastgate/v{want}/install.sh" in seen.read_text()
    assert f"--version {want}" in result.stdout


def test_gate_workflow_flags_unset_yaml_and_legacy_fastgate_toml(tmp_path: Path):
    flow = yaml.safe_load((WORKFLOWS / "gate.yml").read_text())
    [step] = [s for s in flow["jobs"]["gate"]["steps"] if s.get("name") == "Install fastgate"]
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GITHUB_PATH": str(tmp_path / "gh_path")}
    (tmp_path / ".fastgate").mkdir()
    shutil.copy(SETUP_TEMPLATE / ".fastgate/fastgate.yaml", tmp_path / ".fastgate/fastgate.yaml")
    unset = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tmp_path, capture_output=True, text=True, env=env)
    assert unset.returncode == 1
    assert ".fastgate/fastgate.yaml sets no min-version" in unset.stdout
    (tmp_path / ".fastgate/fastgate.yaml").unlink()
    (tmp_path / "fastgate.toml").write_text('[general]\nmin-version = "0.8.1"\n')
    legacy = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=tmp_path, capture_output=True, text=True, env=env)
    assert legacy.returncode == 1
    assert "fastgate 0.9.0" in legacy.stdout
    assert "fastgate config migrate" in legacy.stdout


# ── the version each workflow reads ──────────────────────────────────────────────────────────────

def run_plan(root: Path, part: str) -> tuple[subprocess.CompletedProcess, dict, str]:
    """Run the plan step of release-<part>.yml as GitHub does: its own script and env under bash -e, on the
    project as it is. Only the registry is a stand-in, which logs what it was asked and answers new."""
    flow = yaml.safe_load((root / f".github/workflows/release-{part}.yml").read_text())
    [step] = [s for s in flow["jobs"]["plan"]["steps"] if s.get("id") == "plan"]
    asked, output = root.parent / "asked", root.parent / "output"
    (root / "scripts/release/published.sh").write_text(f'echo "$*" >> "{asked}"; echo new\n')
    if not (root / ".git/refs/heads/trunk").exists():
        git(root, "add", "-A"); git(root, "commit", "-qm", "work")
    env = {**os.environ, **GIT_ENV, **{k: str(v) for k, v in flow["env"].items()},
           "GITHUB_OUTPUT": str(output), "GITHUB_REPOSITORY": "acme/tool"}
    result = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=root, env=env, capture_output=True, text=True, timeout=120)
    lines = output.read_text().splitlines() if output.exists() else []
    return result, dict(line.split("=", 1) for line in lines), asked.read_text() if asked.exists() else ""


CARGO = pytest.mark.skipif(shutil.which("cargo") is None, reason="cargo is not installed")


@pytest.mark.parametrize("kind, part, sets, files, version, asked", [
    ("npm", "ui", ["DIR=apps/packages/ui"], {}, "0.3.0", "npm @acme/ui 0.3.0"),
    ("pypi", "api", ["DIR=apps/api", "PROJECT=acme-api"],
     {"apps/api/pyproject.toml": '[tool.x]\nversion = "9.9.9"\n[project]\nname = "Acme_API"\nversion = "2.0.1"\n'}, "2.0.1", "pypi acme-api 2.0.1"),
    pytest.param("crate", "cli", ["DIR=apps/cli", "CRATE=cli"], {}, "1.4.0", "crate cli 1.4.0", marks=CARGO),
    pytest.param("crate", "core", ["DIR=apps/ws", "CRATE=core-lib"],      # a member that takes the workspace's version
                 {"apps/ws/Cargo.toml": '[workspace]\nmembers = ["core"]\n[workspace.package]\nversion = "3.2.1"\n',
                  "apps/ws/core/Cargo.toml": '[package]\nname = "core-lib"\nversion.workspace = true\n', "apps/ws/core/src/lib.rs": ""},
                 "3.2.1", "crate core-lib 3.2.1", marks=CARGO),
    pytest.param("files", "cli", ["DIR=apps/cli", "BIN=cli"], {}, "1.4.0", "github-release acme/tool cli/v1.4.0", marks=CARGO),
    pytest.param("desktop", "app", ["DIR=apps/cli", "BIN=cli", "TAG_PREFIX=v"], {}, "1.4.0", "github-release acme/tool v1.4.0", marks=CARGO),
    ("image", "ui", ["MANIFEST=apps/packages/ui/package.json", "IMAGE=ghcr.io/acme/ui"], {}, "0.3.0", "image ghcr.io/acme/ui 0.3.0"),
    ("image", "cli", ["MANIFEST=apps/cli/Cargo.toml", "IMAGE=ghcr.io/acme/cli"], {}, "1.4.0", "image ghcr.io/acme/cli 1.4.0"),
    ("image", "job", ["MANIFEST=apps/job/VERSION", "IMAGE=ghcr.io/acme/job"], {"apps/job/VERSION": "0.9.0\n"}, "0.9.0", "image ghcr.io/acme/job 0.9.0"),
])
def test_each_workflow_reads_its_parts_version_from_its_own_manifest(project, kind, part, sets, files, version, asked):
    for path, text in files.items():
        (project / path).parent.mkdir(parents=True, exist_ok=True)
        (project / path).write_text(text)
    assert add(project, kind, part, *sets).returncode == 0
    result, output, got = run_plan(project, part)
    assert result.returncode == 0, result.stderr
    assert (output["version"], output["state"], got) == (version, "new", asked + "\n")


def test_a_go_part_releases_its_newest_tag_and_nothing_before_the_first(project):
    assert add(project, "files", "tool", "TOOL=go", "BIN=tool", "DIR=apps/tool", "TAG_PREFIX=apps/tool/v").returncode == 0
    result, output, asked = run_plan(project, "tool")
    assert result.returncode == 0 and "nothing to release" in result.stdout and (output, asked) == ({}, "")
    for tag in ("apps/tool/v1.9.0", "apps/tool/v1.10.0", "apps/tool/v2.0.0-rc.1", "v7.0.0"):
        git(project, "tag", tag)
    result, output, asked = run_plan(project, "tool")
    assert result.returncode == 0, result.stderr
    assert output["version"] == "1.10.0" and asked == "github-release acme/tool apps/tool/v1.10.0\n"


@pytest.mark.parametrize("kind, part, sets, path, text", [
    ("npm", "ui", ["DIR=apps/packages/ui"], "apps/packages/ui/package.json", '{ "name": "@acme/ui" }\n'),
    ("pypi", "api", ["DIR=apps/api", "PROJECT=api"], "apps/api/pyproject.toml", '[project]\nname = "api"\ndynamic = ["version"]\n'),
    pytest.param("crate", "cli", ["DIR=apps/cli", "CRATE=other"], "note", "", marks=CARGO),
    pytest.param("files", "cli", ["DIR=apps/cli", "BIN=other"], "note", "", marks=CARGO),
    ("image", "job", ["MANIFEST=apps/job/VERSION", "IMAGE=ghcr.io/acme/job"], "apps/job/VERSION", "next\n"),
])
def test_a_version_the_manifest_does_not_hold_stops_the_plan_before_the_registry(project, kind, part, sets, path, text):
    (project / path).parent.mkdir(parents=True, exist_ok=True)
    (project / path).write_text(text)
    assert add(project, kind, part, *sets).returncode == 0
    result, output, asked = run_plan(project, part)
    assert result.returncode != 0 and (output, asked) == ({}, "")


# ── the curl installer ───────────────────────────────────────────────────────────────────────────

def tarball(member: str, body: bytes) -> bytes:
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        info = tarfile.TarInfo(member)
        info.size, info.mode = len(body), 0o755
        tar.addfile(info, io.BytesIO(body))
    return data.getvalue()


class GitHub:
    """Plays GitHub: the releases list and each file's API link on 127.0.0.1, and the public links and
    the storage the API redirects to on localhost, a second host name as on GitHub."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.releases: list[dict] = []
        self.auth: list[tuple[str, str]] = []
        self.assets: dict[str, str] = {}
        hub = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                host = self.headers.get("Host", "").split(":")[0]
                hub.auth.append((host, self.headers.get("Authorization", "")))
                if self.path.startswith("/repos/acme/tool/releases/assets/"):
                    if self.headers.get("Accept") != "application/octet-stream" or not self.headers.get("Authorization"):
                        self.send_response(415); self.end_headers(); return
                    self.send_response(302)
                    self.send_header("Location", hub.downloads + hub.assets[self.path] + "?signed")
                    self.end_headers(); return
                if self.path.startswith("/repos/acme/tool/releases"):
                    body = json.dumps(hub.releases, indent=2).encode()
                elif self.path.split("?")[0] in hub.files:
                    body = hub.files[self.path.split("?")[0]]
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
            assets.append(self.asset(tag, name))
        self.files[f"/dl/{tag}/SHA256SUMS"] = "".join(sums).encode()
        assets.append(self.asset(tag, "SHA256SUMS"))
        self.releases.insert(0, {"url": f"{self.url}/repos/acme/tool/releases/{len(self.releases)}",
                                 "author": {"url": f"{self.url}/users/bot"}, "tag_name": tag, "draft": False,
                                 "prerelease": False, "assets": assets})

    def asset(self, tag: str, name: str) -> dict:
        api = f"/repos/acme/tool/releases/assets/{len(self.assets) + 1}"
        self.assets[api] = f"/dl/{tag}/{name}"
        # The order GitHub sends: the API link first, an uploader with its own url, the public link last.
        return {"url": self.url + api, "id": len(self.assets), "name": name,
                "uploader": {"login": "bot", "url": f"{self.url}/users/bot"},
                "browser_download_url": f"{self.downloads}/dl/{tag}/{name}"}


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
    env = dict(env or {})
    path = env.pop("PATH_ONLY", os.environ["PATH"])   # a test may narrow the tools the installer finds
    return subprocess.run(["sh", "-s", "--", *args], input=installer.read_text(), capture_output=True, text=True,
                          env={"PATH": f"{fake}:{path}", "HOME": str(tmp_path / "home"), "INSTALL_API": github.url,
                               "VERSION": "9.9.9", **env}, timeout=60)


def test_add_fills_the_installer_from_the_origin_remote(installer):
    text = installer.read_text()
    assert 'REPO="acme/tool"' in text and 'PART="cli"' in text and 'BIN="cli"' in text
    assert "raw.githubusercontent.com/acme/tool/trunk/scripts/release/install-cli.sh" in text
    assert "<owner>" not in text and "<part>" not in text and "<program>" not in text


@pytest.mark.parametrize("system, built", [("Linux x86_64", "linux-amd64"), ("Linux aarch64", "linux-arm64"),
                                           ("Darwin arm64", "darwin-arm64"), ("Darwin x86_64", "darwin-amd64")])
def test_the_installer_installs_the_newest_build_for_this_system(installer, tmp_path, github, system, built):
    github.release("cli/v1.3.0", "1.3.0", ["linux-amd64", "linux-arm64", "darwin-arm64", "darwin-amd64"])
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64", "linux-arm64", "darwin-arm64", "darwin-amd64"])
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
    by_env = install(installer, tmp_path, github, "Linux x86_64", env={"INSTALL_VERSION": "1.3.0"})
    assert by_env.returncode == 0 and "installed cli 1.3.0" in by_env.stdout


AWKS = {"mawk": ["mawk"], "nawk": ["nawk"], "gawk": ["gawk"], "busybox": ["busybox", "awk"]}


@pytest.mark.parametrize("awk", sorted(AWKS))
def test_the_installer_reads_github_with_each_awk(installer, tmp_path, github, awk):
    if not shutil.which(AWKS[awk][0]):
        pytest.skip(f"{awk} is not installed")
    fake = tmp_path / "awkbin"
    fake.mkdir()
    (fake / "awk").write_text(f'#!/bin/sh\nexec {" ".join(AWKS[awk])} "$@"\n')
    (fake / "awk").chmod(0o755)
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    result = install(installer, tmp_path, github, env={"GITHUB_TOKEN": "s3cret",
                                                        "PATH_ONLY": f"{fake}:{os.environ['PATH']}"})
    assert result.returncode == 0 and "installed cli 1.4.0" in result.stdout, result.stderr


def test_the_installer_skips_a_draft_and_a_pre_release(installer, tmp_path, github):
    github.release("cli/v1.3.0", "1.3.0", ["linux-amd64"])
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    github.releases[0]["draft"] = True          # still uploading, seen by a token with write access
    github.release("cli/v1.5.0", "1.5.0", ["linux-amd64"])
    github.releases[0]["prerelease"] = True
    result = install(installer, tmp_path, github, env={"GITHUB_TOKEN": "s3cret"})
    assert result.returncode == 0, result.stderr
    assert "installed cli 1.3.0" in result.stdout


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


def test_a_public_repository_installs_without_a_token(installer, tmp_path, github):
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    assert install(installer, tmp_path, github).returncode == 0
    assert github.auth == [("127.0.0.1", ""), ("localhost", ""), ("localhost", "")], "the list, then two public links"


def test_a_private_repository_installs_through_the_api_and_the_token_stays_there(installer, tmp_path, github):
    github.release("cli/v1.3.0", "1.3.0", ["linux-amd64"])
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    result = install(installer, tmp_path, github, env={"GITHUB_TOKEN": "s3cret"})
    assert result.returncode == 0, result.stderr
    assert "cli 1.4.0" in (tmp_path / "home/.local/bin/cli").read_text()
    assert [host for host, _ in github.auth] == ["127.0.0.1", "127.0.0.1", "localhost", "127.0.0.1", "localhost"]
    assert all((auth == "Bearer s3cret") == (host == "127.0.0.1") for host, auth in github.auth), github.auth


def test_with_only_wget_a_token_is_not_used_and_a_public_repository_installs(installer, tmp_path, github):
    github.release("cli/v1.4.0", "1.4.0", ["linux-amd64"])
    tools = tmp_path / "tools"
    tools.mkdir()
    for tool in ("sh", "uname", "mktemp", "rm", "tr", "awk", "cut", "grep", "head", "mkdir", "wget", "sha256sum",
                 "tar", "gzip", "chmod", "mv", "dirname"):
        if found := shutil.which(tool):
            os.symlink(found, tools / tool)
    if not (tools / "wget").exists():
        pytest.skip("wget is not installed")
    result = install(installer, tmp_path, github, env={"GITHUB_TOKEN": "s3cret", "PATH_ONLY": str(tools)})
    assert result.returncode == 0, result.stderr
    assert "GITHUB_TOKEN is not used without curl" in result.stdout
    assert all(auth == "" for _, auth in github.auth), github.auth


def test_a_download_cut_short_runs_nothing(installer, tmp_path, github):
    text = installer.read_text()
    cut = text[:text.index('  say "installed')]   # the stream stops inside main
    result = subprocess.run(["sh", "-s"], input=cut, capture_output=True, text=True, timeout=30,
                            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path / "home"), "INSTALL_API": github.url})
    assert github.auth == [] and not (tmp_path / "home").exists(), "main never ran"
    assert result.returncode != 0
