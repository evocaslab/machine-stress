# Why machine-stress

Before a Linux workstation or server gets heavy work, you want to know how hot it runs, how much power it draws and
whether it slows itself down. A CPU stressor, a GPU stressor and a sensor loop give no common record and no stop when it
gets too hot. `machine-stress` loads the CPU, the GPU or both, reads the sensors every second, stops at a temperature
limit and writes the readings as versioned JSON lines.

## When not to use it

- You look for faulty hardware or wrong results. `machine-stress` does not check what the load computes.
- You want live graphs in the terminal, or power per process.
- You want benchmark scores to compare machines.
- You are not on Linux, or cannot use Python 3.14.

## Compared with

Checked on 2026-12-31.

| Alternative | Best at | Pick it instead when |
| --- | --- | --- |
| [stress-ng](https://github.com/ColinIanKing/stress-ng) | Very many CPU, memory, disk and kernel stressors; can report thermal zones and RAPL power | You test one subsystem hard and watch the temperatures yourself |
| [s-tui](https://github.com/amanusk/s-tui) | Terminal graphs of CPU temperature, frequency, power and throttling, with CSV and JSON output | You watch one CPU by eye |
| [gpu-burn](https://github.com/wilicc/gpu-burn) | CUDA load on all GPUs that counts wrong results | You want to find a faulty NVIDIA GPU |
| [DCGM Diagnostics](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/dcgm-diagnostics.html) | NVIDIA's health tests, targeted power and stress included, with JSON output | You run data center NVIDIA GPUs and only the GPUs matter |
| [Phoronix Test Suite](https://github.com/phoronix-test-suite/phoronix-test-suite) | Repeatable benchmarks with system sensor monitoring | You want scores and comparisons, not only heat and power |
| [PowerJoular](https://github.com/joular/powerjoular) | Power monitoring of CPU, GPU and processes, on several systems; starts no load | You only need to measure power |

Running `stress-ng` and `gpu-burn` side by side and watching `sensors` is enough for a test you sit next to.

Two parts are why `machine-stress` exists: it refuses to start and stops the load by temperature (a sensor it cannot
read refuses the run, a busy GPU too), and one run of CPU and GPU together leaves one record in which an unreadable
source has a reason instead of a zero. No tool above was found to do all of this. `stress-ng` and `gpu-burn` can be its
load engines (`--engine stress-ng`, `--backend docker`).

## What stays out

It loads, samples, enforces limits and writes `samples.jsonl` and `runs.jsonl`. Benchmarking, power per process,
dashboards, fetching container images and changing permissions for power counters belong to other tools or to the
operator.

## Sources

Opened on 2026-12-31:

- [stress-ng](https://github.com/ColinIanKing/stress-ng) and its
  [manual page](https://github.com/ColinIanKing/stress-ng/blob/master/stress-ng.1) (`--tz`, `--thermalstat`,
  `--raplstat`; no temperature stop was seen there).
- [s-tui](https://github.com/amanusk/s-tui), [gpu-burn](https://github.com/wilicc/gpu-burn),
  [Phoronix Test Suite](https://github.com/phoronix-test-suite/phoronix-test-suite) and
  [PowerJoular](https://github.com/joular/powerjoular), their READMEs.
- [DCGM Diagnostics](https://docs.nvidia.com/datacenter/dcgm/latest/user-guide/dcgm-diagnostics.html).

The candidates came from web research and from GitHub repository searches for "stress test temperature limit cpu gpu cli" and
"hardware burn-in cpu gpu power temperature json". Commercial tools were left out when their pages could not be read. Only pages that were opened are
listed. Other tools may exist.
