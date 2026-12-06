# Development flow model (claude/dev-flow-rollout)

HQ backlog item B-261206-dev-flow-rollout-all-repos (partial slice).

## Added

- `docs/architecture/dev-flow/`: a hand-written Atlas model of the path from commit to main: what runs at commit, push,
  landing, in CI and periodically, and that releasing is not wired yet.
- `AGENTS.md`: the "Development flow" rule and `dev-flow` in the `Conformance:` line.
- Backlog items B-261206-release-recipe and B-261206-scheduled-t4 for the missing pieces.

## Tests

No code change; the model passes `atlas check`.
