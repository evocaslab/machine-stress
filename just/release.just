# Releases: checks before tagging a version (scripts/release/). Practice: HQ practices/releases-and-versions.md.

# Check a release is ready: clean tree on main, tag (default v<version>) free and equal to the pyproject version
[group('release')]
[positional-arguments]
release-check *args:
    scripts/release/check.sh "$@"

# Cut a release on main: release-check, gate pass, build dry run, changelog, tag v<version>; `push` publishes it
[group('release')]
[positional-arguments]
release *args:
    scripts/release/release.sh "$@"
