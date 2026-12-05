"""The resolver must judge package engine requirements against the real engine.

H: when FUNNELSCRIPT_VERSION is unset, fpm uses the installed `funnelscript`
distribution version instead of a hard-coded 0.4.0, so a package requiring
`>=1.0.0` resolves on a machine that has funnelscript 1.0.0.
Invariant: precedence is FUNNELSCRIPT_VERSION > installed distribution > legacy default.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError

import pytest

from fpm import cli as fpm_cli


def _installed(monkeypatch: pytest.MonkeyPatch, version: str | None) -> None:
    def fake_version(name: str) -> str:
        assert name == "funnelscript"
        if version is None:
            raise PackageNotFoundError(name)
        return version

    monkeypatch.setattr(fpm_cli, "distribution_version", fake_version)


def test_env_override_wins(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, "1.0.0")
    monkeypatch.setenv("FUNNELSCRIPT_VERSION", "0.9.0")
    assert fpm_cli.detect_engine_version() == "0.9.0"


def test_uses_installed_distribution(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, "1.0.0")
    monkeypatch.delenv("FUNNELSCRIPT_VERSION", raising=False)
    assert fpm_cli.detect_engine_version() == "1.0.0"


def test_falls_back_to_legacy_default_when_not_installed(monkeypatch: pytest.MonkeyPatch) -> None:
    _installed(monkeypatch, None)
    monkeypatch.delenv("FUNNELSCRIPT_VERSION", raising=False)
    assert fpm_cli.detect_engine_version() == "0.4.0"
