# Changelog 2026-12

## 2026-12-04: chore/go-public

### What changed

- CI runs on GitHub-hosted `ubuntu-latest` only (no `vars.RUNNER` self-hosted switch), as a public repo requires.
- The docs site (`docs/site/`) gains `llms.txt` and a stylesheet file, and its Content Security Policy no longer
  allows inline styles. It is deployed by `.github/workflows/pages.yml`.

## 2026-12-06: Development flow model (claude/dev-flow-rollout)

HQ backlog item B-261206-dev-flow-rollout-all-repos (partial slice).

### Added

- `docs/architecture/dev-flow/`: a hand-written Atlas model of the path from commit to main: what runs at commit, push,
  landing, in CI and periodically, and that releasing is not wired yet.
- `AGENTS.md`: the "Development flow" rule and `dev-flow` in the `Conformance:` line.
- Backlog items B-261206-release-recipe and B-261206-scheduled-t4 for the missing pieces.

### Tests

No code change; the model passes `atlas check`.

## 2026-12-11: claude/fill-261206-release-recipe

### What changed

- `just release <version> [push]` cuts a release: release-check, the gate pass record, a package build as a dry run
  (`scripts/release/pre-tag.sh`), a `docs/changelog/` entry since the last tag, then the tag `v<version>`.
- `scripts/release/release.sh` comes from the repo template, which now accepts a `docs/changelog/` directory.
- Closes B-261206-release-recipe.

### Tests

`tests/test_release.py` (from the template).

## 2026-12-11: chore/scheduled-t4

### What changed

- The nightly run also audits the locked dependencies: new recipe `just q-audit` (`uv audit`, OSV). The secret scan was
  already in it. A red run is mailed by GitHub and blocks the next release tag.
- The `deps-audit` chore pointed at `uvx osv-scanner`, which does not exist on PyPI; it now uses the nightly run or
  `just q-audit`.
- Closes B-261206-scheduled-t4.

### Tests

None; the workflow was run once by hand after landing.

## 2026-12-15: claude/fill-261215-product-docs-fill-cells

Closes B-261215-product-docs-fill-cells.

- README: `Features` and `Roadmap` sections.
- `CHANGELOG.md` at the root (0.1.0) and a root `VERSION` file, with a test that it matches the package version.
- Tests: `tests/test_version_file.py`.

## 2026-12-23: PyPI publishing, off by default

- `evocaslab-machine-stress` carries its license metadata and both license files.
- A release tag publishes to PyPI only when the repo variable `PUBLISH_PYPI` is `true` (trusted publishing).

## 2026-12-23: shellcheck-012

- `shellcheck` 0.12.0.1. Flagged scripts run command substitutions with `set -e` where bash has `inherit_errexit`,
  and `grep -q` checks read their input without a pipe.

## 2026-12-26: A load never outlives its run

- `cpu_worker` gets a `Lease`: the pid of its parent and a time limit (the planned seconds plus 10 s). It ends after the
  current kernel when the parent is gone or the time is up. Before, a SIGKILL of the tool left every worker running with
  nobody watching the temperatures.
- Docker: the image must be local (`--pull=never`, checked before the run). A client that has not started its container
  when the run ends is killed, then the container is killed by name once more.
- Stopping an Ollama load that never started no longer raises.
- Tests: `packages/machine-stress/tests/test_engines.py` (no load: a worker with no kernels, inside the test process).

## 2026-12-31: Readings survive a crash

- A run writes each reading to `samples.jsonl` as it is taken, synced to disk, so a machine that hangs or powers off
  under load keeps what was measured. The line shape is unchanged.
- A closed terminal (SIGHUP) stops the run like Ctrl-C, except under `nohup`.
- An Ollama error answer now also reports the start of its body and is printed when the run stops.

## 2026-12-31: A GPU run without load is no longer "completed"

- `gpu` with the Ollama backend: an error answer (such as a `--target` model that is not installed) ends the load, and
  the run stops with `gpu load ended early`. Before, the request was repeated until the time was up and the run ended
  as `completed` with no load on the GPU.
- README: the real `stopped_by` texts, and when `samples.jsonl` is written.
- Tests: `packages/machine-stress/tests/test_engines.py` (a local server that answers with an error, no load).
