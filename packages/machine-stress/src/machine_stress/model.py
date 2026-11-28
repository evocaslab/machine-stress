"""The reading of every source (`Sample`) and where the sources live (`Env`, injectable for tests)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final

UNITS: Final = {"w": "W", "c": "C", "pct": "%", "mhz": "MHz"}


@dataclass(frozen=True)
class Env:
    """Where the sources live: injectable, so tests read canned directories and text."""

    powercap: Path = Path("/sys/class/powercap")
    hwmon: Path = Path("/sys/class/hwmon")
    power_supply: Path = Path("/sys/class/power_supply")
    cpufreq: Path = Path("/sys/devices/system/cpu")
    nvidia: Callable[[], str | None] | None = None  # the nvidia-smi CSV; None runs the real tool


@dataclass
class Sample:
    """One reading of every source: numbers, the reasons the rest is missing, and the energy since the last one."""

    at: float  # epoch seconds
    mono: float  # monotonic seconds, for deltas
    values: dict[str, float] = field(default_factory=dict[str, float])
    unavailable: dict[str, str] = field(default_factory=dict[str, str])
    text: dict[str, str] = field(default_factory=dict[str, str])
    throttle: dict[str, int] = field(default_factory=dict[str, int])  # per GPU: the NVML reason bits that slow it
    energy_j: dict[str, float] = field(default_factory=dict[str, float])  # per power key, from a counter delta
    counters: dict[str, tuple[int, int | None]] = field(default_factory=dict[str, tuple[int, int | None]])


def unit_of(key: str) -> str:
    """Return the unit a key name ends in (`..._w` is W), empty for a flag."""
    return UNITS.get(key.rsplit("_", 1)[-1], "")
