"""The root conftest.py keeps an inherited GIT_DIR away from a test's git calls; without it they reach that repo."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Final

import pytest

_CONFTEST: Final[Path] = next(
    parent / "conftest.py" for parent in Path(__file__).resolve().parents if (parent / "conftest.py").is_file()
)
_PROBE: Final[str] = """\
import subprocess


def test_writes(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    subprocess.run(["git", "-C", str(tmp_path), "config", "probe.written", "yes"], check=True)
"""


@pytest.mark.parametrize("flags", [[], ["--noconftest"]], ids=["guarded", "guard-off"])
def test_inherited_git_dir_reaches_a_test_only_without_the_guard(tmp_path: Path, flags: list[str]) -> None:
    clean = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    decoy = tmp_path / "decoy"
    _ = subprocess.run(["git", "init", "-q", str(decoy)], env=clean, check=True)  # noqa: S603, S607 - fixed git argv
    inner = tmp_path / "inner"
    inner.mkdir()
    _ = shutil.copy(_CONFTEST, inner / "conftest.py")
    _ = (inner / "test_probe.py").write_text(_PROBE, encoding="utf-8")
    _ = (inner / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

    _ = subprocess.run(  # noqa: S603 - this interpreter's pytest on the probe above, no shell
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *flags, "test_probe.py"],
        cwd=inner,
        env={**clean, "GIT_DIR": str(decoy / ".git")},
        check=True,
        capture_output=True,
    )

    written = "written" in (decoy / ".git" / "config").read_text(encoding="utf-8")
    assert written is bool(flags)
