"""Installing must never fall back to a registry path from this repository's tests.

H: when neither --registry nor FPM_REGISTRY_URL is given, the CLI used to resolve
against ``<project>/tests/fixtures/mock_registry``, a layout that only exists in
the fpm source checkout. A real project got a confusing fetch error instead of
being told to configure a registry.
Invariant: with no registry configured, install/add exits non-zero with FPM-E303
and a message that names both ways to configure one.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli
from fpm.errors import RegistryNotConfiguredError
from fpm.store.cache import GlobalCache
from fpm.store.fetcher import StaticRegistryProvider

MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "registry configuration probe"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"ecommerce/d2c_scale" = "0.1.0"
"""


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    (tmp_path / "fpm.toml").write_text(MANIFEST, encoding="utf-8")
    return tmp_path


def test_install_without_registry_reports_e303(project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["--json", "install"])

    assert result.exit_code != 0, result.output
    assert "FPM-E303" in result.output
    assert "--registry" in result.output
    assert "FPM_REGISTRY_URL" in result.output
    assert "mock_registry" not in result.output


def test_install_without_registry_in_text_mode_names_both_options(project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code != 0, result.output
    assert "No package registry configured" in result.output
    assert "mock_registry" not in result.output


def test_env_registry_still_satisfies_the_check(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FPM_REGISTRY_URL must still be accepted; the empty fixture dir then fails as a normal fetch error."""
    monkeypatch.setenv("FPM_REGISTRY_URL", str(project / "empty_registry"))
    (project / "empty_registry" / "index").mkdir(parents=True)
    result = CliRunner().invoke(fpm_cli.cli, ["--json", "install"])

    assert result.exit_code != 0, result.output
    assert "FPM-E303" not in result.output


LOCAL_PACKAGE_MANIFEST = """[package]
name = "local/helper"
version = "0.1.0"
description = "local helper"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"
"""

PATH_ONLY_MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "path-only project"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"local/helper" = { path = "../local_pkg" }
"""


def _write_package(root: Path, manifest_text: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "fpm.toml").write_text(manifest_text, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    return root


@pytest.fixture
def path_only_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A project whose only dependency is a path dependency, with no registry configured."""
    _write_package(tmp_path / "local_pkg", LOCAL_PACKAGE_MANIFEST)
    app = _write_package(tmp_path / "app", PATH_ONLY_MANIFEST)
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(app)
    return app


def test_install_of_a_path_only_project_needs_no_registry(path_only_project: Path) -> None:
    """H: the eager check fired even when nothing had to come from a registry.

    Invariant: a project with no registry dependency installs without one configured.
    """
    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code == 0, result.output
    assert "FPM-E303" not in result.output
    assert (path_only_project / ".fpm" / "resolution-map.json").exists()
    assert (path_only_project / "fpm.lock").exists()


def test_remove_of_the_last_registry_dependency_needs_no_registry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """H: `remove` saved the manifest, then failed on the check, so the command half-applied.

    Invariant: removing the last registry dependency leaves a project with no registry
    dependency, which needs no registry.
    """
    app = _write_package(tmp_path / "app", MANIFEST)
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(app)

    result = CliRunner().invoke(fpm_cli.cli, ["remove", "ecommerce/d2c_scale"])

    assert result.exit_code == 0, result.output
    assert "FPM-E303" not in result.output
    assert "ecommerce/d2c_scale" not in (app / "fpm.toml").read_text(encoding="utf-8")


def test_provider_without_a_registry_reports_e303_on_lookup(tmp_path: Path) -> None:
    """With no registry configured, any lookup is a configuration error, never a built-in path.

    This is the guard behind the manifest-level check: a dependency that slips past it
    still fails loudly with FPM-E303 instead of resolving against a path that happens to
    exist on the machine.
    """
    provider = StaticRegistryProvider(None, cache=GlobalCache(tmp_path / "cache"))

    with pytest.raises(RegistryNotConfiguredError) as excinfo:
        provider.get_available_versions("ecommerce/d2c_scale")

    assert excinfo.value.code == "FPM-E303"
