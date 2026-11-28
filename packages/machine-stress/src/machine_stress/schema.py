"""The JSON-lines records: the public contract other tools read (documented in the README, tested)."""

from typing import Annotated, ClassVar, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

SCHEMA_VERSION: Final = 1


class SourceOk(BaseModel):
    """A source that gave a number. `energy_j` is the exact joules of a counter source over the interval."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    status: Literal["ok"] = "ok"
    value: float
    unit: str
    energy_j: float | None = None


class SourceUnavailable(BaseModel):
    """A source that could not be read, with the reason. Never a zero."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    status: Literal["unavailable"] = "unavailable"
    reason: str


Source = Annotated[SourceOk | SourceUnavailable, Field(discriminator="status")]


class SampleRecord(BaseModel):
    """One line of samples.jsonl: every source at one moment."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = SCHEMA_VERSION
    machine: str
    at: str  # UTC ISO 8601, e.g. 2026-11-18T12:00:00.123Z
    run_id: str | None  # the stress run that took it, null for `record`
    sources: dict[str, Source]
    text: dict[str, str]
    throttle: dict[str, list[str]]  # per GPU: the NVML slowdown reasons active
    on_battery: bool | None


class SummaryRow(BaseModel):
    """The statistics of one source over a run."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    unit: str
    samples: int
    minimum: float
    average: float
    maximum: float
    energy_wh: float | None
    idle_average: float | None


class RunRecord(BaseModel):
    """One line of runs.jsonl: a finished stress run and its summary."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[1] = SCHEMA_VERSION
    machine: str
    run_id: str
    started: str  # UTC ISO 8601
    seconds: float
    mode: Literal["cpu", "gpu", "all"]
    threads: int
    backend: str
    stopped_by: str
    exit_code: int
    cpu_limit_c: float
    gpu_limit_c: float
    summary: dict[str, SummaryRow]
    throttle_events: dict[str, int]
    unavailable: dict[str, str]
