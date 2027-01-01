"""`install --frozen` must report FPM-E402 as an error, not as a Python traceback.

H: the two `FrozenLockfileOutOfSyncError` raises in `_do_install` sit above the
`try/except FpmError` that prints `Error [FPM-Exxx]: ...`, so they escape the command as a
stack trace instead of a one-line error, and in `--json` mode they produce no JSON at all.
Invariant: every FpmError the CLI raises reaches the user as `Error [<code>]: <message>`
in text mode and as an error object in JSON mode, and a user mistake never prints a
traceback.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli

MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "no dependencies"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"
"""

STALE_MANIFEST = MANIFEST + 'util = "util.fnls"\n'


def _write_project(root: Path, manifest: str = MANIFEST) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "fpm.toml").write_text(manifest, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    (root / "util.fnls").write_text("package demo.util;\n", encoding="utf-8")
    return root


@pytest.fixture
def stale_lock_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project whose fpm.lock was written for an older fpm.toml."""
    root = _write_project(tmp_path / "app")
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(root)

    result = CliRunner().invoke(fpm_cli.cli, ["install"])
    assert result.exit_code == 0, result.output
    assert (root / "fpm.lock").exists()

    (root / "fpm.toml").write_text(STALE_MANIFEST, encoding="utf-8")
    return root


@pytest.fixture
def unlocked_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _write_project(tmp_path / "app")
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(root)
    return root


def test_install_frozen_with_a_stale_lock_reports_e402(stale_lock_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["install", "--frozen"])

    assert result.exit_code == 1, result.output
    assert "Error [FPM-E402]" in result.output, result.output
    assert "Traceback" not in result.output, result.output


def test_install_frozen_without_a_lock_reports_e402(unlocked_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["install", "--frozen"])

    assert result.exit_code == 1, result.output
    assert "Error [FPM-E402]" in result.output, result.output
    assert "Traceback" not in result.output, result.output


def test_install_frozen_error_is_json_in_json_mode(stale_lock_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["--json", "install", "--frozen"])

    assert result.exit_code == 1, result.output
    assert "Traceback" not in result.output, result.output
    payload = json.loads(result.output)
    assert payload["code"] == "FPM-E402"
    assert "out of sync" in payload["message"]


def test_install_frozen_error_has_no_traceback_in_a_real_process(stale_lock_project: Path) -> None:
    """The traceback only shows up outside CliRunner, so check the real command too."""
    src_root = Path(fpm_cli.__file__).resolve().parent.parent
    env = {**os.environ, "PYTHONPATH": str(src_root)}
    env.pop("FPM_REGISTRY_URL", None)
    completed = subprocess.run(
        [sys.executable, "-c", "from fpm.cli import cli; cli()", "install", "--frozen"],
        cwd=stale_lock_project,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )

    assert completed.returncode == 1
    assert "Error [FPM-E402]" in completed.stdout, completed.stdout + completed.stderr
    assert "Traceback" not in completed.stderr, completed.stderr
