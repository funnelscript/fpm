"""The CLI must be able to report its own version."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli


class _StubDistribution:
    def __init__(self, version: str, entry_points=()) -> None:
        self.version = version
        self.entry_points = list(entry_points)


def _console_script(value: str) -> SimpleNamespace:
    return SimpleNamespace(group="console_scripts", value=value)


def _raise_missing(name: str):
    raise fpm_cli.PackageNotFoundError(name)


def _patch_metadata(
    monkeypatch: pytest.MonkeyPatch,
    modules: dict[str, list[str]],
    dists: dict[str, _StubDistribution],
) -> None:
    stub = SimpleNamespace(
        packages_distributions=lambda: modules,
        distribution=lambda name: dists[name] if name in dists else _raise_missing(name),
    )
    monkeypatch.setattr(fpm_cli, "importlib_metadata", stub)
    monkeypatch.setattr(
        fpm_cli,
        "distribution_version",
        lambda name: dists[name].version if name in dists else _raise_missing(name),
    )


def test_version_flag_prints_the_installed_version(monkeypatch) -> None:
    monkeypatch.setattr(fpm_cli, "detect_distribution_version", lambda: "9.9.9")
    result = CliRunner().invoke(fpm_cli.cli, ["--version"])

    assert result.exit_code == 0, result.output
    assert "9.9.9" in result.output


def test_version_flag_does_not_require_a_subcommand(monkeypatch) -> None:
    monkeypatch.setattr(fpm_cli, "detect_distribution_version", lambda: "9.9.9")
    result = CliRunner().invoke(fpm_cli.cli, ["--version"])

    assert result.exit_code == 0
    assert "No such option" not in result.output


def test_distribution_version_prefers_the_renamed_distribution(monkeypatch) -> None:
    _patch_metadata(
        monkeypatch,
        {"fpm": ["fnpm"]},
        {"fnpm": _StubDistribution("2.0.0", [_console_script("fpm.cli:cli")])},
    )

    assert fpm_cli.detect_distribution_version() == "2.0.0"


def test_distribution_version_reads_a_pre_rename_wheel(monkeypatch) -> None:
    """A wheel built before the rename still provides the same console script."""
    _patch_metadata(
        monkeypatch,
        {"fpm": ["fpm"]},
        {"fpm": _StubDistribution("1.0.0", [_console_script("fpm.cli:cli")])},
    )

    assert fpm_cli.detect_distribution_version() == "1.0.0"


def test_distribution_version_ignores_a_namesake_distribution(monkeypatch) -> None:
    """PyPI's ``fpm`` is the Fortran Package Manager: its console script is ``fpm:main``.

    Its wheel also installs a top-level ``fpm`` package, so owning the module name does
    not identify our distribution. Reporting 0.14.0 here would print another project's
    version (failure lesson FL-029).
    """
    _patch_metadata(
        monkeypatch,
        {"fpm": ["fpm"]},
        {"fpm": _StubDistribution("0.14.0", [_console_script("fpm:main")])},
    )

    assert fpm_cli.detect_distribution_version() == "unknown"


def test_distribution_version_reports_unknown_when_the_module_is_not_installed(monkeypatch) -> None:
    _patch_metadata(monkeypatch, {}, {})

    assert fpm_cli.detect_distribution_version() == "unknown"


def test_distribution_version_works_when_the_module_mapping_is_empty(monkeypatch) -> None:
    """An editable install does not always appear in packages_distributions()."""
    _patch_metadata(
        monkeypatch,
        {},
        {"fpm": _StubDistribution("0.1.0", [_console_script("fpm.cli:deprecated_main")])},
    )

    assert fpm_cli.detect_distribution_version() == "0.1.0"
