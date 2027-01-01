# Changelog

Releases of machine-stress, newest first. Per-branch notes are in [docs/changelog/](docs/changelog/README.md).

## Unreleased

- A run writes each reading to `samples.jsonl` as it is taken, synced to disk, so a machine that hangs or powers off
  under load keeps what was measured. A closed terminal stops the run like Ctrl-C.
- A GPU load that Ollama refuses (an unknown model, no memory) stops the run with the reason, instead of running to
  the end as `completed` with nothing loaded.
- The built-in CPU workers stop on their own when the tool is killed, and 10 s after the planned end.
- `gpu --backend docker` needs the image on the machine (`docker pull` it first) and never leaves a container that
  starts after the run. Ctrl-C during the idle baseline no longer ends in a traceback with the Ollama backend.
- The package carries its license files and metadata, and a release tag can publish it to PyPI (off by default).

## [0.1.0] (2026-12-11)

- First tagged release: `cpu`, `gpu`, `all`, `check`, `sample`, `watch`, `record`, `energy` and `rapl-help` commands.
- Versioned JSON-lines output (`schema_version: 1`) for samples and runs.
- Release recipe (`just release`), scheduled nightly gate, public-repo checks.
