#!/usr/bin/env bash
# Pre-tag check, run by release.sh: build the released package into a temporary directory (nothing is published).
# Usage: scripts/release/pre-tag.sh <version>
set -euo pipefail

out="$(mktemp -d)"
trap 'rm -rf "${out}"' EXIT
uv build --quiet --package evocaslab-machine-stress --out-dir "${out}"
# The wheel carries the version being released.
wheels=("${out}"/*-"${1:?version}"-*.whl)
[[ -f "${wheels[0]}" ]] || {
    echo "pre-tag: the build made no wheel for version ${1}" >&2
    exit 1
}
echo "pre-tag: built ${wheels[0]##*/} (dry run)"
