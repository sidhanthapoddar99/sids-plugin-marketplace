"""The release scripts, ctl release status and the releases rule of ctl check (the project-release skill).

The scripts run for real in a scratch git repository that holds a copy of the template's scripts/.
The registries are a local HTTP server that answers each path with the status a test gives it, so
every verdict is proven: 200 is published, 404 is new, and any other answer stops the script. A few
tests ask the live registries read-only and skip by name when the network is down. gh is a recording
stand-in. The workflow files themselves are tested with the project-release skill.
"""

import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

SKILL = Path(__file__).resolve().parents[2]
TEMPLATE = SKILL / "template"
GIT_ENV = {
    "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "TEST FIXTURE", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
    "GIT_COMMITTER_NAME": "TEST FIXTURE", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
}


# ── a scratch repository ─────────────────────────────────────────────────────────────────────────

def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(root), "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
                          env={**os.environ, **GIT_ENV}, check=True, capture_output=True, text=True).stdout.strip()


def repo(tmp_path: Path, *parts: str) -> Path:
    """A git repository with the template's scripts/ and VERSION_PARTS set to <parts>. No .mise.toml,
    so the scripts use the tools on PATH."""
    root = tmp_path / "repo"
    root.mkdir()
    shutil.copytree(TEMPLATE / "scripts", root / "scripts")
    versions = root / "scripts/release/versions.sh"
    lines = "".join(f'  "{p}"\n' for p in parts)
    versions.write_text(versions.read_text().replace("VERSION_PARTS=(\n)", f"VERSION_PARTS=(\n{lines})"))
    git(root, "init", "-q", "-b", "main")
    return root


def put(root: Path, path: str, text: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text(text)


def commit(root: Path, message: str = "work") -> None:
    git(root, "add", "-A")
    git(root, "commit", "-qm", message)


def run(root: Path, script: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    base = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "GH_", "NPM_", "REGISTRY_"))}
    return subprocess.run(["bash", f"scripts/release/{script}", *args], cwd=root, capture_output=True, text=True,
                          env={**base, **GIT_ENV, "NO_COLOR": "1", **(env or {})}, timeout=60)


# ── versions.sh --current and --tag ──────────────────────────────────────────────────────────────

def test_one_part_reads_its_manifest_and_tags_by_its_name(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json")
    put(root, "apps/web/package.json", '{ "name": "web", "version": "1.2.3", "dependencies": { "x": "9.9.9" } }\n')
    commit(root)
    assert run(root, "versions.sh", "--current", "web").stdout == "1.2.3\n"
    assert run(root, "versions.sh", "--tag", "web").stdout == "web/v1.2.3\n"


def test_adding_a_second_part_keeps_the_first_parts_tag_name(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json")
    put(root, "apps/web/package.json", '{ "name": "web", "version": "1.2.3" }\n')
    commit(root)
    before = run(root, "versions.sh", "--tag", "web").stdout
    versions = root / "scripts/release/versions.sh"
    versions.write_text(versions.read_text().replace('  "web apps/web/package.json"\n', '  "web apps/web/package.json"\n  "api apps/api/pyproject.toml"\n'))
    put(root, "apps/api/pyproject.toml", '[project]\nname = "api"\nversion = "0.1.0"\n')
    commit(root, "a second part")
    assert run(root, "versions.sh", "--tag", "web").stdout == before == "web/v1.2.3\n"


def test_newest_reads_every_tag_of_the_part_on_any_commit(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json", "cli tag:apps/cli/v apps/cli")
    put(root, "apps/web/package.json", '{ "name": "web", "version": "1.2.3" }\n')
    put(root, "apps/cli/main.go", "package main\n")
    commit(root)
    assert run(root, "versions.sh", "--newest", "web").stdout == ""
    for tag in ("web/v1.2.3", "web/v1.10.0", "web/v1.9.9", "web/vx", "apps/cli/v3.0.0"):
        git(root, "tag", tag)
    assert run(root, "versions.sh", "--newest", "web").stdout == "1.10.0\n"
    assert run(root, "versions.sh", "--newest", "cli").stdout == "3.0.0\n"


def test_several_parts_tag_by_part_and_a_tag_part_reads_its_newest_tag(tmp_path):
    root = repo(tmp_path, "api apps/api/pyproject.toml", "engine apps/engine/Cargo.toml", "cli tag:apps/cli/v apps/cli")
    put(root, "apps/api/pyproject.toml", '[project]\nname = "api"\nversion = "0.4.0"\n\n[tool.x]\nversion = "7.7.7"\n')
    put(root, "apps/engine/Cargo.toml", '[package]\nname = "engine"\nversion = "2.0.1"\n\n[dependencies]\nserde = { version = "1" }\n')
    put(root, "apps/cli/main.go", "package main\n")
    commit(root)
    for tag in ("apps/cli/v0.2.0", "apps/cli/v0.10.0", "apps/cli/v0.9.1"):
        git(root, "tag", tag)
    assert run(root, "versions.sh", "--current", "api").stdout == "0.4.0\n"
    assert run(root, "versions.sh", "--tag", "api").stdout == "api/v0.4.0\n"
    assert run(root, "versions.sh", "--tag", "engine").stdout == "engine/v2.0.1\n"
    assert run(root, "versions.sh", "--current", "cli").stdout == "0.10.0\n"
    assert run(root, "versions.sh", "--tag", "cli").stdout == "apps/cli/v0.10.0\n"


def test_a_tag_part_reads_the_newest_tag_its_commit_holds_not_a_later_one(tmp_path):
    root = repo(tmp_path, "cli tag:apps/cli/v apps/cli")
    put(root, "apps/cli/main.go", "package main\n")
    commit(root, "one")
    git(root, "tag", "apps/cli/v1.4.0")
    put(root, "apps/cli/more.go", "package main\n")
    commit(root, "two")
    git(root, "tag", "apps/cli/v1.5.0")
    git(root, "checkout", "-q", "apps/cli/v1.4.0")
    assert run(root, "versions.sh", "--current", "cli").stdout == "1.4.0\n"
    assert run(root, "versions.sh", "--tag", "cli").stdout == "apps/cli/v1.4.0\n"


def set_product(root: Path, part: str) -> None:
    versions = root / "scripts/release/versions.sh"
    versions.write_text(re.sub(r'(?m)^PRODUCT_PART=".*"$', f'PRODUCT_PART="{part}"', versions.read_text()))


def test_the_product_part_tags_as_plain_v_and_the_others_keep_their_name(tmp_path):
    root = repo(tmp_path, "tool tool/VERSION", "ui apps/ui/package.json")
    put(root, "tool/VERSION", "1.4.0\n")
    put(root, "apps/ui/package.json", '{ "version": "0.3.0" }\n')
    commit(root)
    set_product(root, "tool")
    assert run(root, "versions.sh", "--tag", "tool").stdout == "v1.4.0\n"
    assert run(root, "versions.sh", "--tag", "ui").stdout == "ui/v0.3.0\n"
    for tag in ("v1.2.0", "v1.3.0", "ui/v9.0.0", "viewer/v5.0.0"):
        git(root, "tag", tag)
    assert run(root, "versions.sh", "--newest", "tool").stdout == "1.3.0\n"
    assert run(root, "versions.sh", "--previous", "tool").stdout == "1.3.0\n"
    assert run(root, "versions.sh", "--newest", "ui").stdout == "9.0.0\n"


def test_previous_is_the_highest_tag_below_the_checkouts_version(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json")
    put(root, "apps/web/package.json", '{ "version": "1.2.3" }\n')
    commit(root)
    assert run(root, "versions.sh", "--previous", "web").stdout == ""
    git(root, "tag", "web/v1.2.3")                    # this version's own tag is not its previous one
    assert run(root, "versions.sh", "--previous", "web").stdout == ""
    for tag in ("web/v1.10.0", "web/v1.2.0", "web/v1.1.9"):
        git(root, "tag", tag)
    assert run(root, "versions.sh", "--previous", "web").stdout == "1.2.0\n"


def test_the_product_part_refuses_what_would_rename_or_misname_a_tag(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json", "cli tag:apps/cli/v apps/cli")
    put(root, "apps/web/package.json", '{ "version": "1.2.3" }\n')
    put(root, "apps/cli/main.go", "package main\n")
    commit(root)
    set_product(root, "nope")
    unknown = run(root, "versions.sh", "--tag", "web")
    assert unknown.returncode == 1 and "PRODUCT_PART names nope, which is not a part" in unknown.stderr
    set_product(root, "cli")
    tag_part = run(root, "versions.sh", "--tag", "cli")
    assert tag_part.returncode == 1 and "a tag: part" in tag_part.stderr
    set_product(root, "web")
    git(root, "tag", "web/v1.2.0")                    # released under the old name already
    renamed = run(root, "versions.sh", "--tag", "web")
    assert renamed.returncode == 1 and "has the tag web/v1.2.0" in renamed.stderr


def test_the_read_modes_refuse_what_they_cannot_answer(tmp_path):
    root = repo(tmp_path, "product apps/api/pyproject.toml,apps/web/package.json apps", "docs apps/docs/VERSION")
    put(root, "apps/api/pyproject.toml", '[project]\nname = "api"\nversion = "1.0.0"\n')
    put(root, "apps/web/package.json", '{ "version": "1.0.1" }\n')
    commit(root)
    unknown = run(root, "versions.sh", "--current", "nope")
    assert unknown.returncode == 1 and "no part named nope; the parts are: product docs" in unknown.stderr
    disagree = run(root, "versions.sh", "--current", "product")
    assert disagree.returncode == 1 and "manifests disagree" in disagree.stderr
    missing = run(root, "versions.sh", "--tag", "docs")
    assert missing.returncode == 1 and "does not exist" in missing.stderr
    (tmp_path / "empty").mkdir()
    empty = repo(tmp_path / "empty")
    none = run(empty, "versions.sh", "--current", "web")
    assert none.returncode == 1 and "VERSION_PARTS is empty" in none.stderr
    assert run(root, "versions.sh", "--current").returncode == 1


def test_the_read_modes_write_nothing(tmp_path):
    root = repo(tmp_path, "web apps/web/package.json")
    put(root, "apps/web/package.json", '{ "version": "1.2.3" }\n')
    put(root, "apps/web/src/page.ts", "export {};\n")
    commit(root)
    run(root, "versions.sh", "--current", "web")
    run(root, "versions.sh", "--tag", "web")
    assert git(root, "status", "--porcelain") == ""
    assert git(root, "tag") == ""


# ── notes.sh ─────────────────────────────────────────────────────────────────────────────────────

CHANGELOG = """# Changelog

## [1.4.0-rc.1] - 2026-11-20
the candidate

## [1.4.0] - 2026-11-28

### Added
- a thing

### Fixed
- b thing

## v1.3.9 — the old one
old text

## 1.3.8
"""


@pytest.mark.parametrize("version, notes", [
    ("1.4.0", "### Added\n- a thing\n\n### Fixed\n- b thing\n"),
    ("1.4.0-rc.1", "the candidate\n"),
    ("1.3.9", "old text\n"),
    ("1.3.8", ""),
    ("2.0.0", ""),
    ("1.4", None),
])
def test_notes_print_the_versions_section_and_nothing_else(tmp_path, version, notes):
    root = repo(tmp_path)
    put(root, "CHANGELOG.md", CHANGELOG)
    result = run(root, "notes.sh", version)
    if notes is None:
        assert result.returncode == 1 and "is not a version" in result.stderr
    else:
        assert (result.returncode, result.stdout) == (0, notes)


def test_notes_read_a_named_changelog_and_print_nothing_without_one(tmp_path):
    root = repo(tmp_path)
    put(root, "apps/web/CHANGELOG.md", "### 0.1.0\nfirst\n")
    assert run(root, "notes.sh", "0.1.0", "apps/web/CHANGELOG.md").stdout == "first\n"
    assert (run(root, "notes.sh", "0.1.0").returncode, run(root, "notes.sh", "0.1.0").stdout) == (0, "")


# ── published.sh against a local registry ───────────────────────────────────────────────────────

class Registry:
    """A local HTTP server: answers[path] = (status, body). Unknown paths get 404. It records the
    Authorization header of each request."""

    def __init__(self):
        self.answers: dict[str, tuple[int, str]] = {}
        self.seen: list[tuple[str, str]] = []
        registry = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                registry.seen.append((self.path, self.headers.get("Authorization", "")))
                status, body = registry.answers.get(self.path, (404, "{}"))
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()


@pytest.fixture
def registry():
    server = Registry()
    yield server
    server.close()


@pytest.mark.parametrize("kind, name, version, path, env_key", [
    ("crate", "engine", "1.0.0", "/api/v1/crates/engine/1.0.0", "CRATES_URL"),
    ("pypi", "acme-api", "1.0.0", "/pypi/acme-api/1.0.0/json", "PYPI_URL"),
    ("github-release", "acme/tool", "v1.0.0", "/repos/acme/tool/releases/tags/v1.0.0", "GITHUB_API_URL"),
])
def test_200_is_published_404_is_new_and_anything_else_stops(tmp_path, registry, kind, name, version, path, env_key):
    root = repo(tmp_path)
    env = {env_key: registry.url}
    registry.answers[path] = (200, "{}")
    assert run(root, "published.sh", kind, name, version, env=env).stdout == "published\n"
    registry.answers[path] = (404, "{}")
    assert run(root, "published.sh", kind, name, version, env=env).stdout == "new\n"
    for status in (401, 403, 429):
        registry.answers[path] = (status, "{}")
        result = run(root, "published.sh", kind, name, version, env=env)
        assert result.returncode == 1 and result.stdout == "" and f"answered HTTP {status}" in result.stderr


def test_a_registry_that_does_not_answer_stops_the_check(tmp_path):
    root = repo(tmp_path)
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    result = run(root, "published.sh", "pypi", "x", "1.0.0", env={"PYPI_URL": f"http://127.0.0.1:{port}"})
    assert result.returncode == 1 and "answered HTTP 000" in result.stderr


def test_npm_on_another_registry_reads_the_package_document_with_its_token(tmp_path, registry):
    root = repo(tmp_path)
    registry.answers["/@acme%2Fui"] = (200, json.dumps({"versions": {"1.0.0": {}, "1.1.0": {}}}))
    env = {"NPM_REGISTRY": registry.url, "NPM_TOKEN": "t0ken"}
    assert run(root, "published.sh", "npm", "@acme/ui", "1.1.0", env=env).stdout == "published\n"
    assert run(root, "published.sh", "npm", "@acme/ui", "1.2.0", env=env).stdout == "new\n"
    assert run(root, "published.sh", "npm", "@acme/never", "1.0.0", env=env).stdout == "new\n"
    registry.answers["/@acme%2Fui"] = (200, "<html>sign in</html>")
    garbled = run(root, "published.sh", "npm", "@acme/ui", "1.1.0", env=env)
    assert garbled.returncode == 1 and "without a package document" in garbled.stderr
    registry.answers["/@acme%2Fui"] = (500, "{}")
    assert run(root, "published.sh", "npm", "@acme/ui", "1.1.0", env=env).returncode == 1
    assert ("/@acme%2Fui", "Bearer t0ken") in registry.seen


def test_github_release_sends_the_token_and_refuses_a_bad_repository(tmp_path, registry):
    root = repo(tmp_path)
    env = {"GITHUB_API_URL": registry.url, "GH_TOKEN": "gh-t0ken"}
    run(root, "published.sh", "github-release", "acme/tool", "v1.0.0", env=env)
    assert registry.seen[-1][1] == "Bearer gh-t0ken"
    bad = run(root, "published.sh", "github-release", "tool", "v1.0.0", env=env)
    assert bad.returncode == 1 and "not a repository" in bad.stderr


@pytest.mark.parametrize("args", [("npm", "x"), ("maven", "x", "1.0.0"), ("npm", "x", "1.0.0; rm -rf /"), ("npm", "x", "")])
def test_published_refuses_wrong_arguments(tmp_path, args):
    assert run(repo(tmp_path), "published.sh", *args).returncode == 1


def online() -> bool:
    try:
        socket.create_connection(("registry.npmjs.org", 443), timeout=3).close()
        return True
    except OSError:
        return False


@pytest.mark.skipif(not online(), reason="no network: the live registry checks need registry.npmjs.org and friends")
@pytest.mark.parametrize("kind, name, published, new", [
    ("npm", "react", "19.0.0", "0.0.999"),
    ("npm", "@types/node", "22.0.0", "0.0.999"),
    ("crate", "serde", "1.0.0", "0.0.999"),
    ("pypi", "requests", "2.0.0", "0.0.999"),
    ("pypi", "Flask_Login", "0.6.0", "0.0.999"),
    ("image", "ghcr.io/sidhanthapoddar99/psg-sqlx-migrate", "0.9.1", "0.0.1"),
    ("image", "alpine", "3.20", "0.0.999"),
])
def test_the_live_registries_answer_as_the_check_expects(tmp_path, kind, name, published, new):
    root = repo(tmp_path)
    assert run(root, "published.sh", kind, name, published).stdout == "published\n"
    assert run(root, "published.sh", kind, name, new).stdout == "new\n"


# ── github-release.sh ────────────────────────────────────────────────────────────────────────────

def release_repo(tmp_path: Path, registry: Registry) -> tuple[Path, dict]:
    root = repo(tmp_path, "web apps/web/package.json", "cli apps/cli/VERSION")
    put(root, "apps/web/package.json", '{ "version": "1.2.3" }\n')
    put(root, "apps/cli/VERSION", "0.5.0\n")
    put(root, "CHANGELOG.md", "## 1.2.3\nweb notes\n")
    commit(root)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "gh").write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                                "if sys.argv[1:2] == ['--version']: print('gh 2'); sys.exit(0)\n"
                                "args = sys.argv[1:]\n"
                                "if '--notes' in args: args.append('NOTES=' + args[args.index('--notes') + 1])\n"
                                "open(os.environ['GH_LOG'], 'a').write(json.dumps(args) + '\\n')\n")
    (bin_dir / "gh").chmod(0o755)
    env = {"PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}", "GH_LOG": str(tmp_path / "gh.log"), "GH_TOKEN": "t",
           "GITHUB_REPOSITORY": "acme/tool", "RELEASE_SHA": git(root, "rev-parse", "HEAD"), "GITHUB_SHA": "f" * 40, "GITHUB_API_URL": registry.url}
    return root, env


def gh_calls(env: dict) -> list[list[str]]:
    log = Path(env["GH_LOG"])
    return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []


def test_a_new_release_gets_its_tag_its_changelog_section_and_its_files(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    put(root, "dist/web.tgz", "x")
    result = run(root, "github-release.sh", "web", "--changelog", "CHANGELOG.md", "dist/web.tgz", env=env)
    assert result.returncode == 0, result.stderr
    [call] = gh_calls(env)
    # The target is RELEASE_SHA, never the GITHUB_SHA that GitHub sets to the newest commit.
    assert call[:9] == ["release", "create", "web/v1.2.3", "--repo", "acme/tool", "--target", env["RELEASE_SHA"],
                        "--title", "web 1.2.3"]
    # The section, a --- line, then the notes GitHub writes: its "What's Changed" list and compare link.
    assert "--generate-notes" in call and "NOTES=web notes\n\n---\n" in call and "dist/web.tgz" in call
    assert "--notes-start-tag" not in call     # the first release; GitHub starts at the beginning


def test_the_notes_start_at_the_parts_previous_tag_and_never_at_another_parts(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    for tag in ("web/v1.0.0", "web/v1.2.2", "cli/v9.0.0", "web/v0.9.0"):
        git(root, "tag", tag)
    assert run(root, "github-release.sh", "web", env=env).returncode == 0
    [call] = gh_calls(env)
    assert call[call.index("--notes-start-tag") + 1] == "web/v1.2.2"


def test_without_a_section_github_writes_the_notes_and_not_latest_is_passed(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    assert run(root, "github-release.sh", "cli", "--not-latest", env=env).returncode == 0
    [call] = gh_calls(env)
    assert call[2] == "cli/v0.5.0" and "--generate-notes" in call and "--latest=false" in call


def test_with_several_parts_the_root_changelog_is_read_only_when_named(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    put(root, "CHANGELOG.md", "## 0.5.0\nweb's own 0.5.0, not cli's\n")
    commit(root)
    env["RELEASE_SHA"] = git(root, "rev-parse", "HEAD")
    assert run(root, "github-release.sh", "cli", env=env).returncode == 0
    [call] = gh_calls(env)
    assert "--generate-notes" in call and not any(a.startswith("NOTES=") for a in call)


def test_an_older_version_released_late_never_takes_the_latest_badge(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    git(root, "tag", "web/v1.3.0")      # a newer version released first
    result = run(root, "github-release.sh", "web", env=env)
    assert result.returncode == 0 and "1.3.0 is tagged already" in result.stderr
    [call] = gh_calls(env)
    assert "--latest=false" in call


def test_an_existing_release_is_left_alone_and_its_files_are_not_looked_for(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    registry.answers["/repos/acme/tool/releases/tags/web/v1.2.3"] = (200, "{}")
    result = run(root, "github-release.sh", "web", "dist/missing.tgz", env=env)
    assert result.returncode == 0 and "already exists" in result.stdout and gh_calls(env) == []


def test_a_new_release_refuses_a_missing_file_an_unknown_answer_and_a_bare_shell(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    missing = run(root, "github-release.sh", "web", "dist/missing.tgz", env=env)
    assert missing.returncode == 1 and "does not exist" in missing.stderr
    registry.answers["/repos/acme/tool/releases/tags/web/v1.2.3"] = (502, "{}")
    assert run(root, "github-release.sh", "web", env=env).returncode == 1
    short = run(root, "github-release.sh", "web", env={**env, "RELEASE_SHA": "abc123"})
    assert short.returncode == 1 and "not a full commit" in short.stderr
    for key in ("RELEASE_SHA", "GH_TOKEN"):
        bare = run(root, "github-release.sh", "web", env={k: v for k, v in env.items() if k != key})
        assert bare.returncode == 1 and key in bare.stderr
    assert gh_calls(env) == []


# ── plan.sh ──────────────────────────────────────────────────────────────────────────────────────

def plan(root: Path, *args: str, env: dict) -> dict:
    result = run(root, "plan.sh", *args, env=env)
    assert result.returncode == 0, result.stderr
    return dict(line.split("=", 1) for line in result.stdout.splitlines())


def test_plan_says_new_published_or_superseded_and_which_commit_to_build(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    env = {**env, "CRATES_URL": registry.url}
    head = git(root, "rev-parse", "HEAD")
    assert plan(root, "web", "github-release", env=env) == \
        {"sha": head, "version": "1.2.3", "tag": "web/v1.2.3", "state": "new"}
    registry.answers["/repos/acme/tool/releases/tags/web/v1.2.3"] = (200, "{}")
    assert plan(root, "web", "github-release", env=env)["state"] == "published"
    registry.answers["/api/v1/crates/web/1.2.3"] = (404, "{}")
    assert plan(root, "web", "crate", "web", env=env)["state"] == "new"
    git(root, "tag", "web/v1.10.0")     # higher, by number and not by text
    assert plan(root, "web", "crate", "web", env=env)["state"] == "superseded"


def test_plan_builds_a_tagged_version_from_its_tag_not_from_a_later_commit(tmp_path, registry):
    root = repo(tmp_path, "cli tag:apps/cli/v apps/cli")
    put(root, "apps/cli/main.go", "package main\n")
    commit(root, "one")
    git(root, "tag", "apps/cli/v1.4.0")
    tagged = git(root, "rev-parse", "HEAD")
    put(root, "apps/cli/more.go", "package main\n")
    commit(root, "two, with no new tag")
    env = {"GH_TOKEN": "t", "GITHUB_REPOSITORY": "acme/tool", "GITHUB_API_URL": registry.url}
    got = plan(root, "cli", "github-release", env=env)
    assert got["sha"] == tagged and got["version"] == "1.4.0" and got["state"] == "new"


def test_plan_refuses_an_unknown_kind_and_a_registry_kind_with_no_name(tmp_path, registry):
    root, env = release_repo(tmp_path, registry)
    assert "unknown kind" in run(root, "plan.sh", "web", "maven", env=env).stderr
    assert "needs the part's name" in run(root, "plan.sh", "web", "npm", env=env).stderr


# ── ctl release status and ctl check ─────────────────────────────────────────────────────────────

CRATE_WORKFLOW = """name: release-engine
on:
  workflow_dispatch:
permissions:
  contents: read
env:
  MISE_TRUSTED_CONFIG_PATHS: x
  PART: {part}                 # [ADAPT] the part
  RELEASE: crate               # what this file publishes
  CRATE: {crate}
jobs:
  plan:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@{ref}
"""


def ctl_repo(tmp_path: Path, workflow: str | None) -> Path:
    root = repo(tmp_path, "engine apps/engine/Cargo.toml")
    shutil.copy(TEMPLATE / "ctl", root / "ctl")
    put(root, "apps/engine/Cargo.toml", '[package]\nname = "engine"\nversion = "2.0.1"\n')
    if workflow:
        put(root, ".github/workflows/release-engine.yml", workflow)
    commit(root)
    git(root, "remote", "add", "origin", "git@github.com:acme/tool.git")
    return root


def ctl(root: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    base = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "GH_", "NPM_", "REGISTRY_"))}
    return subprocess.run(["bash", "ctl", *args], cwd=root, capture_output=True, text=True, timeout=120,
                          env={**base, **GIT_ENV, "NO_COLOR": "1", "GH_TOKEN": "t", **(env or {})})


def test_release_status_reports_each_part_its_tag_and_both_answers(tmp_path, registry):
    root = ctl_repo(tmp_path, CRATE_WORKFLOW.format(part="engine", crate="engine", ref="a" * 40))
    registry.answers["/api/v1/crates/engine/2.0.1"] = (200, "{}")
    result = ctl(root, "release", "status", env={"CRATES_URL": registry.url, "GITHUB_API_URL": registry.url})
    assert result.returncode == 0, result.stderr
    assert "engine  crate  2.0.1  engine/v2.0.1  registry: published  release: no" in result.stdout
    assert ("/repos/acme/tool/releases/tags/engine/v2.0.1", "Bearer t") in registry.seen
    # A version with no GitHub Release yet gets the steps of its release, with the branch that just landed.
    assert "gh pr create --base main --head <branch> --title 'Release 2.0.1'" in result.stdout
    git(root, "branch", "work")
    result = ctl(root, "release", "status", env={"CRATES_URL": registry.url, "GITHUB_API_URL": registry.url})
    assert "git push --follow-tags origin work" in result.stdout
    registry.answers["/repos/acme/tool/releases/tags/engine/v2.0.1"] = (200, "{}")
    result = ctl(root, "release", "status", env={"CRATES_URL": registry.url, "GITHUB_API_URL": registry.url})
    assert "release: yes" in result.stdout and "pull request" not in result.stdout


def test_release_status_names_what_it_cannot_tell_and_never_stops_on_it(tmp_path, registry):
    root = ctl_repo(tmp_path, CRATE_WORKFLOW.format(part="engine", crate="engine", ref="a" * 40))
    registry.answers["/api/v1/crates/engine/2.0.1"] = (503, "{}")
    result = ctl(root, "release", "status", env={"CRATES_URL": registry.url, "GITHUB_API_URL": registry.url})
    assert result.returncode == 0
    assert "registry: unknown (" in result.stdout and "answered HTTP 503" in result.stdout


def test_release_status_without_workflows_says_so_and_refuses_an_unknown_argument(tmp_path):
    root = ctl_repo(tmp_path, None)
    result = ctl(root, "release", "status")
    assert result.returncode == 0 and "no release workflows" in result.stdout
    assert ctl(root, "release", "status", "--all").returncode == 1
    assert ctl(root, "release", "publish").returncode == 1
    assert "status" in ctl(root, "release", "--help").stdout


def check_releases(root: Path) -> str:
    """The releases step of ctl check, with its failures in order (they go to stderr)."""
    base = {k: v for k, v in os.environ.items() if not k.startswith(("GITHUB_", "GH_", "NPM_", "REGISTRY_"))}
    text = subprocess.run(["bash", "ctl", "check"], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          timeout=120, env={**base, **GIT_ENV, "NO_COLOR": "1"}).stdout
    start = text.index("releases")
    return text[start:text.index("▸", start + 1)]


def test_check_passes_a_filled_and_pinned_release_workflow(tmp_path):
    root = ctl_repo(tmp_path, CRATE_WORKFLOW.format(part="engine", crate="engine", ref="a" * 40))
    assert "1 release workflow(s), each naming a known part" in check_releases(root)


@pytest.mark.parametrize("part, crate, ref, says", [
    ("<part>", "engine", "a" * 40, "fill the [ADAPT] values of PART"),
    ("engine", "<crate>", "a" * 40, "fill the [ADAPT] values of CRATE"),
    ("nope", "engine", "a" * 40, "PART nope — no part named nope"),
    ("engine", "engine", "v7", "not pinned to a full commit: .github/workflows/release-engine.yml"),
])
def test_check_fails_an_unfilled_unknown_or_unpinned_release_workflow(tmp_path, part, crate, ref, says):
    root = ctl_repo(tmp_path, CRATE_WORKFLOW.format(part=part, crate=crate, ref=ref))
    section = check_releases(root)
    assert says in section and "each naming a known part" not in section
