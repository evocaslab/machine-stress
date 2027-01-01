"""The `machine-stress` command line (Typer).

The options every command shares (temperature limits, baseline, --force, recording, the state directory) come before
the command: `machine-stress --force gpu --seconds 30`.
"""

import itertools
import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Annotated

import typer

from machine_stress import lock, store
from machine_stress.engines.base import EngineError
from machine_stress.engines.cpu import KERNELS, Engine, make_cpu_load
from machine_stress.engines.gpu import Backend, make_gpu_load
from machine_stress.model import Sample
from machine_stress.report import render, short
from machine_stress.run import EXIT_REFUSED, Common, RunPlan, execute
from machine_stress.safety import DEFAULT_CPU_LIMIT_C, DEFAULT_GPU_LIMIT_C, Limits, Mode, assess
from machine_stress.sampler import Sampler
from machine_stress.sources.rapl import RAPL_HELP
from machine_stress.stats import cpu_power, gpu_values, integrate_wh

app = typer.Typer(add_completion=False, no_args_is_help=True, help="CPU and GPU stress test with power sampling.")

Interval = Annotated[float, typer.Option(min=0.2, help="Seconds between readings.")]
Seconds = Annotated[int, typer.Option(min=3, max=3600, help="Load duration.")]
SECONDS_PER_HOUR = 3600
SECONDS_PER_DAY = 86400
STALE_GAP_FACTOR = 3.0  # `energy` skips a gap longer than this many sampling intervals (the sampler was off)
MIN_POINTS = 2
KEEP_DAYS = 90
KERNEL_LIST = ",".join(KERNELS)


@app.callback()
def common_options(
    ctx: typer.Context,
    max_cpu_temp: Annotated[
        float,
        typer.Option(min=40, max=105, help="Refuse and stop at this CPU temperature (C)."),
    ] = DEFAULT_CPU_LIMIT_C,
    max_gpu_temp: Annotated[
        float,
        typer.Option(min=40, max=105, help="Refuse and stop at this GPU temperature (C)."),
    ] = DEFAULT_GPU_LIMIT_C,
    state_dir: Annotated[
        Path | None,
        typer.Option(envvar="MACHINE_STRESS_STATE_DIR", help="Where runs, samples and the lock go."),
    ] = None,
    *,
    force: Annotated[
        bool, typer.Option("--force", help="Skip the busy refusals (never the temperature limits).")
    ] = False,
) -> None:
    """Shared options."""
    ctx.obj = Common(
        limits=Limits(max_cpu_temp, max_gpu_temp),
        force=force,
        state=store.StateDir(state_dir or store.default_state_dir()),
    )


def _common(ctx: typer.Context) -> Common:
    obj = ctx.find_object(Common)
    if obj is None:
        raise typer.Abort
    return obj


def _take(interval: float) -> Sample:
    """Return a reading with watts: two reads INTERVAL apart."""
    sampler = Sampler()
    _ = sampler.sample()
    time.sleep(interval)
    return sampler.sample()


@app.command()
def sample(
    *,
    as_json: Annotated[bool, typer.Option("--json", help="Print the sample record as JSON.")] = False,
    interval: Interval = 1.0,
) -> None:
    """Print one reading of every source (two reads INTERVAL apart, so the counters give watts)."""
    reading = _take(interval)
    if as_json:
        record = store.sample_record(reading, machine=store.machine_id(), run_id=None)
        typer.echo(json.dumps(json.loads(record.model_dump_json()), indent=2))
        return
    typer.echo(render(reading))


@app.command()
def watch(
    interval: Interval = 2.0,
    count: Annotated[int, typer.Option(help="Stop after N lines (0: until Ctrl-C).")] = 0,
) -> None:
    """Print one status line per interval until Ctrl-C."""
    sampler = Sampler()
    _ = sampler.sample()
    n = 0
    try:
        while count == 0 or n < count:
            time.sleep(interval)
            typer.echo(short(sampler.sample()))
            n += 1
    except KeyboardInterrupt:
        typer.echo("stopped")


@app.command()
def record(
    ctx: typer.Context,
    interval: Interval = 10.0,
    count: Annotated[int, typer.Option(help="Stop after N lines (0: until Ctrl-C).")] = 0,
) -> None:
    """Append one sample record per interval to samples.jsonl (older than 90 days are dropped on start)."""
    state = _common(ctx).state
    cutoff = time.time() - KEEP_DAYS * SECONDS_PER_DAY
    dropped = store.prune(state.samples, older_than=cutoff)
    machine = store.machine_id()
    sampler = Sampler()
    _ = sampler.sample()
    written = 0
    try:
        while count == 0 or written < count:
            time.sleep(interval)
            written += store.append(
                state.samples, [store.sample_record(sampler.sample(), machine=machine, run_id=None)]
            )
    except KeyboardInterrupt:
        pass
    typer.echo(f"recorded {written} lines into {state.samples} ({dropped} old ones dropped)")


def _positive_gaps(times: list[float]) -> list[float]:
    return sorted(b - a for a, b in itertools.pairwise(sorted(times)) if b > a)


def _max_gap_s(gaps: list[float], record_times: list[float]) -> float:
    medians: list[float] = [gaps[len(gaps) // 2]] if gaps else []
    if record_gaps := _positive_gaps(record_times):
        medians.append(record_gaps[len(record_gaps) // 2])
    return max(STALE_GAP_FACTOR * max(medians, default=0.0), 1.0)


@app.command()
def energy(
    ctx: typer.Context,
    hours: Annotated[float, typer.Option(min=0.01, help="The window, ending now.")] = 24.0,
) -> None:
    """Estimate the energy over a window from samples.jsonl: CPU and GPU Wh (a trapezoid, gaps skipped)."""
    state = _common(ctx).state
    records = store.read_samples(state.samples, since=time.time() - hours * SECONDS_PER_HOUR)
    if len(records) < MIN_POINTS:
        typer.echo(f"{len(records)} lines in the last {hours:g} h in {state.samples}: nothing to integrate")
        return
    times: list[float] = []
    cpu_points: list[tuple[float, float]] = []
    gpu_points: list[tuple[float, float]] = []
    for rec in records:
        at = datetime.fromisoformat(rec.at).timestamp()
        values = {k: s.value for k, s in rec.sources.items() if s.status == "ok"}
        times.append(at)
        if (cpu := cpu_power(values)) is not None:
            cpu_points.append((at, cpu[1]))
        if gpus := gpu_values(values, "power_w"):
            gpu_points.append((at, sum(gpus)))
    gaps = _positive_gaps(times)
    record_times = [at for at, rec in zip(times, records, strict=True) if rec.run_id is None]
    max_gap = _max_gap_s(gaps, record_times)
    out: list[str] = []
    total = 0.0
    for name, points in (("cpu", cpu_points), ("gpu", gpu_points)):
        wh = integrate_wh(points, max_gap)
        total += wh
        out.append(
            f"{name}: {wh:.2f} Wh from {len(points)} readings" if points else f"{name}: unavailable (no readings)"
        )
    covered = sum(g for g in gaps if g <= max_gap) / SECONDS_PER_HOUR
    out.append(f"sum of the sources: {total:.2f} Wh over {covered:.2f} h covered of {hours:g} h (gaps skipped)")
    out.append("an estimate of the CPU package and GPU board only: not the wall power (no PSU loss, disks, fans)")
    typer.echo("\n".join(out))


@app.command("rapl-help")
def rapl_help() -> None:
    """Print the one-time root step that lets a normal user read the RAPL energy counter."""
    typer.echo(RAPL_HELP)


@app.command()
def check(
    ctx: typer.Context,
    mode: Annotated[Mode, typer.Argument(help="cpu, gpu or all.")] = "all",
) -> None:
    """Print whether a run of MODE would be allowed now, and why not; starts no load and takes no lock."""
    common = _common(ctx)
    first = _take(1.0)
    why = assess(first, mode, common.limits).refusals(force=common.force)
    if lock.is_held(common.state.lock):
        why.append(f"another run holds {common.state.lock}")
    typer.echo(short(first))
    typer.echo("refused:\n  " + "\n  ".join(why) if why else f"ok: a `machine-stress {mode}` run would be allowed now")
    raise typer.Exit(EXIT_REFUSED if why else 0)


def _run(ctx: typer.Context, plan: RunPlan) -> None:
    raise typer.Exit(execute(plan, _common(ctx)))


def _refuse(error: EngineError) -> typer.Exit:
    typer.echo(str(error), err=True)
    return typer.Exit(EXIT_REFUSED)


@app.command()
def cpu(
    ctx: typer.Context,
    seconds: Seconds = 60,
    threads: Annotated[int, typer.Option(min=0, help="Worker processes (0: every logical CPU).")] = 0,
    engine: Annotated[Engine, typer.Option(help="python (built in) or stress-ng (when on PATH).")] = "python",
    kernels: Annotated[str, typer.Option(help=f"Comma list of {', '.join(KERNELS)} (engine python).")] = KERNEL_LIST,
) -> None:
    """Load every CPU thread (integer, float and memory kernels) and measure power and temperature."""
    count = threads or os.cpu_count() or 1
    try:
        load, notes = make_cpu_load(engine, count, kernels, seconds)
    except EngineError as error:
        raise _refuse(error) from error
    _run(ctx, RunPlan("cpu", seconds, count, engine, [load], notes))


@app.command()
def gpu(
    ctx: typer.Context,
    seconds: Seconds = 60,
    backend: Annotated[Backend, typer.Option(help="ollama (installed model) or docker (--target image).")] = "ollama",
    target: Annotated[
        str | None, typer.Option(help="Ollama model (default: the loaded one) or the docker image.")
    ] = None,
) -> None:
    """Load the NVIDIA GPU and measure power, temperature, clocks and throttling."""
    try:
        load, notes = make_gpu_load(backend, target, seconds)
    except EngineError as error:
        raise _refuse(error) from error
    _run(ctx, RunPlan("gpu", seconds, 0, backend, [load], notes))


@app.command("all")
def all_(
    ctx: typer.Context,
    seconds: Seconds = 60,
    threads: Annotated[int, typer.Option(min=0, help="CPU worker processes (0: every logical CPU).")] = 0,
    backend: Annotated[Backend, typer.Option(help="GPU backend: ollama or docker.")] = "ollama",
    target: Annotated[
        str | None, typer.Option(help="Ollama model (default: the loaded one) or the docker image.")
    ] = None,
) -> None:
    """Load the CPU and the GPU together (the highest total power) and measure everything."""
    count = threads or os.cpu_count() or 1
    try:
        cpu_part, cpu_notes = make_cpu_load("python", count, ",".join(KERNELS), seconds)
        gpu_part, gpu_notes = make_gpu_load(backend, target, seconds)
    except EngineError as error:
        raise _refuse(error) from error
    _run(ctx, RunPlan("all", seconds, count, backend, [cpu_part, gpu_part], [*cpu_notes, *gpu_notes]))


def main() -> None:
    """Run the CLI."""
    app()
