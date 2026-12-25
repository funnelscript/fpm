"""A git dependency must be reported as unsupported, not as a missing registry package.

H: `fpm add --git` writes `{ git = ..., rev = ... }` into fpm.toml, README.md and
docs/MANIFEST_SPEC.md advertise git dependencies, and the resolver has no git branch: the
spec falls through to the registry lookup, which reports FPM-E301 "not found in registry"
for a package that was never meant to be in a registry.
Invariant: a dependency kind the resolver cannot resolve is named as such, quoting the
package and the spec the user wrote, so the message points at the real gap.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli

GIT_URL = "https://example.com/acme/retention.git"

MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "depends on a git repository"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"acme/retention" = { git = "https://example.com/acme/retention.git", rev = "v1.0.0" }
"""


def _project(root: Path, manifest: str = MANIFEST) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "fpm.toml").write_text(manifest, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    return root


@pytest.fixture
def git_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _project(tmp_path / "app")
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(root)
    return root


def test_install_reports_a_git_dependency_as_unsupported(git_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code == 1, result.output
    assert "Error [FPM-E304]" in result.output, result.output
    assert "acme/retention" in result.output, result.output
    assert GIT_URL in result.output, result.output
    assert "v1.0.0" in result.output, result.output
    # The old message sent the user looking for a registry package that does not exist.
    assert "not found in registry" not in result.output, result.output


def test_add_with_git_reports_the_same_error(git_project: Path) -> None:
    """`fpm add --git` writes the entry, then resolves: the failure must be the same one."""
    result = CliRunner().invoke(fpm_cli.cli, ["add", "acme/retention", "--git", GIT_URL, "--rev", "v1.0.0"])

    assert result.exit_code == 1, result.output
    assert "Error [FPM-E304]" in result.output, result.output

    manifest = (git_project / "fpm.toml").read_text(encoding="utf-8")
    assert "acme/retention" in manifest
    assert GIT_URL in manifest


def test_git_dependency_error_is_json_in_json_mode(git_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["--json", "install"])

    assert result.exit_code == 1, result.output
    payload = json.loads(result.output)
    assert payload["code"] == "FPM-E304"
    assert payload["details"]["git"] == GIT_URL
