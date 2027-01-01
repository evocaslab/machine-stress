"""The state directory and the JSON-lines files in it (samples.jsonl, runs.jsonl)."""

import os
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from machine_stress.model import Sample, unit_of
from machine_stress.schema import (
    RunRecord,
    SampleRecord,
    Source,
    SourceOk,
    SourceUnavailable,
    SummaryRow,
)
from machine_stress.sources.nvidia import throttle_names
from machine_stress.sources.power_supply import on_battery
from machine_stress.stats import Row

ROUND_DIGITS = 3
SECONDS_PER_DAY = 86400


@dataclass(frozen=True)
class StateDir:
    """`~/.local/state/machine-stress/` (or `$XDG_STATE_HOME/machine-stress/`, or the `--state-dir`)."""

    root: Path

    @property
    def samples(self) -> Path:
        """The samples.jsonl path."""
        return self.root / "samples.jsonl"

    @property
    def runs(self) -> Path:
        """The runs.jsonl path."""
        return self.root / "runs.jsonl"

    @property
    def lock(self) -> Path:
        """The lock file path."""
        return self.root / "run.lock"


def default_state_dir() -> Path:
    """Return the default state directory."""
    base = os.environ.get("XDG_STATE_HOME")
    return (Path(base) if base else Path.home() / ".local" / "state") / "machine-stress"


def machine_id() -> str:
    """Return the machine id written into every record: the hostname."""
    return socket.gethostname()


def iso_utc(epoch: float) -> str:
    """Return epoch seconds as a UTC ISO 8601 string with milliseconds and a `Z` suffix."""
    return datetime.fromtimestamp(epoch, UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def sample_record(sample: Sample, *, machine: str, run_id: str | None) -> SampleRecord:
    """Return the record of a reading; a missing source is `unavailable` with its reason, never 0."""
    sources: dict[str, Source] = {}
    for key, reason in sorted(sample.unavailable.items()):
        sources[key] = SourceUnavailable(reason=reason)
    for key, value in sorted(sample.values.items()):
        joules = sample.energy_j.get(key)
        sources[key] = SourceOk(
            value=round(value, ROUND_DIGITS),
            unit=unit_of(key),
            energy_j=None if joules is None else round(joules, ROUND_DIGITS),
        )
    return SampleRecord(
        machine=machine,
        at=iso_utc(sample.at),
        run_id=run_id,
        sources=sources,
        text=dict(sorted(sample.text.items())),
        throttle={gpu: throttle_names(mask) for gpu, mask in sorted(sample.throttle.items())},
        on_battery=on_battery(sample),
    )


def summary_rows(rows: Iterable[Row]) -> dict[str, SummaryRow]:
    """Return the statistics rows as the run record's summary."""
    return {
        r.key: SummaryRow(
            unit=r.unit,
            samples=r.n,
            minimum=round(r.low, ROUND_DIGITS),
            average=round(r.avg, ROUND_DIGITS),
            maximum=round(r.high, ROUND_DIGITS),
            energy_wh=None if r.energy_wh is None else round(r.energy_wh, ROUND_DIGITS),
            idle_average=None if r.idle_avg is None else round(r.idle_avg, ROUND_DIGITS),
        )
        for r in rows
    }


def append(path: Path, records: Iterable[SampleRecord | RunRecord]) -> int:
    """Append the records as JSON lines (one object per line), synced to disk; return how many were written.

    Synced because a stress test is what hangs or powers off a weak machine: what was measured must survive it.
    A line such a crash cut short is closed first, so the next record is not lost with it.
    """
    lines = [record.model_dump_json() + "\n" for record in records]
    if not lines:
        return 0
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        if handle.seek(0, os.SEEK_END):
            _ = handle.seek(-1, os.SEEK_END)
            if handle.read(1) != b"\n":
                _ = handle.write(b"\n")
        _ = handle.write("".join(lines).encode())
        handle.flush()
        os.fsync(handle.fileno())
    return len(lines)


def read_samples(path: Path, *, since: float | None = None) -> list[SampleRecord]:
    """Return the valid sample records of a file, at or after SINCE (epoch seconds); bad lines are skipped."""
    if not path.exists():
        return []
    found: list[SampleRecord] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = SampleRecord.model_validate_json(line)
        except ValidationError:
            continue
        if since is None or datetime.fromisoformat(record.at).timestamp() >= since:
            found.append(record)
    return found


def prune(path: Path, *, older_than: float) -> int:
    """Drop the sample lines before OLDER_THAN (epoch seconds); return how many were dropped. Unparsable lines stay."""
    if not path.exists():
        return 0
    kept: list[str] = []
    dropped = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            record = SampleRecord.model_validate_json(line)
        except ValidationError:
            kept.append(line)
            continue
        if datetime.fromisoformat(record.at).timestamp() < older_than:
            dropped += 1
        else:
            kept.append(line)
    if dropped:
        temp = path.with_suffix(".tmp")
        _ = temp.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
        _ = temp.replace(path)
    return dropped
