import multiprocessing
import os
import time

import pytest
from machine_stress.engines import cpu
from machine_stress.engines.cpu import Lease, PythonCpuLoad, cpu_worker

LONG_S = 3600.0


@pytest.fixture
def cool_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep a worker that runs inside the test from renicing it, and from filling big buffers."""

    def keep(_step: int) -> int:
        return 0

    monkeypatch.setattr(os, "nice", keep)
    monkeypatch.setattr(cpu, "WORKER_MEM_MIB", 1)


@pytest.mark.usefixtures("cool_worker")
def test_a_worker_stops_when_its_parent_is_gone() -> None:
    never = multiprocessing.get_context("spawn").Event()
    gone = Lease(parent=-1, until=time.monotonic() + LONG_S)
    cpu_worker(never, 0, (), gone)  # returns: a worker that ignores its parent would hang here
    assert not never.is_set()


@pytest.mark.usefixtures("cool_worker")
def test_a_worker_stops_when_its_time_is_up() -> None:
    never = multiprocessing.get_context("spawn").Event()
    cpu_worker(never, 0, (), Lease(parent=os.getppid(), until=time.monotonic() + 0.05))
    assert not never.is_set()


def test_a_lease_holds_while_the_parent_lives_and_time_is_left() -> None:
    event = multiprocessing.get_context("spawn").Event()
    lease = Lease(parent=os.getppid(), until=time.monotonic() + LONG_S)
    assert not lease.over(event)
    event.set()
    assert lease.over(event)


def test_workers_outlive_the_planned_run() -> None:
    # Without slack they would end first, and the run would report "ended early".
    assert PythonCpuLoad(1, ("int",), 60).limit_s > 60
