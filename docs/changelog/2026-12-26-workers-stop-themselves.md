# A load never outlives its run (2026-12-26)

- `cpu_worker` gets a `Lease`: the pid of its parent and a time limit (the planned seconds plus 10 s). It ends after the
  current kernel when the parent is gone or the time is up. Before, a SIGKILL of the tool left every worker running with
  nobody watching the temperatures.
- Docker: the image must be local (`--pull=never`, checked before the run). A client that has not started its container
  when the run ends is killed, then the container is killed by name once more.
- Stopping an Ollama load that never started no longer raises.
- Tests: `packages/machine-stress/tests/test_engines.py` (no load: a worker with no kernels, inside the test process).
