# Changelog

Releases of machine-stress, newest first. Per-branch notes are in [docs/changelog/](docs/changelog/README.md).

## Unreleased

- The built-in CPU workers stop on their own when the tool is killed, and 10 s after the planned end.
- The package carries its license files and metadata, and a release tag can publish it to PyPI (off by default).

## 0.1.0 (2026-12-11)

- First tagged release: `cpu`, `gpu`, `all`, `check`, `sample`, `watch`, `record`, `energy` and `rapl-help` commands.
- Versioned JSON-lines output (`schema_version: 1`) for samples and runs.
- Release recipe (`just release`), scheduled nightly gate, public-repo checks.
