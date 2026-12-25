"""The scaffolded README must name the current command, not the deprecated alias."""

from pathlib import Path

from click.testing import CliRunner

from fpm.cli import cli


def _init(target: Path) -> Path:
    result = CliRunner().invoke(cli, ["init", "demo/app", "--dir", str(target)])
    assert result.exit_code == 0, result.output
    return target


def test_scaffolded_readme_names_the_primary_command(tmp_path: Path) -> None:
    root = _init(tmp_path)

    readme = (root / "README.md").read_text(encoding="utf-8")

    assert "initialized with `fnpm`" in readme
    assert "initialized with `fpm`" not in readme


def test_scaffolded_readme_keeps_the_package_name(tmp_path: Path) -> None:
    root = _init(tmp_path)

    assert (root / "README.md").read_text(encoding="utf-8").startswith("# demo/app\n")
