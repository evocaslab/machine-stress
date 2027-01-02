"""hwmon chips: temperatures, power and energy counters, keyed by chip and label."""

import re
from collections import Counter
from pathlib import Path
from typing import Final

from machine_stress.model import Env, Sample
from machine_stress.sources.sysfs import read_int, read_text, reason

NO_SENSOR_MC: Final = -40000  # millidegrees: what an unconnected board sensor reports (asusec Water_In/Out)
MILLI: Final = 1000
MICRO: Final = 1e6
KINDS: Final = (("temp", "c"), ("power", "w"), ("energy", "w"))


def _read_one(chip: Path, kind: str, chip_key: str, unit: str, sample: Sample) -> None:
    """Add the sensors of one KIND (temp, power, energy) of a chip to SAMPLE."""
    for file in sorted(chip.glob(f"{kind}*_*")):
        match = re.fullmatch(rf"{kind}(\d+)_(input|average)", file.name)
        if match is None:
            continue
        index, which = match.group(1), match.group(2)
        if kind == "power" and which == "input" and (chip / f"power{index}_average").exists():
            continue  # the average is the steadier of the two
        label = read_text(chip / f"{kind}{index}_label") or f"{kind}{index}"
        key = f"hwmon.{chip_key}.{re.sub(r'\W+', '_', label)}_{unit}"
        try:
            raw = read_int(file)
        except ZeroDivisionError as error:
            sample.unavailable[key] = reason(OSError(str(error)), file)
            continue
        if raw is None or (kind == "temp" and raw <= NO_SENSOR_MC):
            continue
        if kind == "temp":
            sample.values[key] = raw / MILLI
        elif kind == "power":
            sample.values[key] = raw / MICRO
        else:
            sample.counters[key] = (raw, None)  # energy_input is in microjoules, no wrap range published


def read_hwmon(env: Env, sample: Sample) -> None:
    """Add every hwmon chip's temperatures, power and energy counters to SAMPLE, keyed by chip and label."""
    chips = sorted(env.hwmon.glob("hwmon*/"))
    if not chips:
        sample.unavailable["hwmon"] = f"no chip under {env.hwmon}"
        return
    used: Counter[str] = Counter()
    for chip in chips:
        name = read_text(chip / "name") or chip.name
        used[name] += 1
        chip_key = name if used[name] == 1 else f"{name}{used[name]}"
        for kind, unit in KINDS:
            _read_one(chip, kind, chip_key, unit, sample)
