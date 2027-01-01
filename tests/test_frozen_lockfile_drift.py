"""A frozen install must fail when the resolved packages no longer match fpm.lock.

H: `--frozen` compared only the manifest hash. A path dependency whose files changed on disk
leaves the manifest untouched but changes its integrity, so `install --frozen` rewrote
fpm.lock and exited 0, which is exactly what a frozen install exists to prevent.
Invariant: with --frozen, fpm.lock is either unchanged or the command fails.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli

LIB_MANIFEST = """[package]
name = "local/lib"
version = "0.1.0"
description = "lib"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"
"""

APP_MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "app"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"local/lib" = { path = "../lib" }
"""


@pytest.fixture
def installed_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    lib = tmp_path / "lib"
    lib.mkdir()
    (lib / "fpm.toml").write_text(LIB_MANIFEST, encoding="utf-8")
    (lib / "index.fnls").write_text("package local.lib;\n", encoding="utf-8")

    app = tmp_path / "app"
    app.mkdir()
    (app / "fpm.toml").write_text(APP_MANIFEST, encoding="utf-8")
    (app / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")

    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(app)

    result = CliRunner().invoke(fpm_cli.cli, ["install"])
    assert result.exit_code == 0, result.output
    return app


def test_frozen_install_passes_when_nothing_changed(installed_project: Path) -> None:
    before = (installed_project / "fpm.lock").read_text(encoding="utf-8")

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--frozen"])

    assert result.exit_code == 0, result.output
    assert (installed_project / "fpm.lock").read_text(encoding="utf-8") == before


def test_frozen_install_rejects_a_changed_path_dependency(installed_project: Path) -> None:
    before = (installed_project / "fpm.lock").read_text(encoding="utf-8")
    (installed_project.parent / "lib" / "index.fnls").write_text(
        "package local.lib;\n// changed on disk\n", encoding="utf-8"
    )

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--frozen"])

    assert result.exit_code == 1, result.output
    assert "FPM-E402" in result.output, result.output
    assert "local/lib@0.1.0" in result.output, result.output
    assert (installed_project / "fpm.lock").read_text(encoding="utf-8") == before
