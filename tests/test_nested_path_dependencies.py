"""A path dependency's own dependencies must be resolved too.

H: `_resolve_dependencies` recursed into a registry package's dependencies but stopped
at a path package, so the path package's own dependencies were never installed, pinned
or mapped. `fpm.lock` then pinned a package whose declared dependency was absent from
the lockfile, and `.fpm/resolution-map.json` had no entry for it.
Invariant: resolving a path package resolves its dependencies as well, and a relative
path is resolved against the package that declares it, not against the process CWD.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli
from fpm.errors import CircularDependencyError
from fpm.models.manifest import Manifest
from fpm.resolver.graph import DependencyResolver
from fpm.store.fetcher import StaticRegistryProvider

APP_MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "app depends on mid by path"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"local/mid" = { path = "../mid" }
"""

MID_MANIFEST = """[package]
name = "local/mid"
version = "0.1.0"
description = "mid depends on leaf by relative path"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"

[dependencies]
"local/leaf" = { path = "../leaf" }
"""

LEAF_MANIFEST = """[package]
name = "local/leaf"
version = "0.1.0"
description = "leaf has no dependencies"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"
"""


def _write_package(root: Path, manifest: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "fpm.toml").write_text(manifest, encoding="utf-8")
    (root / "index.fnls").write_text("package demo.app;\n", encoding="utf-8")
    return root


@pytest.fixture
def nested_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    _write_package(tmp_path / "leaf", LEAF_MANIFEST)
    _write_package(tmp_path / "mid", MID_MANIFEST)
    app = _write_package(tmp_path / "app", APP_MANIFEST)
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    monkeypatch.chdir(app)
    return app


def test_install_resolves_a_nested_path_dependency(nested_project: Path) -> None:
    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code == 0, result.output
    assert "Installed 2 package(s)" in result.output

    lockfile = json.loads((nested_project / "fpm.lock").read_text(encoding="utf-8"))
    assert "local/mid@0.1.0" in lockfile["packages"]
    assert "local/leaf@0.1.0" in lockfile["packages"]

    resolution_map = json.loads((nested_project / ".fpm" / "resolution-map.json").read_text(encoding="utf-8"))
    assert "local/mid" in resolution_map["packages"]
    assert "local/leaf" in resolution_map["packages"]


def test_relative_path_resolves_against_the_declaring_package(nested_project: Path) -> None:
    """`../leaf` is written in mid's manifest, so it must resolve from mid's directory."""
    result = CliRunner().invoke(fpm_cli.cli, ["install"])

    assert result.exit_code == 0, result.output
    resolution_map = json.loads((nested_project / ".fpm" / "resolution-map.json").read_text(encoding="utf-8"))
    leaf_entry = resolution_map["packages"]["local/leaf"]["entry"]
    assert leaf_entry == str((nested_project.parent / "leaf" / "index.fnls").resolve())


def test_path_dependency_cycle_is_rejected(tmp_path: Path) -> None:
    """mid -> leaf -> mid must be caught by the existing cycle detection."""
    _write_package(tmp_path / "app", APP_MANIFEST)
    _write_package(tmp_path / "leaf", LEAF_MANIFEST + '\n[dependencies]\n"local/mid" = { path = "../mid" }\n')
    _write_package(tmp_path / "mid", MID_MANIFEST)

    manifest = Manifest.load_from_file(tmp_path / "app" / "fpm.toml")
    resolver = DependencyResolver(StaticRegistryProvider(tmp_path / "no_registry"))

    with pytest.raises(CircularDependencyError):
        resolver.resolve(manifest, base_dir=tmp_path / "app")


def test_path_package_registry_dependency_is_consulted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A registry dependency declared by a path package must be looked up, not dropped.

    mid asks for local/leaf from the registry. On the previous commit the path branch
    never recursed, so install succeeded and pinned mid as depending on a package the
    lockfile did not contain. Now the lookup happens, so the missing package is reported.
    """
    empty_registry = tmp_path / "empty_registry"
    empty_registry.mkdir()
    _write_package(tmp_path / "app", APP_MANIFEST)
    _write_package(tmp_path / "mid", MID_MANIFEST.replace('{ path = "../leaf" }', '"1.0.0"'))
    monkeypatch.setenv("FPM_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.delenv("FPM_REGISTRY_URL", raising=False)
    app = tmp_path / "app"
    monkeypatch.chdir(app)

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--registry", str(empty_registry)])

    assert result.exit_code != 0, result.output
    assert "FPM-E301" in result.output, result.output
    assert not (app / "fpm.lock").exists()
