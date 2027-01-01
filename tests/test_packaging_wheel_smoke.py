"""Release contract for the published ``fnpm`` wheel.

BL-005: a release is only valid when the built artifact is named ``fnpm``, carries
the version that will be tagged, and installs both console scripts (``fnpm`` plus
the deprecated ``fpm`` alias). Assertions run against the wheel that would be
uploaded, not against the working tree, so a packaging regression cannot pass.

Building uses the backend in an isolated environment, which is why the fixture
shells out to ``uv build``. The optional end-to-end case installs the wheel into a
throwaway virtual environment; it is opt-in (``FPM_WHEEL_E2E=1``) because it needs
network access to resolve runtime dependencies.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tarfile
import tomllib
import venv
import zipfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_RELEASE_VERSION = "0.2.0"


def _pyproject_version() -> str:
    data = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    return data["project"]["version"]


@pytest.fixture(scope="module")
def wheel(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Build the wheel that a release tag would upload."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv is required to build the release wheel")
    out_dir = tmp_path_factory.mktemp("wheel")
    completed = subprocess.run(
        [uv, "build", "--out-dir", str(out_dir)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    wheels = sorted(out_dir.glob("fnpm-*.whl"))
    assert len(wheels) == 1, f"expected one fnpm wheel, found {wheels}"
    assert (out_dir / f"fnpm-{EXPECTED_RELEASE_VERSION}.tar.gz").exists()
    return wheels[0]


def _read_wheel_member(wheel: Path, suffix: str) -> str:
    with zipfile.ZipFile(wheel) as archive:
        names = [name for name in archive.namelist() if name.endswith(suffix)]
        assert len(names) == 1, f"expected exactly one {suffix}, found {names}"
        return archive.read(names[0]).decode("utf-8")


def test_wheel_filename_carries_the_release_version(wheel: Path) -> None:
    assert wheel.name == f"fnpm-{EXPECTED_RELEASE_VERSION}-py3-none-any.whl"


def test_wheel_metadata_matches_the_tagged_release(wheel: Path) -> None:
    metadata = _read_wheel_member(wheel, ".dist-info/METADATA")
    fields = {}
    for line in metadata.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            fields.setdefault(key, value)

    assert fields["Name"] == "fnpm"
    assert fields["Version"] == EXPECTED_RELEASE_VERSION
    assert fields["Version"] == _pyproject_version()
    assert fields["Requires-Python"] == ">=3.11"


def test_wheel_installs_both_console_scripts(wheel: Path) -> None:
    entry_points = _read_wheel_member(wheel, ".dist-info/entry_points.txt")
    scripts = dict(line.split(" = ", 1) for line in entry_points.splitlines() if " = " in line)

    assert scripts["fnpm"] == "fpm.cli:cli"
    assert scripts["fpm"] == "fpm.cli:deprecated_main"


def test_sdist_is_published_alongside_the_wheel(wheel: Path) -> None:
    """PyPI releases ship an sdist too, and it must contain the package sources."""
    sdist = wheel.parent / f"fnpm-{EXPECTED_RELEASE_VERSION}.tar.gz"
    with tarfile.open(sdist) as archive:
        names = archive.getnames()

    assert any(name.endswith("/src/fpm/cli.py") for name in names)
    assert any(name.endswith("/pyproject.toml") for name in names)


@pytest.mark.skipif(
    os.environ.get("FPM_WHEEL_E2E") != "1",
    reason="set FPM_WHEEL_E2E=1 to install the built wheel into a throwaway environment",
)
def test_wheel_runs_in_a_clean_environment(wheel: Path, tmp_path: Path) -> None:
    uv = shutil.which("uv")
    assert uv is not None
    env_dir = tmp_path / "venv"
    venv.create(env_dir, with_pip=False)
    python = env_dir / "bin" / "python"

    install = subprocess.run(
        [uv, "pip", "install", "--python", str(python), "--quiet", str(wheel)],
        capture_output=True,
        text=True,
    )
    assert install.returncode == 0, install.stdout + install.stderr

    version = subprocess.run(
        [str(env_dir / "bin" / "fnpm"), "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert version.returncode == 0, version.stderr
    assert version.stdout.strip() == f"fnpm, version {EXPECTED_RELEASE_VERSION}"

    deprecated = subprocess.run(
        [str(env_dir / "bin" / "fpm"), "--version"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert deprecated.returncode == 0, deprecated.stderr
    assert deprecated.stdout.strip() == f"fpm, version {EXPECTED_RELEASE_VERSION}"
    assert "deprecated" in deprecated.stderr
    assert "deprecated" not in deprecated.stdout
