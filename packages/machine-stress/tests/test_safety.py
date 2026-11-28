from pathlib import Path

import pytest
from machine_stress import lock
from machine_stress.cli import app
from machine_stress.model import Sample
from machine_stress.safety import Limits, assess, over_limit
from typer.testing import CliRunner

LIMITS = Limits(cpu_c=90.0, gpu_c=85.0)


def sample(*, cpu: float | None = 50.0, gpu: float | None = 50.0, util: float = 0.0) -> Sample:
    out = Sample(at=0.0, mono=0.0)
    if cpu is not None:
        out.values["hwmon.k10temp.Tctl_c"] = cpu
    if gpu is not None:
        out.values["gpu0.temp_c"] = gpu
        out.values["gpu0.util_pct"] = util
    return out


def test_cool_idle_machine_is_allowed() -> None:
    verdict = assess(sample(), "all", LIMITS)
    assert verdict.refusals(force=False) == []


def test_cpu_at_limit_is_a_hard_refusal_even_with_force() -> None:
    verdict = assess(sample(cpu=91.0), "cpu", LIMITS)
    assert verdict.refusals(force=True) == ["CPU is already 91 C (limit 90 C)"]


def test_gpu_at_limit_only_matters_for_gpu_modes() -> None:
    hot = sample(gpu=86.0)
    assert assess(hot, "cpu", LIMITS).refusals(force=False) == []
    assert assess(hot, "gpu", LIMITS).refusals(force=True)


def test_unreadable_sensor_is_refused_because_the_limit_could_not_be_enforced() -> None:
    assert "no CPU temperature" in assess(sample(cpu=None), "cpu", LIMITS).hard[0]
    assert "no GPU temperature" in assess(sample(gpu=None), "gpu", LIMITS).hard[0]
    assert assess(sample(gpu=None), "cpu", LIMITS).hard == []


def test_busy_gpu_is_refused_unless_forced() -> None:
    verdict = assess(sample(util=80.0), "gpu", LIMITS)
    assert verdict.refusals(force=False) == ["GPU is busy with another job (80 % load)"]
    assert verdict.refusals(force=True) == []


def test_over_limit_while_running() -> None:
    assert over_limit(sample(), "all", LIMITS) is None
    assert over_limit(sample(cpu=90.0), "cpu", LIMITS) == "CPU 90 C >= limit 90 C"
    assert over_limit(sample(gpu=85.0), "gpu", LIMITS) == "GPU 85 C >= limit 85 C"
    assert over_limit(sample(cpu=None), "cpu", LIMITS) == "CPU temperature unreadable"
    assert over_limit(sample(gpu=None), "gpu", LIMITS) == "GPU temperature unreadable"


def test_lock_second_holder_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "run.lock"
    with lock.acquire(path):
        assert lock.is_held(path)
        with pytest.raises(lock.LockHeldError, match="another run holds"), lock.acquire(path):
            pass
    assert not lock.is_held(path)
    with lock.acquire(path):
        pass


def test_run_refused_when_the_lock_is_held(tmp_path: Path) -> None:
    with lock.acquire(tmp_path / "run.lock"):
        result = CliRunner().invoke(app, ["--state-dir", str(tmp_path), "cpu", "--seconds", "3"])
    assert result.exit_code == 2
    assert "another run holds" in result.output
    assert not (tmp_path / "runs.jsonl").exists()
