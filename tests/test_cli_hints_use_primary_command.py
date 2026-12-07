"""Runtime hints must name the primary command, not the deprecated ``fpm`` alias.

H: the console script and the distribution are ``fnpm``; ``fpm`` remains only as a
deprecated alias. A hint that tells the user to run ``fpm install`` sends them to
the deprecated entry point.
Invariant: every "missing lockfile" hint produced by the CLI names ``fnpm install``.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

from fpm import cli as fpm_cli


@pytest.mark.parametrize("command", ["verify", "graph"])
def test_missing_lockfile_hint_names_the_primary_command(
    command: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(fpm_cli.cli, ["--json", command])

    assert result.exit_code != 0, result.output
    assert "fnpm install" in result.output
    assert "'fpm install'" not in result.output


MANIFEST = """[package]
name = "demo/app"
version = "0.1.0"
description = "hint probe"
license = "MIT"
funnelscript_version = ">=0.4.0"
main = "index.fnls"

[modules]
index = "index.fnls"
"""


def test_frozen_lockfile_hint_names_the_primary_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """FPM-E402 tells the user how to regenerate the lockfile, so it is a hint as well.

    It was missed by the first pass, which only covered the missing-lockfile hints in
    verify and graph.
    """
    monkeypatch.chdir(tmp_path)
    (tmp_path / "fpm.toml").write_text(MANIFEST, encoding="utf-8")
    (tmp_path / "fpm.lock").write_text(
        '{"lockfile_version": 1, "manifest_hash": "sha256-stale", "packages": {}}',
        encoding="utf-8",
    )

    result = CliRunner().invoke(fpm_cli.cli, ["install", "--frozen"])

    assert result.exit_code != 0, result.output
    message = f"{result.output}{result.exception}"
    assert "fnpm install" in message
    assert "'fpm install'" not in message
