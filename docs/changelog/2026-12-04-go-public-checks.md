# chore/go-public

## What changed

- CI runs on GitHub-hosted `ubuntu-latest` only (no `vars.RUNNER` self-hosted switch), as a public repo requires.
- A docs site (`docs/site/`, `llms.txt`) and its Pages deploy workflow as a draft in `.github/workflow-drafts/pages.yml`;
  move it to `.github/workflows/` when Pages is enabled (after the repo is public).
