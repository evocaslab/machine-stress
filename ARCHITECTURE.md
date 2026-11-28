# Architecture

Reviewed against the code on 2026-11-18.

`machine-stress` loads the CPU and the GPU of one Linux machine for a short time while it samples power and
temperature, and writes what it measured as JSON lines. A person runs it from a terminal; another tool (HQ's outpost
agent) may later read and forward its files. It runs no service and sends nothing anywhere.

Colours repeat what the shapes already say (person: stadium, service: box, store: cylinder, external: dashed outline),
see the [palette](https://github.com/evocaslab/hq/blob/main/practices/architecture-diagrams.md#colour).

## Context

```mermaid
flowchart LR
    accTitle: Context
    accDescr: The maintainer runs the CLI, which reads kernel and NVIDIA sensors, loads the GPU through Ollama or Docker, and writes JSON lines that another tool reads.
    user(["Maintainer [person]"]) -->|"runs [CLI]"| cli["machine-stress [Python]"]
    cli -->|"reads [sysfs, nvidia-smi]"| sensors["Sensors [external]"]
    cli -->|"loads the GPU [HTTP on loopback, docker]"| gpu["Ollama or Docker [external]"]
    cli -->|"writes [JSON lines]"| state[("state directory [files]")]
    reader["Outpost, dashboard [external]"] -.->|"reads [JSON lines]"| state
    classDef person fill:#F2E6ED,stroke:#A8558A,stroke-width:2px,color:#1B1F24
    classDef service fill:#D9EAF3,stroke:#0072B2,stroke-width:2px,color:#1B1F24
    classDef store fill:#E0ECE0,stroke:#2E7D32,stroke-width:2px,color:#1B1F24
    classDef external fill:#E9E9E9,stroke:#6E6E6E,stroke-width:2px,color:#1B1F24,stroke-dasharray:5 3
    class user person
    class cli service
    class state store
    class sensors,gpu,reader external
```

## Containers

```mermaid
flowchart TB
    accTitle: Containers
    accDescr: One CLI process holds the lock, starts load processes, samples the sources every second and appends to two files.
    subgraph host["The machine"]
        cli["machine-stress [Python]<br/>one run at a time"] -->|"starts, stops [processes, thread, container]"| load["load [python workers, stress-ng, Ollama stream, docker]"]
        cli -->|"takes [flock]"| lock[("run.lock")]
        cli -->|"appends [JSON lines]"| samples[("samples.jsonl")]
        cli -->|"appends [JSON lines]"| runs[("runs.jsonl")]
    end
    classDef service fill:#D9EAF3,stroke:#0072B2,stroke-width:2px,color:#1B1F24
    classDef store fill:#E0ECE0,stroke:#2E7D32,stroke-width:2px,color:#1B1F24
    class cli,load service
    class lock,samples,runs store
```

## Codemap

All in `packages/machine-stress/src/machine_stress/`.

- `cli.py`: the Typer commands and the shared options; parses, calls, prints. No logic of its own.
- `run.py`: one run: lock, preflight, idle baseline, load, the per-second limit check, stop, report, record.
- `safety.py`: pure decisions (may a run start, must it stop); hard refusals that `--force` never skips, soft ones it does.
- `sampler.py`, `sources/`: read every source (sysfs RAPL, hwmon, cpufreq, power_supply, `nvidia-smi`) into a `Sample`;
  an unreadable source gets a reason, never a number. Paths live in `model.Env`, so tests read canned trees.
- `counters.py`: counter-delta maths with wraparound (`max_energy_range_uj`); the only place energy is derived.
- `stats.py`, `report.py`: min/avg/max/energy over a run and the printed table.
- `schema.py`, `store.py`: the JSON-lines contract (pydantic, `extra="forbid"`) and appending, reading and pruning it.
- `lock.py`: the `flock` lock file. `engines/`: the loads behind one `Load` protocol (start, alive, stop).

## Invariants

- A source that could not be read is `unavailable` with a reason in every output; it is never a zero (`test_store.py`).
- Counter wraparound is handled in one function (`counters.counter_delta`, `test_sources.py`).
- A temperature that cannot be read refuses a run and stops a running one (`test_safety.py`).
- The temperature limits cannot be skipped by `--force`; two runs never overlap (`test_safety.py`).
- Only `cli.py` prints to the user as a command; `safety.py`, `stats.py`, `counters.py` and `schema.py` do no I/O.
- The JSON-lines shape changes only with a `schema_version` bump and the README section.
