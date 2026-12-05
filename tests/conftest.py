"""Shared fixtures.

`built_mock_registry` materialises the static mock registry in a temporary
directory: it copies the package sources and index files, builds each tarball
with the production packager, and rewrites the index integrity fields to match.
Tarballs are build artefacts (`*.tar.gz` is git-ignored), so tests must not
depend on committed binaries.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from fpm.store.packager import build_package_tarball

FIXTURE_REGISTRY = Path(__file__).parent / "fixtures" / "mock_registry"


@pytest.fixture
def built_mock_registry(tmp_path: Path) -> Path:
    registry = tmp_path / "mock_registry"
    shutil.copytree(FIXTURE_REGISTRY, registry)
    for index_file in sorted((registry / "index").rglob("*.json")):
        data = json.loads(index_file.read_text(encoding="utf-8"))
        package_dir = registry / data["name"]
        for info in data["versions"].values():
            tarball = registry / info["tarball_url"]
            tarball.parent.mkdir(parents=True, exist_ok=True)
            _, integrity = build_package_tarball(package_dir, tarball)
            info["integrity"] = integrity
        index_file.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return registry
