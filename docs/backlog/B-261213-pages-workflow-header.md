---
id: B-261213-pages-workflow-header
status: todo
requested: 2026-12-13
area: docs
priority: -10
---

# Fix the pages.yml header that still calls the live workflow a draft

The header comment of `.github/workflows/pages.yml` says "Draft ... Move this file there once the repo is public", but
the workflow is live. Replace those lines with "The docs site: docs/site/ (overview page and llms.txt) deployed to
GitHub Pages on every push to main." and keep the settings notes below.

Pushing a change under `.github/workflows/` needs a GitHub token with the `workflow` scope, which not every machine has.

## Progress

Found while landing `chore/go-public`; left out there because that machine's token lacks the scope.
