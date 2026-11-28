# Dev recipes: the repo's own `dev-run` / `dev-build`. Core names, fixed group `dev`; a repo with no such area keeps the stub.

# Start the app for development (n/a: this repo ships no app)
[group('dev')]
[positional-arguments]
dev-run *args:
    @echo "n/a: no app to run in this repo (delegate to the repo's own recipe)"

# Build what the repo ships (n/a: nothing to build in this repo)
[group('dev')]
[positional-arguments]
dev-build *args:
    @echo "n/a: nothing to build in this repo (delegate to the repo's own recipe)"
