"""What a run leaves on disk, and a GPU load that generates nothing. Fakes only: nothing is loaded."""

import io
import json
import os
import signal
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from machine_stress import run, store
from machine_stress.engines import gpu
from machine_stress.model import Sample
from machine_stress.safety import Limits, Mode
from machine_stress.schema import RunRecord

if TYPE_CHECKING:
    from collections.abc import Iterator

COOL = {"hwmon.k10temp.Tctl_c": 40.0}
COOL_ALL = {"hwmon.k10temp.Tctl_c": 40.0, "gpu0.temp_c": 40.0, "gpu0.util_pct": 0.0}


class MachineDiedError(Exception):
    """Stands for a hard crash in the middle of a run."""


def _no_sleep(_seconds: float) -> None:
    pass


class DyingSampler:
    """Gives GOOD readings, then fails as a machine that goes down does."""

    def __init__(self, good: int) -> None:
        self.left: Iterator[int] = iter(range(good))

    def sample(self) -> Sample:
        if next(self.left, None) is None:
            raise MachineDiedError
        return Sample(at=1.0, mono=1.0, values=dict(COOL))


def test_readings_taken_before_a_crash_are_on_disk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("time.sleep", _no_sleep)
    # one warm-up and one preflight reading, three idle ones, then two under load
    monkeypatch.setattr(run, "Sampler", lambda: DyingSampler(good=7))
    common = run.Common(Limits(), force=False, state=store.StateDir(tmp_path))

    with pytest.raises(MachineDiedError):
        _ = run.execute(run.RunPlan("cpu", 60, 1, "python", [], []), common)

    lines = common.state.samples.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0])["run_id"] == json.loads(lines[1])["run_id"]


def test_append_does_not_join_a_line_cut_short(tmp_path: Path) -> None:
    path = tmp_path / "samples.jsonl"
    _ = path.write_text('{"cut', encoding="utf-8")
    record = store.sample_record(Sample(at=1.0, mono=1.0, values=dict(COOL)), machine="m", run_id=None)

    _ = store.append(path, [record])

    assert len(store.read_samples(path)) == 1


class NoSuchModel:
    """An Ollama that answers 404, as it does for a model it does not have."""

    def __init__(self, *_args: object, **_kwargs: object) -> None:
        self.status: int = 404
        self.reason: str = "Not Found"

    def request(self, *_args: object) -> None:
        pass

    def getresponse(self) -> "NoSuchModel":
        return self

    def read(self, _size: int = -1) -> bytes:
        return b'{"error":"model not found"}'

    def readline(self) -> bytes:
        return io.BytesIO(self.read()).readline()

    def close(self) -> None:
        pass


def test_a_refused_generation_ends_the_load(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("http.client.HTTPConnection", NoSuchModel)
    load = gpu.OllamaLoad("nosuch")

    load.start()
    load.thread.join(2)
    alive = load.alive()
    load.stop()

    assert not alive
    assert load.error is not None
    assert "model not found" in load.error


class SpyLoad:
    """Fake load that records start and stop calls and can report itself dead."""

    def __init__(self, name: str = "cpu", *, alive_ticks: int | None = None, error: str | None = None) -> None:
        self.name: str = name
        self.error: str | None = error
        self.started: int = 0
        self.stopped: int = 0
        self._alive_ticks: int | None = alive_ticks

    def start(self) -> None:
        self.started += 1

    def alive(self) -> bool:
        if self._alive_ticks is None:
            return True
        if self._alive_ticks > 0:
            self._alive_ticks -= 1
            return True
        return False

    def stop(self) -> None:
        self.stopped += 1


class ScriptedSampler:
    """Returns scripted samples or calls a hook on a step."""

    def __init__(self, steps: list[Sample | Callable[[], Sample]]) -> None:
        self._steps: Iterator[Sample | Callable[[], Sample]] = iter(steps)

    def sample(self) -> Sample:
        step = next(self._steps)
        return step if isinstance(step, Sample) else step()


def _sample(values: dict[str, float], at: float = 1_700_000_000.0) -> Sample:
    return Sample(at=at, mono=at, values=dict(values))


def _read_runs(state: store.StateDir) -> list[RunRecord]:
    return [RunRecord.model_validate_json(line) for line in state.runs.read_text(encoding="utf-8").splitlines()]


def test_run_stops_all_loads_and_records_exit_3_on_over_limit_or_dead_load(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("time.sleep", _no_sleep)

    hot_steps: list[Sample | Callable[[], Sample]] = [_sample(COOL_ALL, 1_700_000_000.0 + i) for i in range(6)]
    hot_steps.append(_sample({**COOL_ALL, "hwmon.k10temp.Tctl_c": 91.0}, 1_700_000_006.0))
    monkeypatch.setattr(run, "Sampler", lambda: ScriptedSampler(hot_steps))
    cpu_load, gpu_load = SpyLoad("cpu"), SpyLoad("gpu")
    hot_common = run.Common(Limits(), force=False, state=store.StateDir(tmp_path / "hot"))

    code = run.execute(run.RunPlan("all", 60, 1, "python", [cpu_load, gpu_load], []), hot_common)

    assert code == run.EXIT_STOPPED
    assert (cpu_load.started, gpu_load.started) == (1, 1)
    assert (cpu_load.stopped, gpu_load.stopped) == (1, 1)
    hot_records = _read_runs(hot_common.state)
    assert len(hot_records) == 1
    assert hot_records[0].exit_code == run.EXIT_STOPPED
    assert hot_records[0].stopped_by == "CPU 91 C >= limit 90 C"

    _ = capsys.readouterr()
    dead_steps: list[Sample | Callable[[], Sample]] = [_sample(COOL_ALL, 1_700_000_000.0 + i) for i in range(7)]
    monkeypatch.setattr(run, "Sampler", lambda: ScriptedSampler(dead_steps))
    alive_load = SpyLoad("cpu")
    dying_load = SpyLoad("gpu", alive_ticks=1, error="ollama crashed")
    dead_common = run.Common(Limits(), force=False, state=store.StateDir(tmp_path / "dead"))

    code = run.execute(run.RunPlan("all", 60, 1, "ollama", [alive_load, dying_load], []), dead_common)

    assert code == run.EXIT_STOPPED
    assert (alive_load.stopped, dying_load.stopped) == (1, 1)
    assert "ollama crashed" in capsys.readouterr().err
    dead_records = _read_runs(dead_common.state)
    assert len(dead_records) == 1
    assert dead_records[0].exit_code == run.EXIT_STOPPED
    assert dead_records[0].stopped_by == "gpu load ended early"


@pytest.mark.parametrize("trigger", ["keyboard", "sigterm"])
def test_run_interrupt_stops_loads_and_records_partial_run(
    trigger: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("time.sleep", _no_sleep)

    def interrupt() -> Sample:
        if trigger == "keyboard":
            raise KeyboardInterrupt
        os.kill(os.getpid(), signal.SIGTERM)
        return _sample(COOL_ALL, 1_700_000_006.0)

    steps: list[Sample | Callable[[], Sample]] = [_sample(COOL_ALL, 1_700_000_000.0 + i) for i in range(6)]
    steps.append(interrupt)
    monkeypatch.setattr(run, "Sampler", lambda: ScriptedSampler(steps))
    cpu_load, gpu_load = SpyLoad("cpu"), SpyLoad("gpu")
    common = run.Common(Limits(), force=False, state=store.StateDir(tmp_path))

    prev_term = signal.getsignal(signal.SIGTERM)
    try:
        code = run.execute(run.RunPlan("all", 60, 1, "python", [cpu_load, gpu_load], []), common)
    finally:
        if prev_term is not None:
            _ = signal.signal(signal.SIGTERM, prev_term)

    assert code == run.EXIT_INTERRUPTED
    assert (cpu_load.started, gpu_load.started) == (1, 1)
    assert (cpu_load.stopped, gpu_load.stopped) == (1, 1)
    records = _read_runs(common.state)
    assert len(records) == 1
    assert records[0].exit_code == run.EXIT_INTERRUPTED
    assert records[0].stopped_by == "interrupted"


@pytest.mark.parametrize(
    ("mode", "values"),
    [
        ("cpu", {"hwmon.k10temp.Tctl_c": 95.0}),
        ("gpu", {"gpu0.temp_c": 90.0, "gpu0.util_pct": 0.0}),
        ("gpu", {"gpu0.temp_c": 50.0, "gpu0.util_pct": 80.0}),
    ],
)
def test_execute_refuses_hot_or_busy_machine_without_starting_loads(
    mode: Mode,
    values: dict[str, float],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("time.sleep", _no_sleep)
    steps: list[Sample | Callable[[], Sample]] = [_sample(values, 1_700_000_000.0 + i) for i in range(2)]
    monkeypatch.setattr(run, "Sampler", lambda: ScriptedSampler(steps))
    load = SpyLoad(mode)
    common = run.Common(Limits(), force=False, state=store.StateDir(tmp_path))

    code = run.execute(run.RunPlan(mode, 60, 1, "python", [load], []), common)

    assert code == run.EXIT_REFUSED
    assert "refused:" in capsys.readouterr().err
    assert load.started == 0
    assert load.stopped == 0
    assert not common.state.samples.exists()
    assert not common.state.runs.exists()
