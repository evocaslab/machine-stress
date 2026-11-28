"""Summaries of readings: the CPU power and temperature, and min, average, max and energy over a run."""

import statistics
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Self

from machine_stress.model import Sample, unit_of
from machine_stress.sampler import WARMUP
from machine_stress.sources.nvidia import THROTTLE_BITS

CPU_CHIPS = ("k10temp", "coretemp", "zenpower", "x86_pkg_temp", "cpu_thermal")
SECONDS_PER_HOUR = 3600
MIN_POINTS = 2
PACKAGE_TAGS = ("tctl", "package")


def cpu_power(values: dict[str, float]) -> tuple[str, float] | None:
    """Return (key, watts) of the CPU package power: RAPL package, else a hwmon chip that is not a GPU and says package.

    amdgpu's PPT is the iGPU's own power (12 W while the package drew far more), so it is never used as the CPU's.
    """
    rapl = sorted(k for k in values if k.startswith("rapl.package") and k.endswith("_w"))
    if rapl:
        return rapl[0], values[rapl[0]]
    for key in sorted(values):
        if key.startswith("hwmon.") and key.endswith("_w") and "package" in key.lower() and "amdgpu" not in key:
            return key, values[key]
    return None


def cpu_temp(values: dict[str, float]) -> float | None:
    """Return the CPU temperature: the package sensor (Tctl, Package id) if any, else the hottest chip sensor.

    A per-CCD or per-core sensor spikes past the package value within a second of a full load (95 C against a Tctl of
    80 C was measured on a Ryzen), so using it would stop every run at once.
    """
    chip = {
        k: v for k, v in values.items() if k.startswith("hwmon.") and k.endswith("_c") and k.split(".")[1] in CPU_CHIPS
    }
    package = [v for k, v in chip.items() if any(tag in k.lower() for tag in PACKAGE_TAGS)]
    temps = package or list(chip.values())
    return max(temps) if temps else None


def gpu_values(values: dict[str, float], suffix: str) -> list[float]:
    """Return the readings of every NVIDIA GPU for a suffix such as `temp_c`."""
    return [v for k, v in values.items() if k.startswith("gpu") and k.endswith(f".{suffix}")]


@dataclass
class Row:
    """The statistics of one key over a run."""

    key: str
    unit: str
    n: int
    low: float
    avg: float
    high: float
    energy_wh: float | None = None
    idle_avg: float | None = None


class Accumulator:
    """Folds samples into min, average, max and energy per key, and counts GPU throttle events."""

    def __init__(self) -> None:
        self.series: dict[str, list[float]] = {}
        self.energy_j: defaultdict[str, float] = defaultdict(float)
        self.last: dict[str, tuple[float, float]] = {}
        self.events: Counter[str] = Counter()  # throttle episodes per reason (a rising edge each)
        self.throttled: Counter[str] = Counter()  # readings with a reason set, per GPU
        self.throttle_now: dict[str, int] = {}
        self.unavailable: dict[str, str] = {}

    def add(self, sample: Sample) -> None:
        """Fold one reading in: the exact joules of a counter, else a trapezoid over the watts."""
        for key, value in sample.values.items():
            self.series.setdefault(key, []).append(value)
            if key.endswith("_w"):
                if key in sample.energy_j:
                    self.energy_j[key] += sample.energy_j[key]
                elif key in self.last:
                    then, before = self.last[key]
                    self.energy_j[key] += (sample.mono - then) * (value + before) / 2
                self.last[key] = (sample.mono, value)
        for gpu, mask in sample.throttle.items():
            if mask:
                self.throttled[gpu] += 1
            for bit, name in THROTTLE_BITS.items():
                if mask & bit and not self.throttle_now.get(gpu, 0) & bit:
                    self.events[f"{gpu}:{name}"] += 1
            self.throttle_now[gpu] = mask
        self.unavailable.update(sample.unavailable)

    def rows(self, idle: Self | None = None) -> list[Row]:
        """Return one Row per key seen, sorted by key; IDLE is the baseline measured before the load."""
        rows: list[Row] = []
        for key in sorted(self.series):
            data = self.series[key]
            energy = self.energy_j[key] / SECONDS_PER_HOUR if key.endswith("_w") and key in self.energy_j else None
            base = idle.series.get(key) if idle else None
            rows.append(
                Row(
                    key=key,
                    unit=unit_of(key),
                    n=len(data),
                    low=min(data),
                    avg=statistics.fmean(data),
                    high=max(data),
                    energy_wh=energy,
                    idle_avg=statistics.fmean(base) if base else None,
                ),
            )
        return rows

    def missing(self) -> dict[str, str]:
        """Return the sources that never gave a value, with the reason (a key that did read is not listed)."""
        return {k: v for k, v in sorted(self.unavailable.items()) if k not in self.series and v != WARMUP}


def integrate_wh(points: Iterable[tuple[float, float]], max_gap_s: float) -> float:
    """Return watt-hours over (epoch seconds, watts) points: a trapezoid, a gap over MAX_GAP_S counts as no data."""
    total = 0.0
    prev: tuple[float, float] | None = None
    for at, watt in sorted(points):
        if prev is not None and 0 < at - prev[0] <= max_gap_s:
            total += (at - prev[0]) * (watt + prev[1]) / 2
        prev = (at, watt)
    return total / SECONDS_PER_HOUR
