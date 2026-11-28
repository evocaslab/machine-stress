---
id: D-261128-fresh-history-and-package-name
status: accepted
date: 2026-11-28
reopen_when: the old history is needed for a bisect, or the package is published under another name
---

# Start the public repo from a fresh history and name the distribution `evocaslab-machine-stress`

## Context

The repo started from a private template and kept its history: commits carry a personal e-mail, and the tree held template-only parts (stack variants, template changelog and backlog entries). The public-repo standard asks for safe commit identities and `evocaslab-` names for packages of the org.

## Drivers

- no personal data in a public history
- readers see only this tool, not the template it came from
- the org naming rule for packages

## Considered options

| Option | Fits the drivers | Cost | Hard to undo | Evidence |
| --- | --- | --- | --- | --- |
| **fresh repo, one commit; old repo kept private as `machine-stress-history`** (chosen) | yes | one swap | no, the old repo stays | public-repo standard, fresh-repo steps |
| rewrite the history in place | yes, but every SHA changes for every clone | a rewrite | yes | same |
| keep the history | no, the e-mail stays public | none | no | same |

## Decision

In the context of a not yet public tool with a few weeks of history, facing a personal e-mail in the commits, we chose a fresh repo with one commit over a rewrite, to achieve a clean public history, accepting that `git blame` starts at the swap; the old history stays in the private repo `evocaslab/machine-stress-history`. The distribution was never published, so it is renamed now to `evocaslab-machine-stress`; the command and the module keep their names.

## Consequences

- Good: the public history has only safe identities; no template leftovers.
- Bad: history before the swap is only in the private repo.

## Confirmation

The public-ready check (`emails`, `package-names`) passes on the new repo.

## Sources

- Public-repo standard, history rules and the fresh-repo steps
