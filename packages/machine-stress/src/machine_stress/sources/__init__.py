"""One reader per sensor family; each adds its values, or the reason it has none, to a Sample."""

from collections.abc import Callable
from typing import Final

from machine_stress.model import Env, Sample
from machine_stress.sources.cpufreq import read_cpufreq
from machine_stress.sources.hwmon import read_hwmon
from machine_stress.sources.nvidia import read_nvidia
from machine_stress.sources.power_supply import read_power_supply
from machine_stress.sources.rapl import read_rapl

READERS: Final[tuple[Callable[[Env, Sample], None], ...]] = (
    read_nvidia,
    read_rapl,
    read_hwmon,
    read_cpufreq,
    read_power_supply,
)


def read_all(env: Env, sample: Sample) -> None:
    """Run every reader on SAMPLE."""
    for reader in READERS:
        reader(env, sample)
