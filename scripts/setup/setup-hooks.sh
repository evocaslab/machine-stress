#!/usr/bin/env bash
# Sync the project environment (prek is a dev dependency) and install the git hooks from .pre-commit-config.yaml.
# Without a pyproject.toml (no uv project) prek is installed as a uv tool instead. Then runs the repo's own
# scripts/setup/setup-hooks-extra.sh, when there is one.
# Usage: scripts/setup/setup-hooks.sh   (safe to rerun; --overwrite replaces hooks left by pre-commit)
# Needs uv. markdownlint (a hook) needs Node.js on PATH. Runs on Linux and macOS (bash 3.2).
set -euo pipefail

cd "$(git -C "$(dirname "$0")" rev-parse --show-toplevel)"
if [[ -f pyproject.toml ]]; then
    uv sync --all-packages --all-groups
    prek=(uv run prek)
else
    uv tool install --exclude-newer "7 days" prek
    bin="$(uv tool dir --bin)"
    prek=("${bin}/prek")
fi
"${prek[@]}" --version
"${prek[@]}" install --overwrite
if [[ -f scripts/setup/setup-hooks-extra.sh ]]; then
    bash scripts/setup/setup-hooks-extra.sh
fi
