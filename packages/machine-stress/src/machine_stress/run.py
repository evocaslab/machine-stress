"""One stress run: lock, preflight, baseline, load, watch the limits, stop, report, record."""

import signal
import time
import uuid
from dataclasses import dataclass
from types import FrameType

import typer

from machine_stress import lock, store
from machine_stress.engines.base import Load
from machine_stress.model import Sample
from machine_stress.report import report, short
from machine_stress.safety import Limits, Mode, assess, over_limit
from machine_stress.sampler import Sampler
from machine_stress.schema import RunRecord
from machine_stress.stats import Accumulator, Row

EXIT_OK = 0
EXIT_REFUSED = 2
EXIT_STOPPED = 3
EXIT_INTERRUPTED = 130
PROGRESS_EVERY_S = 5
BASELINE_S = 3  # idle seconds measured before the load, for the "idle avg" column


@dataclass(frozen=True)
class Common:
    """The options every command shares (given before the command: `machine-stress --force gpu`)."""

    limits: Limits
    force: bool
    state: store.StateDir


@dataclass(frozen=True)
class RunPlan:
    """What to run: the mode, the loads built for it and the facts that go into the run record."""

    mode: Mode
    seconds: int
    threads: int
    backend: str
    loads: list[Load]
    notes: list[str]


@dataclass
class Outcome:
    """How a run ended, with the readings it took."""

    stopped_by: str
    exit_code: int
    seconds: float
    idle: Accumulator
    busy: Accumulator
    kept: list[Sample]


class StopRequestedError(Exception):
    """Raised by the SIGTERM handler so the run stops like a Ctrl-C."""


def _on_term(_signum: int, _frame: FrameType | None) -> None:
    raise StopRequestedError


def _stop_reason(reading: Sample, plan: RunPlan, limits: Limits) -> str | None:
    """Return why the run must stop now (a limit hit, a load gone), None when it may go on."""
    if (why := over_limit(reading, plan.mode, limits)) is not None:
        return why
    dead = next((ld for ld in plan.loads if not ld.alive()), None)
    if dead is None:
        return None
    if dead.error:
        typer.echo(dead.error, err=True)
    return f"{dead.name} load ended early"


def run_loads(plan: RunPlan, common: Common, sampler: Sampler, run_id: str) -> Outcome:
    """Measure the idle baseline, run the loads for the plan's seconds, stop them in every case."""
    idle, busy = Accumulator(), Accumulator()
    kept: list[Sample] = []
    started = time.monotonic()
    stopped_by, code = "completed", EXIT_OK
    _ = signal.signal(signal.SIGTERM, _on_term)
    if signal.getsignal(signal.SIGHUP) != signal.SIG_IGN:  # a closed terminal, but never under nohup
        _ = signal.signal(signal.SIGHUP, _on_term)
    machine = store.machine_id()
    try:
        for _ in range(BASELINE_S):
            time.sleep(1)
            idle.add(sampler.sample())
        started = time.monotonic()
        for load in plan.loads:
            load.start()
        deadline, tick = started + plan.seconds, 0
        while time.monotonic() < deadline:
            time.sleep(max(0.0, started + (tick + 1) - time.monotonic()))
            tick += 1
            reading = sampler.sample()
            busy.add(reading)
            kept.append(reading)
            _ = store.append(common.state.samples, [store.sample_record(reading, machine=machine, run_id=run_id)])
            if tick % PROGRESS_EVERY_S == 0:
                typer.echo(f"  {tick:>4}s  {short(reading)}", err=True)
            if (why := _stop_reason(reading, plan, common.limits)) is not None:
                stopped_by, code = why, EXIT_STOPPED
                break
    except (KeyboardInterrupt, StopRequestedError):
        stopped_by, code = "interrupted", EXIT_INTERRUPTED
    finally:
        for load in plan.loads:
            load.stop()
    return Outcome(stopped_by, code, time.monotonic() - started, idle, busy, kept)


def run_record(plan: RunPlan, common: Common, outcome: Outcome, run_id: str) -> RunRecord:
    """Return the run's record for runs.jsonl."""
    rows: list[Row] = outcome.busy.rows(outcome.idle if outcome.idle.series else None)
    started = outcome.kept[0].at if outcome.kept else time.time()
    return RunRecord(
        machine=store.machine_id(),
        run_id=run_id,
        started=store.iso_utc(started),
        seconds=round(outcome.seconds, 1),
        mode=plan.mode,
        threads=plan.threads,
        backend=plan.backend,
        stopped_by=outcome.stopped_by,
        exit_code=outcome.exit_code,
        cpu_limit_c=common.limits.cpu_c,
        gpu_limit_c=common.limits.gpu_c,
        summary=store.summary_rows(rows),
        throttle_events=dict(outcome.busy.events),
        unavailable=outcome.busy.missing(),
    )


def execute(plan: RunPlan, common: Common) -> int:
    """Lock, preflight, run, print the table, record; return the exit code."""
    try:
        with lock.acquire(common.state.lock):
            return _locked(plan, common)
    except lock.LockHeldError as error:
        typer.echo(f"refused: {error}", err=True)
        return EXIT_REFUSED


def _locked(plan: RunPlan, common: Common) -> int:
    sampler = Sampler()
    _ = sampler.sample()
    time.sleep(1)
    first = sampler.sample()
    for note in plan.notes:
        typer.echo(note, err=True)
    why = assess(first, plan.mode, common.limits).refusals(force=common.force)
    if why:
        typer.echo("refused:\n  " + "\n  ".join(why), err=True)
        return EXIT_REFUSED
    if common.force:
        typer.echo("--force: the busy refusals are skipped, the temperature limits still apply", err=True)
    typer.echo(
        f"stress {plan.mode}: {plan.seconds} s, limits CPU {common.limits.cpu_c:.0f} C, "
        f"GPU {common.limits.gpu_c:.0f} C",
        err=True,
    )
    run_id = uuid.uuid4().hex[:12]
    outcome = run_loads(plan, common, sampler, run_id)
    # recorded before it is printed: after a closed terminal the print fails
    if outcome.kept:
        _ = store.append(common.state.runs, [run_record(plan, common, outcome, run_id)])
    typer.echo(report(plan.mode, outcome.seconds, outcome.stopped_by, outcome.idle, outcome.busy))
    if outcome.kept:
        typer.echo(f"recorded run {run_id} in {common.state.root}")
    return outcome.exit_code
