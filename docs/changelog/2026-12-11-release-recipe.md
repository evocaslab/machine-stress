# claude/fill-261206-release-recipe

## What changed

- `just release <version> [push]` cuts a release: release-check, the gate pass record, a package build as a dry run
  (`scripts/release/pre-tag.sh`), a `docs/changelog/` entry since the last tag, then the tag `v<version>`.
- `scripts/release/release.sh` comes from the repo template, which now accepts a `docs/changelog/` directory.
- Closes B-261206-release-recipe.

## Tests

`tests/test_release.py` (from the template).
