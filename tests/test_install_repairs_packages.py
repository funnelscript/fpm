"""`install` must repair an installed package that no longer matches its integrity.

H: `_do_install` skipped a package whose entry file already existed, so a tampered or
truncated installed tree survived `install`, which still reported "Installed N package(s)".
`verify` then failed and there was no command that fixed it: the only way out was deleting
`.fpm/` by hand.
Invariant: after a successful `install`, `verify` passes.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli
from fpm.store.packager import build_package_tarball

FIXTURE_REGISTRY = Path(__file__).resolve().parent / "fixtures" / "mock_registry"

MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "registry consumer"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"ecommerce/d2c_scale" = "^0.1.0"
"""


def _registry(tmp_path: Path) -> Path:
    """A registry directory with real tarballs, built from the committed fixture sources."""
    registry = tmp_path / "registry"
    shutil.copytree(FIXTURE_REGISTRY, registry)
    for index_file in sorted((registry / "index").rglob("*.json")):
        data = json.loads(index_file.read_text(encoding="utf-8"))
        for info in data["versions"].values():
            tarball = registry / info["tarball_url"]
            tarball.parent.mkdir(parents=True, exist_ok=True)
            _, integrity = build_package_tarball(registry / data["name"], tarball)
            info["integrity"] = integrity
        index_file.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return registry


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "app"
    root.mkdir()
    (root / "fpm.toml").write_text(MANIFEST, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(root)
    registry = _registry(tmp_path)
    result = CliRunner().invoke(fpm_cli.cli, ["install", "--registry", str(registry)])
    assert result.exit_code == 0, result.output
    return root


def _installed_file(root: Path) -> Path:
    return next((root / ".fpm" / "packages").rglob("treasury.fnls"))


def test_install_repairs_a_tampered_package(project: Path, tmp_path: Path) -> None:
    tampered = _installed_file(project)
    tampered.write_text("package ecommerce.d2c_scale.treasury;\n// tampered\n", encoding="utf-8")
    assert CliRunner().invoke(fpm_cli.cli, ["verify"]).exit_code == 1

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--registry", str(tmp_path / "registry")])
    assert result.exit_code == 0, result.output

    verify = CliRunner().invoke(fpm_cli.cli, ["verify"])
    assert verify.exit_code == 0, verify.output
    assert "All hashes match" in verify.output


def test_install_restores_a_deleted_package_file(project: Path, tmp_path: Path) -> None:
    _installed_file(project).unlink()
    assert CliRunner().invoke(fpm_cli.cli, ["verify"]).exit_code == 1

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--registry", str(tmp_path / "registry")])
    assert result.exit_code == 0, result.output

    verify = CliRunner().invoke(fpm_cli.cli, ["verify"])
    assert verify.exit_code == 0, verify.output
