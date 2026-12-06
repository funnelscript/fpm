"""The metadata inspection cache must be keyed by content, not by name@version."""

from __future__ import annotations

import json
from pathlib import Path

from fpm.store.cache import GlobalCache
from fpm.store.fetcher import StaticRegistryProvider
from fpm.store.packager import build_package_tarball

NAME = "demo/pkg"
VERSION = "0.1.0"


def _build_registry(root: Path, entry: str) -> Path:
    """Materialise a one-package static registry whose manifest names `entry`."""
    pkg_dir = root / NAME
    pkg_dir.mkdir(parents=True, exist_ok=True)
    (pkg_dir / entry).write_text("package demo.pkg;\n", encoding="utf-8")
    (pkg_dir / "fpm.toml").write_text(
        "[package]\n"
        f'name = "{NAME}"\n'
        f'version = "{VERSION}"\n'
        'description = "cache probe"\n'
        'license = "MIT"\n'
        'funnelscript_version = ">=0.4.0"\n'
        f'main = "{entry}"\n\n'
        "[modules]\n"
        f'index = "{entry}"\n',
        encoding="utf-8",
    )
    tarball = root / "tarballs" / "demo" / f"pkg-{VERSION}.tar.gz"
    tarball.parent.mkdir(parents=True, exist_ok=True)
    _, integrity = build_package_tarball(pkg_dir, tarball)
    index_file = root / "index" / f"{NAME}.json"
    index_file.parent.mkdir(parents=True, exist_ok=True)
    index_file.write_text(
        json.dumps(
            {
                "name": NAME,
                "latest": VERSION,
                "description": "cache probe",
                "versions": {
                    VERSION: {
                        "version": VERSION,
                        "entry": entry,
                        "integrity": integrity,
                        "dependencies": {},
                        "funnelscript_version": ">=0.4.0",
                        "published_at": "2026-12-06T00:00:00Z",
                        "tarball_url": f"tarballs/demo/pkg-{VERSION}.tar.gz",
                    }
                },
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return root


def test_inspect_cache_distinguishes_same_name_version_from_different_registries(tmp_path: Path) -> None:
    """Two registries publishing the same name@version must not share a manifest cache entry.

    The extraction cache used for metadata inspection used to be keyed by `name@version`
    only, so the first registry inspected won and every later registry re-used its
    manifest. The resolution map then pointed at files the installed package does not
    contain.
    """
    cache = GlobalCache(tmp_path / "cache")
    first = StaticRegistryProvider(_build_registry(tmp_path / "registry_a", "index.fnls"), cache=cache)
    second = StaticRegistryProvider(_build_registry(tmp_path / "registry_b", "index.fnl"), cache=cache)

    assert first.get_package_manifest(NAME, VERSION).entry == "index.fnls"
    assert second.get_package_manifest(NAME, VERSION).entry == "index.fnl"
