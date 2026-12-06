"""The CLI must be able to report its own version."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError

from click.testing import CliRunner

from fpm import cli as fpm_cli


def _metadata_stub(versions: dict[str, str]):
    def _version(dist_name: str) -> str:
        if dist_name in versions:
            return versions[dist_name]
        raise PackageNotFoundError(dist_name)

    return _version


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
    monkeypatch.setattr(fpm_cli, "distribution_version", _metadata_stub({"fnpm": "2.0.0", "fpm": "1.0.0"}))
    assert fpm_cli.detect_distribution_version() == "2.0.0"


def test_distribution_version_falls_back_to_the_legacy_name(monkeypatch) -> None:
    monkeypatch.setattr(fpm_cli, "distribution_version", _metadata_stub({"fpm": "1.0.0"}))
    assert fpm_cli.detect_distribution_version() == "1.0.0"


def test_distribution_version_reports_unknown_when_not_installed(monkeypatch) -> None:
    monkeypatch.setattr(fpm_cli, "distribution_version", _metadata_stub({}))
    assert fpm_cli.detect_distribution_version() == "unknown"
