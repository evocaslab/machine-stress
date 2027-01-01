<picture>
  <source media="(prefers-color-scheme: dark)" srcset="brand/generated/banner-dark.svg">
  <img alt="machine-stress" src="brand/generated/banner.svg" width="96">
</picture>

# machine-stress

A CPU and GPU stress test that measures power and temperature while it runs, as a small Typer CLI. Linux, Python 3.14.
It also works as a plain sensor sampler (`sample`, `record`) with no load at all.

<!-- dossier:readme-badges:start -->

[![CI](https://github.com/evocaslab/machine-stress/actions/workflows/check.yml/badge.svg)](https://github.com/evocaslab/machine-stress/actions/workflows/check.yml) [![Release](https://img.shields.io/github/v/tag/evocaslab/machine-stress?sort=semver&label=release)](https://github.com/evocaslab/machine-stress/tags) [![License](https://img.shields.io/github/license/evocaslab/machine-stress)](https://github.com/evocaslab/machine-stress/blob/HEAD/LICENSE)

<!-- dossier:readme-badges:end -->

Status: beta (0.x, first tagged release v0.1.0; commands may still change). Why it is built and published this way:
[decision records](docs/decisions/). Other tools and when to pick one instead: [WHY.md](WHY.md).

## In plain words

`machine-stress` safely puts a Linux computer's processor, memory, and graphics card under a controlled workload while
watching temperatures, power draw, and GPU throttling. Before starting, it checks that temperature sensors are readable
and cool enough, then reads them every second and stops the test automatically if anything gets too hot or stops
working. You can also run it with no load at all to check live sensor readings or track energy use over time. It is
built for anyone setting up or checking a Linux workstation or server—and for automated agents—who wants to verify
cooling and stability before trusting the machine with heavy work.

For example, running `uv run machine-stress cpu --seconds 30` pushes every CPU thread for 30 seconds, prints a table of
minimum, average, and maximum power and temperature, and stops early if the CPU reaches 90 °C.

## Quick start

It is not on PyPI: run it from a clone. You need `git` and [uv](https://docs.astral.sh/uv/), which also installs Python.

```bash
git clone https://github.com/evocaslab/machine-stress
cd machine-stress
uv sync
uv run machine-stress sample            # every sensor once; what cannot be read says why
uv run machine-stress check all         # would a run be allowed now? starts nothing
uv run machine-stress cpu --seconds 30  # load every CPU thread for 30 s, print min/avg/max and Wh
```

A run prints one table (min, avg, max, energy, idle average per source), and writes its readings to
`~/.local/state/machine-stress/` (see [Output](#output-json-lines-the-public-contract)). Stop it any time with Ctrl-C:
the load is stopped and the partial run is still reported and recorded.

## Features

- CPU load on every thread (built-in kernels or `stress-ng`) and GPU load (Ollama generations or a pinned gpu-burn container).
- One table per run: min, avg, max, energy and idle average for power and temperature sources.
- Sensor sampling with no load (`sample`, `watch`, `record`) and energy over a window (`energy`).
- Safety: temperature limits that cannot be skipped, a busy-GPU refusal, one run at a time, loads always stopped.
- Versioned JSON-lines output (`samples.jsonl`, `runs.jsonl`) that other tools read.

Released versions are listed in [CHANGELOG.md](CHANGELOG.md).

## Commands

Options common to every command go before it: `machine-stress --force gpu --seconds 30`.

| Option | Meaning |
| --- | --- |
| `--max-cpu-temp C` | refuse to start at, and stop a run at, this CPU temperature (default 90) |
| `--max-gpu-temp C` | the same for the GPU (default 85) |
| `--state-dir PATH` | where the files below go (default `$XDG_STATE_HOME/machine-stress`, env `MACHINE_STRESS_STATE_DIR`) |
| `--force` | skip the busy refusals (never the temperature limits) |

| Command | What it does |
| --- | --- |
| `sample [--json]` | one reading of every source (two reads apart, so counters give watts) |
| `watch` | one status line per interval until Ctrl-C |
| `record` | append one `samples.jsonl` line per interval until Ctrl-C (lines older than 90 days are dropped on start) |
| `energy [--hours N]` | CPU and GPU watt-hours over a window, from `samples.jsonl` (a trapezoid; gaps are skipped) |
| `check [cpu\|gpu\|all]` | say whether a run would be allowed now and why not; starts no load |
| `cpu` | `--seconds`, `--threads`, `--engine python\|stress-ng`, `--kernels int,float,mem` |
| `gpu` | `--seconds`, `--backend ollama\|docker`, `--target MODEL_OR_IMAGE` |
| `all` | CPU and GPU together (the highest total power) |
| `rapl-help` | the one-time root step for reading the CPU energy counter (below) |

Exit codes: 0 completed, 2 refused (nothing started), 3 stopped by a limit or because a load died, 130 interrupted.

Engines: the CPU load is built in (one process per thread cycling integer, float and memory kernels) or `stress-ng` when
installed. The GPU load is, by default, long generations on a model [Ollama](https://ollama.com) already has (llama.cpp
load: it stays below the card's power limit); `--backend docker --target IMAGE` runs a digest-pinned gpu-burn image in
a hardened container (no network, read-only, all capabilities dropped). Pull the image first (`docker pull IMAGE`): a
run never downloads it.

## Safety rules

- Before any load: the temperature of each part to be loaded (CPU, GPU, both for `all`) is read; at or above the limit the run is refused, and a temperature that cannot
  be read is refused too (the limit could not be enforced). `--force` never skips this.
- A GPU run is refused when the GPU is already busy (load above 30 %): another job, often Ollama holding a model, would
  be disturbed. `--force` skips only this.
- During a run the temperatures are checked every second; reaching a limit, or the load dying (more than half of the
  built-in CPU workers, or the stress-ng/GPU load), stops the run (exit 3). Loads are stopped in every case, also on
  Ctrl-C, SIGTERM and a closed terminal (SIGHUP, ignored under `nohup`).
- The built-in CPU workers also stop on their own when the tool itself is killed, and 10 s after the planned end.
- One run at a time: a lock file `run.lock` (a kernel `flock`, released when the process dies) in the state directory. A
  second run is refused (exit 2) and names the pid that holds it.
- The CPU temperature is the package sensor (`Tctl`, `Package id`) when there is one: a per-CCD or per-core sensor
  spikes about 15 C above it in the first second of a full load.
- Nothing is sent anywhere; the only network access is `127.0.0.1:11434` for the Ollama backend.

## Output: JSON lines, the public contract

Two files in the state directory, one JSON object per line. Other tools (an agent that forwards them, a dashboard) read
them, so the shape is versioned (`schema_version: 1`; a field is added only with a version bump) and covered by tests
(`packages/machine-stress/tests/test_store.py`). The models are in `packages/machine-stress/src/machine_stress/schema.py`.

`samples.jsonl`, one line per reading:

```json
{"schema_version": 1, "machine": "box1", "at": "2026-11-18T12:00:00.123Z", "run_id": "76d98b8aaa41",
 "sources": {
   "gpu0.power_w": {"status": "ok", "value": 41.0, "unit": "W", "energy_j": null},
   "hwmon.k10temp.Tctl_c": {"status": "ok", "value": 61.4, "unit": "C", "energy_j": null},
   "rapl.package-0.power_w": {"status": "unavailable", "reason": "permission denied: /sys/class/powercap/intel-rapl:0/energy_uj (`machine-stress rapl-help` shows the one-time fix)"}},
 "text": {"gpu0.name": "NVIDIA GeForce GTX 1070"},
 "throttle": {"gpu0": ["sw_power_cap"]},
 "on_battery": null}
```

- `machine`: the hostname. `at`: UTC ISO 8601 with milliseconds and a `Z`. `run_id`: the run that took the reading,
  `null` for `record`.
- `sources`: one entry per source, keyed `<family>.<name>_<unit>` (`gpu0.power_w`, `gpu0.temp_c`, `gpu0.util_pct`,
  `gpu0.sm_mhz`, `hwmon.<chip>.<label>_c`, `rapl.<domain>.power_w`, `cpu.freq_mhz`, `battery.power_w`, ...). The unit
  suffix is `w`, `c`, `pct`, `mhz` or `flag` (an unavailable whole family, such as `nvidia` or `rapl`, has no suffix).
- A source that gave a number is `{"status": "ok", "value", "unit", "energy_j"}`; `energy_j` is the exact joules of a
  counter source (RAPL) over the interval since the previous line, else `null`.
- A source that could not be read is `{"status": "unavailable", "reason": "..."}`. It is never a zero and never missing
  without a reason: a reader must not treat it as a measurement.
- `throttle`: per GPU, the NVML slowdown reasons active (`sw_power_cap`, `sw_thermal`, `hw_slowdown`, ...), empty when none.
- `on_battery`: `true`, `false`, or `null` when the machine has no power supply to ask.

`runs.jsonl`, one line per finished run (also a stopped or interrupted one):

```json
{"schema_version": 1, "machine": "box1", "run_id": "76d98b8aaa41", "started": "2026-11-18T12:00:03.000Z",
 "seconds": 10.0, "mode": "cpu", "threads": 32, "backend": "python", "stopped_by": "completed", "exit_code": 0,
 "cpu_limit_c": 90.0, "gpu_limit_c": 85.0,
 "summary": {"gpu0.power_w": {"unit": "W", "samples": 10, "minimum": 49.3, "average": 60.4, "maximum": 142.3,
                              "energy_wh": 0.152, "idle_average": 98.8}},
 "throttle_events": {"gpu0:sw_power_cap": 1},
 "unavailable": {"rapl.core.power_w": "permission denied: ..."}}
```

`stopped_by` is `completed`, `interrupted`, `CPU|GPU <value> C >= limit <limit> C`, `CPU|GPU temperature unreadable` or `<load> load ended early`.
`energy_wh` is set only for power (`_w`) sources. The energy is that of the CPU package and the GPU board, not the
power at the wall.

## What it records and how it stops a run

Every second a run reads each source (CPU package power from RAPL, hwmon and GPU temperatures, GPU power, frequencies,
GPU throttle reasons). Each reading under load is appended to `samples.jsonl` as it is taken and synced to disk, so a
machine that hangs or powers off keeps what was measured. When the run ends (completed, stopped or interrupted), it
appends one line with the min/avg/max and energy per source to `runs.jsonl`. It stops the load on the first of: the
time is up (`completed`), Ctrl-C, SIGTERM or a closed terminal (`interrupted`), a temperature at or above its limit,
or a load that ended early (a process that died, or an Ollama error answer). A temperature that cannot be read refuses
the run before it starts. An illustrative `runs.jsonl` line of a run that a limit stopped after 41 s of a 60 s request
(exit code 3, fields shortened):

```json
{"schema_version": 1, "run_id": "3f0c9a1d52be", "mode": "cpu", "seconds": 41.0, "stopped_by": "CPU 90 C >= limit 90 C", "exit_code": 3, "cpu_limit_c": 90.0, "summary": {"hwmon.k10temp.Tctl_c": {"unit": "C", "samples": 41, "minimum": 48.1, "average": 81.7, "maximum": 90.4}}}
```

## CPU power needs a one-time maintainer step (RAPL)

Without it the CPU temperature, the GPU power and everything else work, but `rapl.*.power_w` is `unavailable`, because
since 2020 the kernel hides the energy counter from normal users (Platypus, CVE-2020-8694). `machine-stress rapl-help`
prints the exact commands (a group `machine-stress`, a udev rule, a new login) and how to undo them. Giving a group read
access re-opens that side channel to its members: fine on a single-user desktop, not on a shared host. Nothing in this
package runs `sudo`.

## Use with AI agents

An agent can drive machine-stress like a person: `machine-stress sample --json` gives one machine-readable reading,
`machine-stress check all` says whether a run is allowed without starting one (exit 0 or 2), and the JSON-lines files
above are the stable, versioned output to read after a run. The skill in
[skills/machine-stress/SKILL.md](skills/machine-stress/SKILL.md) tells an agent when to use it and which safety rules
it must not skip.

## Development

```bash
just q-fast    # fixers + quick checks while editing
just q-check   # the full gate
just q-boundaries  # the layer rules of ARCHITECTURE.md (import-linter)
just q-ommascan    # the public-profile security scan (needs ommascan and OMMASCAN_RULES)
```

Layout and boundaries: [ARCHITECTURE.md](ARCHITECTURE.md). Rules for agents: [AGENTS.md](AGENTS.md). Repo tooling and
chores: [docs/README.md](docs/README.md).
The name and marks: [brand book](docs/brand.md). What it is for: [user stories](docs/user-stories.md).

## License

The code is dual licensed, MIT OR Apache-2.0 ([LICENSE](LICENSE), [LICENSE-MIT](LICENSE-MIT),
[LICENSE-APACHE](LICENSE-APACHE)). The documentation and the brand kit in `brand/` are CC BY 4.0. Security reports:
[SECURITY.md](SECURITY.md).

## Needs

Generated from `needs.yaml` (`needs render`).

<!-- needs:begin (generated by scripts/needs.py render; do not edit) -->
| Need | Contexts | Level | Why |
| --- | --- | --- | --- |
| `git` (tool) | develop, release | required | version control and worktrees |
| `uv` (tool) | develop, test | required | runs the Python tools, helper scripts and the hooks |
| `python` (tool) | develop, test | required | the interpreter uv installs for the packages and scripts |
| `just` (tool) | develop, test, release | required | every command is a recipe |
| `prek` (tool) | develop | required | runs the gate hooks (.pre-commit-config.yaml) |
| `gh` (tool) | develop, release | required | pull requests, issues and the template clones |
| `node` (tool) | develop | optional | the markdownlint hook runs on Node |
| `tmux` (tool) | develop | optional | hosts the Claude Code sessions (just cc-1) |
| `claude` (tool) | develop | optional | Claude Code is the agent that works in this repo |
| `nvidia-smi` (tool) | run | optional | reads the NVIDIA GPU power, temperature, clocks and throttle reasons |
| `stress-ng` (tool) | run | optional | optional CPU engine (cpu --engine stress-ng) |
| `ollama` (tool) | run | optional | default GPU load: a long generation on a model it already has (llama.cpp) |
| `docker` (tool) | run | optional | optional GPU backend (gpu --backend docker, a gpu-burn image) |
| `pypi.org,files.pythonhosted.org,github.com` (network) | develop, test, release | required | uv sync and the hook repos are fetched on first use; later runs work offline |
<!-- needs:end -->
