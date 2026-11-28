---
name: machine-stress
description: Measure a Linux machine's power draw and temperatures under CPU or GPU load with machine-stress, or read its sensors once. Use when the user asks for a stress test, power or temperature readings, or whether the machine throttles under load.
---

# machine-stress

Read first, load second. Every command below runs on the local machine only.

| Goal | Command |
| --- | --- |
| One reading of every sensor, machine-readable | `machine-stress sample --json` |
| Would a run be allowed now? (starts nothing; exit 0 or 2) | `machine-stress check all` |
| Load the CPU for 30 s and report | `machine-stress cpu --seconds 30` |
| Load the GPU for 30 s and report | `machine-stress gpu --seconds 30` |
| Energy over the last hours, from recorded samples | `machine-stress energy --hours 2` |

Run `check` before any load and do not start one when it refuses. Never pass `--force` unless the user asked for it:
it skips the busy-GPU refusal (never the temperature limits). Exit codes: 0 completed, 2 refused, 3 stopped by a
limit or a dead load, 130 interrupted. After a run, read `runs.jsonl` and `samples.jsonl` in the state directory
(`~/.local/state/machine-stress/`); a source with `status: unavailable` is not a zero. CPU power needs a one-time root
step (`machine-stress rapl-help`): show the user the commands, do not run them.

## Rules

- This skill runs no scripts and fetches nothing; it tells you which command or API to use.
- Read the README before you change how the project is used; the repo's own rules for agents are in AGENTS.md.
