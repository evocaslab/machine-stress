"""Safety decisions, pure: may a run start, and must a running one stop. The readings are the inputs."""

from dataclasses import dataclass, field
from typing import Final, Literal

from machine_stress.model import Sample
from machine_stress.stats import cpu_temp, gpu_values

Mode = Literal["cpu", "gpu", "all"]
DEFAULT_CPU_LIMIT_C: Final = 90.0
DEFAULT_GPU_LIMIT_C: Final = 85.0
GPU_BUSY_PCT: Final = 30.0  # another job already uses the GPU above this load


@dataclass(frozen=True)
class Limits:
    """The temperature limits in C: a run does not start at them and stops when a reading reaches them."""

    cpu_c: float = DEFAULT_CPU_LIMIT_C
    gpu_c: float = DEFAULT_GPU_LIMIT_C


@dataclass(frozen=True)
class Verdict:
    """Why a run may not start: `hard` reasons even `--force` cannot skip, `soft` ones it can."""

    hard: list[str] = field(default_factory=list[str])
    soft: list[str] = field(default_factory=list[str])

    def refusals(self, *, force: bool) -> list[str]:
        """Return the reasons that stop the run: every hard one, and the soft ones unless FORCE."""
        return [*self.hard, *([] if force else self.soft)]


def wants_cpu(mode: Mode) -> bool:
    """Return True when MODE loads the CPU."""
    return mode in {"cpu", "all"}


def wants_gpu(mode: Mode) -> bool:
    """Return True when MODE loads the GPU."""
    return mode in {"gpu", "all"}


def assess(first: Sample, mode: Mode, limits: Limits) -> Verdict:
    """Return the verdict for a run of MODE given the first reading.

    Hard: a temperature sensor the limit needs is unreadable, or the part is already at its limit.
    Soft: the GPU is already busy with another job (an Ollama model generating, a game, a training run).
    """
    hard: list[str] = []
    soft: list[str] = []
    cpu_t = cpu_temp(first.values)
    gpu_temps = gpu_values(first.values, "temp_c")
    if wants_cpu(mode):
        if cpu_t is None:
            hard.append("no CPU temperature sensor readable: the limit could not be enforced")
        elif cpu_t >= limits.cpu_c:
            hard.append(f"CPU is already {cpu_t:.0f} C (limit {limits.cpu_c:.0f} C)")
    if wants_gpu(mode):
        if not gpu_temps:
            hard.append("no GPU temperature readable (nvidia-smi): the limit could not be enforced")
        elif max(gpu_temps) >= limits.gpu_c:
            hard.append(f"GPU is already {max(gpu_temps):.0f} C (limit {limits.gpu_c:.0f} C)")
        util = gpu_values(first.values, "util_pct")
        if util and max(util) > GPU_BUSY_PCT:
            soft.append(f"GPU is busy with another job ({max(util):.0f} % load)")
    return Verdict(hard, soft)


def over_limit(sample: Sample, mode: Mode, limits: Limits) -> str | None:
    """Return the reason a reading stops the run (a limit hit, or the sensor gone), None when it may go on."""
    if wants_cpu(mode):
        temp = cpu_temp(sample.values)
        if temp is None:
            return "CPU temperature unreadable"
        if temp >= limits.cpu_c:
            return f"CPU {temp:.0f} C >= limit {limits.cpu_c:.0f} C"
    if wants_gpu(mode):
        temps = gpu_values(sample.values, "temp_c")
        if not temps:
            return "GPU temperature unreadable"
        if max(temps) >= limits.gpu_c:
            return f"GPU {max(temps):.0f} C >= limit {limits.gpu_c:.0f} C"
    return None
