#!/usr/bin/env bash
# Release check: the version tag matches the released version (HQ practices/releases-and-versions.md).
# Usage: scripts/release/check.sh [<tag>] [<manifest>]
#   <tag>       the tag to cut, e.g. v1.2.3 (default: "v" + the version)
#   <manifest>  read the version from this Cargo.toml, package.json or pyproject.toml instead
# Without <manifest> the version is the part `release` of versions.yaml at HEAD, read by `hq repos-versions
# release`. Without versions.yaml, or without the `hq` command, it is read from the first of package.json,
# Cargo.toml (when it has a version), web/package.json and the only packages/*/pyproject.toml that exists.
# Fails on: a dirty tree, a branch other than main, a tag that already exists, a tag that differs from
# "v<version>". Add the gate (`just q-check`) and smoke checks here once the repo has a release.
set -euo pipefail

usage() {
    sed -n '3,9s/^# \{0,1\}//p' "${0}" >&2
    exit 2
}

[[ "${1:-}" == -h || "${1:-}" == --help ]] && usage

manifest="${2:-}"
if [[ -z "${manifest}" && -f versions.yaml ]] && command -v hq >/dev/null 2>&1; then
    file=versions.yaml
    # hq prints its own error on stderr.
    version="$(hq repos-versions release "${PWD}" --ref HEAD)" || {
        echo "release-check: cannot read the release version from ${file} at HEAD" >&2
        exit 1
    }
else
    # A repo that renamed the example package still has one: read that one.
    packages=(packages/*/pyproject.toml)
    file=packages/example/pyproject.toml
    [[ ${#packages[@]} -eq 1 && -f "${packages[0]}" ]] && file="${packages[0]}"
    [[ -f web/package.json ]] && file=web/package.json
    # A Cargo.toml without a version of its own (only member crates have one) does not count.
    [[ -f Cargo.toml && -n "$(sed -n '/^version = "/p' Cargo.toml)" ]] && file=Cargo.toml
    [[ -f package.json ]] && file=package.json
    file="${manifest:-${file}}"
    [[ -f "${file}" ]] || {
        echo "release-check: ${file} not found" >&2
        exit 1
    }
    if [[ -z "${manifest}" && -f versions.yaml ]]; then
        echo "release-check: note: no hq command, read ${file} instead of versions.yaml" >&2
    fi
    if [[ "${file}" == *.json ]]; then
        version="$(sed -n 's/^  "version": "\(.*\)",\{0,1\}$/\1/p' "${file}" | head -n 1)"
    else
        version="$(sed -n 's/^version = "\(.*\)"$/\1/p' "${file}" | head -n 1)"
    fi
fi
[[ -n "${version}" ]] || {
    echo "release-check: no static version in ${file}" >&2
    exit 1
}
tag="${1:-v${version}}"

if [[ "${tag}" != "v${version}" ]]; then
    echo "release-check: tag ${tag} does not equal v${version} from ${file}" >&2
    exit 1
fi
if [[ -n "$(git status --porcelain)" ]]; then
    echo "release-check: the working tree is not clean" >&2
    exit 1
fi
branch="$(git rev-parse --abbrev-ref HEAD)"
if [[ "${branch}" != main ]]; then
    echo "release-check: on ${branch}, release from main" >&2
    exit 1
fi
if git rev-parse -q --verify "refs/tags/${tag}" >/dev/null; then
    echo "release-check: tag ${tag} already exists" >&2
    exit 1
fi
echo "release-check: ok, ${tag} matches ${file}"
