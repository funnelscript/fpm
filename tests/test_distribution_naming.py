"""Distribution and console-script naming contract.

H: the PyPI distribution and primary command are `fnpm`, so installing this
package never shadows or is confused with PyPI `fpm` (Fortran Package Manager).
The legacy `fpm` command remains as a deprecated alias that warns on stderr
only, so `--json` stdout stays machine-readable.
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from fpm import cli as fpm_cli

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"


def _project() -> dict:
    return tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]


def test_distribution_name_is_fnpm() -> None:
    assert _project()["name"] == "fnpm"


def test_console_scripts() -> None:
    scripts = _project()["scripts"]
    assert scripts["fnpm"] == "fpm.cli:cli"
    assert scripts["fpm"] == "fpm.cli:deprecated_main"


def test_deprecated_alias_warns_on_stderr_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["fpm", "--help"])
    with pytest.raises(SystemExit) as exc:
        fpm_cli.deprecated_main()
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "deprecated" in captured.err
    assert "fnpm" in captured.err
    assert "deprecated" not in captured.out
