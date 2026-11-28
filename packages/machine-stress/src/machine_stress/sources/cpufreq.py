"""The mean current CPU core frequency (a drop under load is the CPU throttle signal AMD lacks)."""

import statistics
from typing import Final

from machine_stress.model import Env, Sample
from machine_stress.sources.sysfs import read_int

KHZ_PER_MHZ: Final = 1000


def read_cpufreq(env: Env, sample: Sample) -> None:
    """Add the mean current core frequency (cpufreq scaling_cur_freq) to SAMPLE."""
    freqs: list[float] = []
    for file in env.cpufreq.glob("cpu[0-9]*/cpufreq/scaling_cur_freq"):
        try:
            raw = read_int(file)
        except OSError:
            continue
        if raw is not None:
            freqs.append(raw / KHZ_PER_MHZ)
    if freqs:
        sample.values["cpu.freq_mhz"] = statistics.fmean(freqs)
    else:
        sample.unavailable["cpu.freq_mhz"] = f"no cpufreq under {env.cpufreq}"
