"""The root VERSION file (read by the product-docs scorecard) must match the package version."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_version_file_matches_package_version() -> None:
    package = tomllib.loads((ROOT / "packages/machine-stress/pyproject.toml").read_text(encoding="utf-8"))
    assert (ROOT / "VERSION").read_text(encoding="utf-8").strip() == package["project"]["version"]
