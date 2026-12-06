---
id: B-261206-scheduled-t4
status: todo
requested: 2026-12-06
area: tooling
priority: -10
---

# No scheduled T4: dependency audit and whole-history secret scan run only by hand

Found while writing the development flow model (`docs/architecture/dev-flow/`,
[HQ dev-flow](https://github.com/evocaslab/hq/blob/main/practices/dev-flow.md)). No workflow of this repo has a
schedule; the dependency audit (`docs/CHORES.md`) and `just q-secrets` depend on someone running them.

## Done when

- Both run on a schedule and a finding becomes a backlog item or an alert, or this file records why not.
- The model's `t4` element says what is real.
