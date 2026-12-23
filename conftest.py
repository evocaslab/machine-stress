"""Keep a commit hook's GIT_* variables away from every test.

A hook exports GIT_DIR, which beats `git -C` and the working directory: a test's git call would write into the real
repository.
"""

import os

import pytest


def _git_variables() -> list[str]:
    return [name for name in os.environ if name.startswith("GIT_")]


# At import too: collection and module- or session-scoped fixtures run before any function fixture.
for _name in _git_variables():
    del os.environ[_name]


@pytest.fixture(autouse=True)
def no_git_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop any GIT_* variable that appeared since the import."""
    for name in _git_variables():
        monkeypatch.delenv(name)
