"""Readable output: a reading, a status line, the statistics table and the final run report."""

from collections.abc import Sequence
from datetime import UTC, datetime

from machine_stress.model import Sample, unit_of
from machine_stress.sources.nvidia import throttle_names
from machine_stress.sources.power_supply import on_battery
from machine_stress.stats import Accumulator, Row, cpu_power, cpu_temp, gpu_values

QUIET_CHIPS = ("spd5118", "iwlwifi")  # sensors the table leaves out (RAM SPD hub, wifi): no news under load
KEY_WIDTH = 44


def render(sample: Sample) -> str:
    """Return the readable form of a reading: the values, then what is unavailable and why."""
    lines = [f"{k:<{KEY_WIDTH}} {v:>9.2f} {unit_of(k)}".rstrip() for k, v in sorted(sample.values.items())]
    lines += [f"{k:<{KEY_WIDTH}} {v}" for k, v in sorted(sample.text.items())]
    for gpu, mask in sorted(sample.throttle.items()):
        lines.append(f"{gpu + '.throttle':<{KEY_WIDTH}} {','.join(throttle_names(mask)) or 'none'}")
    battery = on_battery(sample)
    lines.append(f"{'power.on_battery':<{KEY_WIDTH}} {'unknown' if battery is None else ('yes' if battery else 'no')}")
    lines += [f"{k:<{KEY_WIDTH}} unavailable: {v}" for k, v in sorted(sample.unavailable.items())]
    return "\n".join(lines)


def _fmt(value: float | None, unit: str) -> str:
    return f"{value:.0f}{unit}" if value is not None else "n/a"


def short(sample: Sample) -> str:
    """Return one status line: CPU and GPU watts, temperatures, GPU load and clock."""
    cpu = cpu_power(sample.values)
    gpu_w, gpu_t = gpu_values(sample.values, "power_w"), gpu_values(sample.values, "temp_c")
    util, clock = gpu_values(sample.values, "util_pct"), gpu_values(sample.values, "sm_mhz")
    clock_time = datetime.fromtimestamp(sample.at, UTC).astimezone().strftime("%H:%M:%S")
    return (
        f"{clock_time}  "
        f"cpu {_fmt(cpu[1] if cpu else None, 'W')} {_fmt(cpu_temp(sample.values), 'C')}  "
        f"gpu {_fmt(sum(gpu_w) if gpu_w else None, 'W')} {_fmt(max(gpu_t) if gpu_t else None, 'C')} "
        f"{_fmt(max(util) if util else None, '%')} {_fmt(max(clock) if clock else None, 'MHz')}"
    )


def format_rows(rows: Sequence[Row], *, with_idle: bool = False) -> str:
    """Return the statistics table: key, unit, min, avg, max, energy Wh (and the idle average)."""
    head = ["source", "unit", "min", "avg", "max", "Wh", *(["idle avg"] if with_idle else [])]
    body = [
        [
            r.key,
            r.unit,
            f"{r.low:.1f}",
            f"{r.avg:.1f}",
            f"{r.high:.1f}",
            "" if r.energy_wh is None else f"{r.energy_wh:.3f}",
            *([] if not with_idle else ["" if r.idle_avg is None else f"{r.idle_avg:.1f}"]),
        ]
        for r in rows
    ]
    widths = [max(len(line[i]) for line in [head, *body]) for i in range(len(head))]
    return "\n".join(
        "  ".join(cell.ljust(widths[i]) if i == 0 else cell.rjust(widths[i]) for i, cell in enumerate(line)).rstrip()
        for line in [head, *body]
    )


def visible(rows: list[Row]) -> list[Row]:
    """Return the rows worth a line: leave out the sensors of QUIET_CHIPS."""
    return [r for r in rows if not any(f".{chip}" in r.key for chip in QUIET_CHIPS)]


def report(mode: str, seconds: float, stopped_by: str, idle: Accumulator, busy: Accumulator) -> str:
    """Return the final text: the table, throttle events, the energy sum, why it stopped and what is missing."""
    rows = busy.rows(idle if idle.series else None)
    lines = [
        f"stress {mode}: {seconds:.0f} s, stopped by: {stopped_by}",
        format_rows(visible(rows), with_idle=bool(idle.series)),
    ]
    events = ", ".join(f"{k} x{v}" for k, v in sorted(busy.events.items())) or "none"
    throttled = ", ".join(f"{g} {n} readings" for g, n in sorted(busy.throttled.items())) or "none"
    lines.append(f"throttle events (GPU, NVML reasons): {events}; readings throttled: {throttled}")
    energy = [r.energy_wh for r in rows if r.energy_wh is not None and r.key.startswith(("gpu", "rapl.package"))]
    energy_text = f"{sum(energy):.3f} Wh (not the wall power)" if energy else "unavailable (no power readings)"
    lines.append(f"energy of the CPU package and GPU board: {energy_text}")
    lines.extend(f"unavailable: {key}: {why}" for key, why in busy.missing().items())
    return "\n".join(lines)
