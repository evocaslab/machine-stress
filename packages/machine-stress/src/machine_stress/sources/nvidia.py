"""NVIDIA GPUs through `nvidia-smi`: power, temperature, load, clocks and the throttle reasons."""

import shutil
import subprocess
from typing import Final

from machine_stress.model import Env, Sample

NVIDIA_QUERY: Final = (
    "index,name,power.draw,temperature.gpu,utilization.gpu,clocks.sm,clocks.mem,clocks_throttle_reasons.active"
)
COLUMNS: Final = 8
SUFFIXES: Final = ("power_w", "temp_c", "util_pct", "sm_mhz", "mem_mhz")
TIMEOUT_S: Final = 10
# NVML clocks-throttle reason bits that mean a slowdown (idle 0x1, application clocks 0x2 and sync boost 0x10 do not).
THROTTLE_BITS: Final[dict[int, str]] = {
    0x04: "sw_power_cap",
    0x08: "hw_slowdown",
    0x20: "sw_thermal",
    0x40: "hw_thermal",
    0x80: "hw_power_brake",
}
THROTTLE_MASK: Final = sum(THROTTLE_BITS)


def number(text: str) -> float | None:
    """Return the number in a CSV field, None for `[N/A]`, `[Not Supported]` or anything that is not one."""
    cleaned = text.strip().removesuffix("%").removesuffix("W").removesuffix("MHz").strip()
    try:
        return float(cleaned)
    except ValueError:
        return None


def throttle_names(mask: int) -> list[str]:
    """Return the names of the slowdown reasons set in an NVML clocks-throttle mask."""
    return [name for bit, name in THROTTLE_BITS.items() if mask & bit]


def parse_nvidia(text: str, sample: Sample) -> None:
    """Add the `nvidia-smi --query-gpu=NVIDIA_QUERY --format=csv,noheader,nounits` lines to SAMPLE."""
    found = False
    for line in text.splitlines():
        fields = [f.strip() for f in line.split(",")]
        if len(fields) < COLUMNS or not fields[0].isdigit():
            continue
        found = True
        prefix = f"gpu{fields[0]}"
        sample.text[f"{prefix}.name"] = fields[1]
        for suffix, raw in zip(SUFFIXES, fields[2:7], strict=True):
            value = number(raw)
            if value is None:
                sample.unavailable[f"{prefix}.{suffix}"] = f"nvidia-smi reports {raw or 'nothing'}"
            else:
                sample.values[f"{prefix}.{suffix}"] = value
        try:
            mask = int(fields[7], 16)
        except ValueError:
            sample.unavailable[f"{prefix}.throttle"] = f"nvidia-smi reports {fields[7] or 'nothing'}"
        else:
            sample.throttle[prefix] = mask & THROTTLE_MASK
    if not found:
        sample.unavailable["nvidia"] = "nvidia-smi printed no GPU"


def run_nvidia() -> str | None:
    """Return the nvidia-smi CSV, None when the tool is missing or fails."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        done = subprocess.run(  # noqa: S603 - a fixed command line, the executable resolved from PATH
            [exe, f"--query-gpu={NVIDIA_QUERY}", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def read_nvidia(env: Env, sample: Sample) -> None:
    """Add every NVIDIA GPU's readings to SAMPLE, or the reason there are none."""
    text = (env.nvidia or run_nvidia)()
    if text is None:
        sample.unavailable["nvidia"] = "nvidia-smi not found or failed"
    else:
        parse_nvidia(text, sample)
