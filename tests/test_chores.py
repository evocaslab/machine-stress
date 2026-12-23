"""scripts/docs/chores.py: `last_runs` finds a `Chore:` line in any paragraph of a commit message."""

import datetime as dt
import subprocess
from pathlib import Path

import chores


def git(repo: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    _ = subprocess.run(  # noqa: S603 - fixed git argv, no shell
        ["git", "-C", str(repo), *identity, *args],  # noqa: S607 - git from PATH
        check=True,
        capture_output=True,
        text=True,
    )


def test_chore_line_separated_by_a_blank_line_is_found(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    git(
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
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "tidy\n\nChore: changelog-fold")
    assert "changelog-fold" in chores.last_runs(tmp_path)


def test_a_commit_without_a_chore_line_adds_nothing(tmp_path: Path) -> None:
    git(tmp_path, "init", "-q")
    git(tmp_path, "commit", "-q", "--allow-empty", "-m", "tidy\n\nmentions Chore: x inline")
    assert chores.last_runs(tmp_path) == {}
