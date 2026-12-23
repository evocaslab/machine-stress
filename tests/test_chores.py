"""scripts/docs/chores.py: `last_runs` finds a `Chore:` line in any paragraph of a commit message."""

import datetime as dt
import os
import subprocess
import sys
from pathlib import Path

import chores
import pytest


@pytest.fixture(autouse=True)
def no_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # A commit hook exports GIT_DIR, which beats `-C`: without this these tests write into the real repository.
    for name in [name for name in os.environ if name.startswith("GIT_")]:
        monkeypatch.delenv(name)


def git(repo: Path, *args: str) -> str:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    return subprocess.run(  # noqa: S603 - fixed git argv, no shell
        ["git", "-C", str(repo), *identity, *args],  # noqa: S607 - git from PATH
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_chore_line_separated_by_a_blank_line_is_found(tmp_path: Path) -> None:
    _ = git(tmp_path, "init", "-q")
    _ = git(
        tmp_path,
        "commit",
        "-q",
        "--allow-empty",
        "-m",
        "tidy\n\nChore: tools-upgrade\n\nCo-Authored-By: A <a@example.com>",
    )
    runs = chores.last_runs(tmp_path)
    assert "tools-upgrade" in runs
    assert isinstance(runs["tools-upgrade"], dt.date)


def test_chore_line_in_the_last_paragraph_is_found(tmp_path: Path) -> None:
    _ = git(tmp_path, "init", "-q")
    _ = git(tmp_path, "commit", "-q", "--allow-empty", "-m", "tidy\n\nChore: changelog-fold")
    assert "changelog-fold" in chores.last_runs(tmp_path)


def test_a_commit_without_a_chore_line_adds_nothing(tmp_path: Path) -> None:
    _ = git(tmp_path, "init", "-q")
    _ = git(tmp_path, "commit", "-q", "--allow-empty", "-m", "tidy\n\nmentions Chore: x inline")
    assert chores.last_runs(tmp_path) == {}


def test_the_git_dir_of_a_hook_stays_untouched(tmp_path: Path) -> None:
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    _ = git(decoy, "init", "-q")
    inner = f"{__file__}::test_chore_line_in_the_last_paragraph_is_found"
    _ = subprocess.run(  # noqa: S603 - this interpreter runs one test of this file
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", inner],
        cwd=Path(__file__).resolve().parents[1],
        env={**os.environ, "GIT_DIR": str(decoy / ".git")},
        check=True,
        capture_output=True,
    )
    assert git(decoy, "rev-list", "--all", "--count") == "0"
    assert git(decoy, "config", "core.bare") == "false"
