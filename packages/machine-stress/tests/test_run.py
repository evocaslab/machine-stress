"""What a run leaves on disk, and a GPU load that generates nothing. Fakes only: nothing is loaded."""

import io
import json
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from machine_stress import run, store
from machine_stress.engines import gpu
from machine_stress.model import Sample
from machine_stress.safety import Limits

if TYPE_CHECKING:
    from collections.abc import Iterator

COOL = {"hwmon.k10temp.Tctl_c": 40.0}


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
