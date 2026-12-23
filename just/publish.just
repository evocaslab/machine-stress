# Publishing: this repo's own release recipe; just/release.just is the template's shared release check.

# Cut a release on main: release-check, gate pass, build dry run, changelog, tag v<version>; `push` publishes it
[group('release')]
[positional-arguments]
release *args:
    scripts/release/release.sh "$@"
