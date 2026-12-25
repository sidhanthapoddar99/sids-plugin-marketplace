"""What ctl says about fastgate, the program that runs a project's tests: help names its commands, the
verbs it replaced are unknown, and setup and status name a missing, old or unmigrated install without touching it."""

import os
import re
import subprocess
from pathlib import Path

import pytest

TEMPLATE = Path(__file__).resolve().parents[2] / "template"
TOOLS = 'source "$1/scripts/common/_lib.sh"; source "$1/scripts/common/_tools.sh"; fastgate_state'


def ctl(*arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["bash", str(TEMPLATE / "ctl"), *arguments], capture_output=True, text=True, check=False,
                          env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "NO_COLOR": "1"})


def state(
    root: Path,
    version: str | None,
    need: str = "0.9.0",
    config: str | None = None,
    *,
    legacy_toml: str | None = None,
) -> subprocess.CompletedProcess[str]:
    tools = root / "bin"
    tools.mkdir()
    if legacy_toml is not None:
        (root / "fastgate.toml").write_text(legacy_toml)
    else:
        (root / ".fastgate").mkdir(exist_ok=True)
        (root / ".fastgate/fastgate.yaml").write_text(
            config if config is not None else f"min-version: {need}   # why\n"
        )
    if version:
        (tools / "fastgate").write_text(f"#!/bin/sh\necho 'fastgate {version}'\n")
        (tools / "fastgate").chmod(0o755)
    return subprocess.run(["bash", "-c", TOOLS, "bash", str(TEMPLATE)], capture_output=True, text=True, check=False,
                          env={"PATH": f"{tools}:/usr/bin:/bin", "HOME": str(root), "CTL_ROOT": str(root), "NO_COLOR": "1"})


def test_help_lists_the_common_fastgate_commands() -> None:
    text = ctl("--help").stdout
    testing = text[text.index("\nTesting"):text.index("\nConfiguration")]
    for command in ("gate", "run", "plan", "why", "last --failed", "merge", "tui"):
        assert re.search(rf"^  fastgate {command}\b", testing, re.M), command
    assert "fastgate --help" in testing


@pytest.mark.parametrize("verb", ["gate", "merge", "test"])
def test_the_verbs_fastgate_replaced_are_unknown(verb: str) -> None:
    result = ctl(verb)
    assert result.returncode != 0
    assert f"unknown command: {verb}" in result.stderr


@pytest.mark.parametrize("version", ["0.9.0", "0.9.10", "1.0.0"])
def test_a_new_enough_fastgate_passes(tmp_path: Path, version: str) -> None:
    result = state(tmp_path, version)
    assert result.returncode == 0, result.stderr
    assert f"fastgate {version}" in result.stdout


@pytest.mark.parametrize("line", [
    "min-version: 0.9.0\n",
    'min-version: "0.9.0" # note\n',
    "min-version: '0.9.0'\n",
])
def test_min_version_accepts_yaml_forms(tmp_path: Path, line: str) -> None:
    result = state(tmp_path, "0.8.1", config=line)
    assert result.returncode == 1
    assert "fastgate 0.8.1 is older than 0.9.0" in result.stderr and "fastgate update" in result.stderr


def test_an_old_fastgate_is_named_with_its_update_command(tmp_path: Path) -> None:
    result = state(tmp_path, "0.8.1")
    assert result.returncode == 1
    assert "fastgate 0.8.1 is older than 0.9.0" in result.stderr and "fastgate update" in result.stderr


def test_a_missing_fastgate_is_named_with_its_install_command(tmp_path: Path) -> None:
    result = state(tmp_path, None)
    assert result.returncode == 1
    assert "fastgate is not installed" in result.stderr and "install.sh" in result.stderr


def test_a_fastgate_yaml_not_set_up_is_a_warning_with_its_steps(tmp_path: Path) -> None:
    result = state(tmp_path, "0.1.0", config=(TEMPLATE / ".fastgate/fastgate.yaml").read_text())
    assert result.returncode == 0, "setup is how a new repo starts, so this warns and does not fail"
    assert "fastgate 0.1.0" in result.stdout
    assert ".fastgate/fastgate.yaml is not set up yet: follow the steps in its comments" in result.stderr


def test_a_legacy_fastgate_toml_names_config_migrate(tmp_path: Path) -> None:
    result = state(tmp_path, "0.9.0", legacy_toml='[general]\nmin-version = "0.8.1"\n')
    assert result.returncode == 1
    assert "fastgate 0.9.0" in result.stdout
    assert "fastgate 0.9.0" in result.stderr
    assert "fastgate config migrate" in result.stderr
    assert "is not set up yet" not in result.stderr
