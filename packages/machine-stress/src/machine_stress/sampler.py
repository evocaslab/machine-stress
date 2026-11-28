"""The sampler: reads every source; counter sources need the previous reading to give watts and joules."""

import time
from typing import Final, final

from machine_stress.counters import MICRO, counter_delta, watts
from machine_stress.model import Env, Sample
from machine_stress.sources import read_all

WARMUP: Final = "needs a second reading"


@final
class Sampler:
    """Reads every source; the counter sources need the previous reading to give watts and joules."""

    def __init__(self, env: Env | None = None) -> None:
        self.env = env or Env()
        self.prev: Sample | None = None

    def sample(self) -> Sample:
        """Return one reading, with watts and joules for the counters when a previous reading exists."""
        out = Sample(at=time.time(), mono=time.monotonic())
        read_all(self.env, out)
        self._derive(out)
        self.prev = out
        return out

    def _derive(self, out: Sample) -> None:
        prev = self.prev
        for key, (cur, top) in out.counters.items():
            before = prev.counters.get(key) if prev else None
            if prev is None or before is None:
                out.unavailable[key] = WARMUP
                continue
            delta = counter_delta(before[0], cur, top)
            watt = watts(delta, out.mono - prev.mono) if delta is not None else None
            if delta is None or watt is None:
                out.unavailable[key] = "counter reset between two readings"
                continue
            out.values[key] = watt
            out.energy_j[key] = delta / MICRO
