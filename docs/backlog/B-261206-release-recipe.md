---
id: B-261206-release-recipe
status: todo
requested: 2026-12-06
area: tooling
---

# Wire the release: a `just release` recipe, a changelog section and the first tag

Found while writing the development flow model (`docs/architecture/dev-flow/`,
[HQ dev-flow](https://github.com/evocaslab/hq/blob/main/practices/dev-flow.md)). There is no tag and no `just release`
recipe. `scripts/release/release.sh` is present but unwired: it needs a root `CHANGELOG.md` section, while this repo
keeps `docs/changelog/`. `release.yml` already makes a GitHub release for a pushed `v*` tag.

## Done when

- A recipe runs release-check, the gate pass record, a package build as a dry run, a changelog check and tags
  `vX.Y.Z`; the shared release scripts are changed in the template, not here.
- `AGENTS.md` (Versioning) and the model's `rel` element say what is real.
