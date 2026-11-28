"""CPU package energy from the RAPL counters under /sys/class/powercap (root-only on current kernels)."""

from collections import Counter
from typing import Final

from machine_stress.model import Env, Sample
from machine_stress.sources.sysfs import read_int, read_text, reason

RAPL_HELP: Final = """\
RAPL (the CPU package energy counter) is root-only: since 2020 the kernel hides energy_uj from normal users because
the counter leaks data (Platypus, CVE-2020-8694). Reading it as your user needs a one-time root step. Giving a group
read access re-opens that side channel to the group's members: fine on a single-user desktop, not on a shared host.

Run once, as the user that runs machine-stress:

  sudo groupadd -r machine-stress
  sudo usermod -aG machine-stress "$USER"
  sudo tee /etc/udev/rules.d/90-machine-stress-rapl.rules <<'EOF'
  ACTION=="add|change", SUBSYSTEM=="powercap", KERNEL=="intel-rapl:*", \\
    RUN+="/bin/sh -c 'chgrp machine-stress /sys%p/energy_uj && chmod 0440 /sys%p/energy_uj'"
  EOF
  sudo udevadm control --reload
  sudo udevadm trigger --subsystem-match=powercap --action=add

Log out and in again (the group applies to new logins), then check: `machine-stress sample` shows
rapl.package-0.power_w. Undo: delete the rule file, run `sudo udevadm control --reload`, reboot.
Without it the sampler still reports the NVIDIA GPU power and the temperatures; CPU power stays `unavailable`.
"""


def read_rapl(env: Env, sample: Sample) -> None:
    """Add the RAPL energy counters under /sys/class/powercap to SAMPLE (counters; watts come from two reads)."""
    dirs = sorted(env.powercap.glob("intel-rapl:*/"))  # the domains; plain `intel-rapl` is the control type
    if not dirs:
        sample.unavailable["rapl"] = f"no RAPL domain under {env.powercap}"
        return
    seen: Counter[str] = Counter()
    for domain in dirs:
        name = read_text(domain / "name") or domain.name
        seen[name] += 1
        key = f"rapl.{name}" if seen[name] == 1 else f"rapl.{name}.{domain.name}"
        energy = domain / "energy_uj"
        try:
            value = read_int(energy)
            top = read_int(domain / "max_energy_range_uj")
        except OSError as error:
            hint = " (`machine-stress rapl-help` shows the one-time fix)" if isinstance(error, PermissionError) else ""
            sample.unavailable[f"{key}.power_w"] = reason(error, energy) + hint
            continue
        if value is None:
            sample.unavailable[f"{key}.power_w"] = f"no energy_uj in {domain}"
            continue
        sample.counters[f"{key}.power_w"] = (value, top)
