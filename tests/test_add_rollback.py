"""A failed `add` must not leave the dependency behind in fpm.toml.

H: `add` writes the new dependency into fpm.toml and only then resolves it, so a package that
does not resolve still lands in the manifest. Every later command then fails until the user
edits the file by hand, and the error message says nothing about the manifest having changed.
Invariant: fpm.toml is written only after the dependency resolves and installs.
"""

from __future__ import annotations

import json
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

FIXTURE_REGISTRY = Path(__file__).resolve().parent / "fixtures" / "mock_registry"


def _project(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "fpm.toml").write_text(MANIFEST, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    return root


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = _project(tmp_path / "app")
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(root)
    return root


def test_a_failed_add_leaves_the_manifest_untouched(project: Path) -> None:
    before = (project / "fpm.toml").read_text(encoding="utf-8")

    result = CliRunner().invoke(fpm_cli.cli, ["add", "typo/missing"])

    assert result.exit_code == 1, result.output
    assert (project / "fpm.toml").read_text(encoding="utf-8") == before
    assert "typo/missing" not in (project / "fpm.toml").read_text(encoding="utf-8")


def test_the_project_still_installs_after_a_failed_add(project: Path) -> None:
    CliRunner().invoke(fpm_cli.cli, ["add", "typo/missing"])

    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code == 0, result.output


def test_a_successful_add_still_writes_the_manifest_and_the_lock(project: Path) -> None:
    """The path form needs no registry, so it proves the success path on any base."""
    lib = project.parent / "lib"
    lib.mkdir()
    (lib / "fpm.toml").write_text(
        MANIFEST.replace("demo/app", "local/lib").replace("demo.app", "local.lib"),
        encoding="utf-8",
    )
    (lib / "index.fnls").write_text("package local.lib;\n", encoding="utf-8")

    result = CliRunner().invoke(fpm_cli.cli, ["add", "local/lib", "--path", "../lib"])

    assert result.exit_code == 0, result.output
    manifest = (project / "fpm.toml").read_text(encoding="utf-8")
    assert "local/lib" in manifest
    lockfile = json.loads((project / "fpm.lock").read_text(encoding="utf-8"))
    assert "local/lib@0.1.0" in lockfile["packages"]
