"""Packing must not fold its own output back into the archive."""

import tarfile
from pathlib import Path

from fpm.store.packager import build_package_tarball


def _make_package(root: Path) -> None:
    (root / "fpm.toml").write_text(
        '[package]\nname = "demo/pack"\nversion = "0.1.0"\n'
        'description = "demo"\nlicense = "MIT"\nmain = "index.fnls"\n',
        encoding="utf-8",
    )
    (root / "index.fnls").write_text("world W {}\n", encoding="utf-8")


def test_repeated_pack_into_a_custom_directory_is_reproducible(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    _make_package(package)
    output = package / "artifacts" / "demo-pack-0.1.0.tar.gz"

    _, first = build_package_tarball(package, output)
    _, second = build_package_tarball(package, output)

    assert first == second
    with tarfile.open(output) as archive:
        assert "artifacts/demo-pack-0.1.0.tar.gz" not in archive.getnames()


def test_repeated_pack_into_the_package_root_is_reproducible(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    package.mkdir()
    _make_package(package)
    output = package / "demo-pack-0.1.0.tar.gz"

    _, first = build_package_tarball(package, output)
    _, second = build_package_tarball(package, output)

    assert first == second
    with tarfile.open(output) as archive:
        assert "demo-pack-0.1.0.tar.gz" not in archive.getnames()
