"""Battery and mains adapters under /sys/class/power_supply."""

from machine_stress.model import Env, Sample
from machine_stress.sources.sysfs import read_int, read_text, reason

MICRO = 1e6


def read_power_supply(env: Env, sample: Sample) -> None:
    """Add battery capacity, status and power, and the mains adapters' online flags to SAMPLE."""
    devices = sorted(env.power_supply.glob("*/"))
    if not devices:
        sample.unavailable["power_supply"] = f"no device under {env.power_supply} (a desktop without battery or UPS)"
        return
    for device in devices:
        kind = read_text(device / "type")
        try:
            if kind == "Battery":
                capacity, power = read_int(device / "capacity"), read_int(device / "power_now")
                status = read_text(device / "status")
                if capacity is not None:
                    sample.values["battery.capacity_pct"] = float(capacity)
                if power is not None:
                    sample.values["battery.power_w"] = power / MICRO
                if status is not None:
                    sample.text["battery.status"] = status
            elif kind == "Mains":
                online = read_int(device / "online")
                if online is not None:
                    sample.values[f"ac.{device.name}.online_flag"] = float(online)
        except OSError as error:
            sample.unavailable[f"power_supply.{device.name}"] = reason(error, device)


def on_battery(sample: Sample) -> bool | None:
    """Return True when running on the battery, False on mains, None when no power_supply device says."""
    if sample.text.get("battery.status") == "Discharging":
        return True
    flags = [v for k, v in sample.values.items() if k.startswith("ac.")]
    if flags:
        return not any(flags)
    return None if "battery.status" not in sample.text else False
