"""Tests for scripts/quality/recipe-vocabulary.py (the `just-vocabulary` hook and `just q-vocabulary`)."""

import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

_ROOT: Final[Path] = Path(__file__).resolve().parent.parent
_SCRIPT: Final[Path] = _ROOT / "scripts" / "quality" / "recipe-vocabulary.py"


def _run(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - the script under test, no shell
        [sys.executable, str(_SCRIPT), *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def _repo(tmp_path: Path, justfile: str, core: str) -> Path:
    _ = subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)  # noqa: S603, S607 - fixed git argv, no shell
    (tmp_path / "just").mkdir()
    _ = (tmp_path / "justfile").write_text(justfile, encoding="utf-8")
    _ = (tmp_path / "just/core-recipes.yaml").write_text(core, encoding="utf-8")
    _ = (tmp_path / ".repo-template.yaml").write_text("template: true\nshared:\n  - just/x.just\n", encoding="utf-8")
    return tmp_path


def test_template_passes() -> None:
    result = _run(_ROOT, "--offline")
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize(
    ("origin", "code"),
    [
        ("https://github.com/someone/generated.git", 1),
        ("git@github.com:Example/Template.git", 0),
        ("/srv/clones/template", 0),
    ],
)
def test_copied_template_flag_fails_outside_the_template(tmp_path: Path, origin: str, code: int) -> None:
    repo = _repo(tmp_path, "[group('quality')]\nq-check:\n    true\n", "q-check: quality\n")
    config = "template: true\nsource: https://github.com/example/template.git\nshared:\n  - just/x.just\n"
    _ = (repo / ".repo-template.yaml").write_text(config, encoding="utf-8")
    _ = subprocess.run(["git", "-C", str(repo), "remote", "add", "origin", origin], check=True)  # noqa: S603, S607 - fixed git argv, no shell

    result = _run(repo, "--offline")

    assert result.returncode == code, result.stderr
    assert ("remove the line" in result.stderr) == bool(code)


def test_missing_recipe_is_reported(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[group('quality')]\nq-check:\n    true\n", "q-check: quality\nq-test: quality\n")
    result = _run(repo, "--offline")
    assert result.returncode == 1
    assert "missing core recipe `q-test`" in result.stderr


def test_wrong_group_is_reported(tmp_path: Path) -> None:
    repo = _repo(tmp_path, "[group('other')]\nq-check:\n    true\n", "q-check: quality\n")
    result = _run(repo, "--offline")
    assert result.returncode == 1
    assert "missing core recipe `q-check` in group quality" in result.stderr


def test_alias_does_not_count_and_old_alias_warns(tmp_path: Path) -> None:
    justfile = "alias q-test := q-check\n[group('quality')]\nq-check:\n    true\n"
    repo = _repo(tmp_path, justfile, "q-check: quality\nq-test: quality\n")
    # The dates are read from the module files.
    _ = (repo / "just/old.just").write_text("# remove after 2020-01-01\nalias old := q-check\n", encoding="utf-8")
    result = _run(repo, "--offline")
    assert result.returncode == 1
    assert "missing core recipe `q-test`" in result.stderr
    assert "warning: just/old.just:1: alias past its remove-after date 2020-01-01" in result.stderr


def test_files_a_repo_is_meant_to_differ_in_are_not_drift(tmp_path: Path) -> None:
    source = tmp_path / "source"
    (source / "scripts" / "release").mkdir(parents=True)
    (source / "scripts" / "setup").mkdir()
    for name in ("scripts/release/release.sh", "scripts/setup/apply-variant.sh"):
        _ = (source / name).write_text("same\n", encoding="utf-8")
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "template"]):
        _ = subprocess.run(["git", "-C", str(source), *identity, *args], check=True)  # noqa: S603, S607 - fixed git argv, no shell
    repo = _repo(tmp_path / "repo", "[group('quality')]\nq-check:\n    true\n", "q-check: quality\n")
    config = f"source: {source}\nref: HEAD\nshared:\n  - scripts/release\n  - scripts/setup\n"
    _ = (repo / ".repo-template.yaml").write_text(config, encoding="utf-8")
    (repo / "scripts" / "release").mkdir(parents=True)
    _ = (repo / "scripts" / "release" / "release.sh").write_text("same\n", encoding="utf-8")
    _ = (repo / "scripts" / "release" / "pre-tag.sh").write_text("the repo's own\n", encoding="utf-8")

    result = _run(repo)

    assert result.returncode == 0, result.stderr
