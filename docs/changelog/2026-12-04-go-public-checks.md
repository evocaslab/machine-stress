# chore/go-public

## What changed

- CI runs on GitHub-hosted `ubuntu-latest` only (no `vars.RUNNER` self-hosted switch), as a public repo requires.
- The docs site (`docs/site/`) gains `llms.txt` and a stylesheet file, and its Content Security Policy no longer
  allows inline styles. It is deployed by `.github/workflows/pages.yml`.
