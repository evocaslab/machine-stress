# Changelog 2026-11

## 2026-11-28: chore/public-standard

### What changed

- Ready for a public repo: LICENSE (MIT OR Apache-2.0), SECURITY.md, a brand kit (`brand/`, `docs/brand.md`), user
  stories, a decision record (fresh history, package name), `dossier.yaml` and an agent skill in
  `skills/machine-stress/`; the README has "Use with AI agents" and "License" sections.
- CI: the check workflow (SHA-pinned actions, `contents: read`, GitHub-hosted) and a release workflow on `v*` tags.
- The Python distribution is now `evocaslab-machine-stress` (never published); the command is still `machine-stress`.
- Template leftovers removed: the stack variants, their Dependabot entries, `apply-variant.sh`, the template changelog
  and backlog entries.
- The RAPL help names `"$USER"` instead of a user name; README examples use a neutral host name.

### Tests

Unchanged; `just q-check` in CI.
