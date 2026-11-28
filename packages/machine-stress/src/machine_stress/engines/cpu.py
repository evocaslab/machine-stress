"""CPU load: one Python process per thread cycling integer, float and memory kernels, or stress-ng."""

import contextlib
import hashlib
import math
import multiprocessing
import os
import shutil
import subprocess
import time
from multiprocessing.context import SpawnProcess
from multiprocessing.synchronize import Event as MpEvent
from typing import Final, Literal, final

from machine_stress.engines.base import EngineError, Load

Engine = Literal["python", "stress-ng"]
WORKER_MEM_MIB: Final = 32
KERNELS: Final = ("int", "float", "mem")
LCG_MUL: Final = 6364136223846793005
LCG_ADD: Final = 1442695040888963407
MASK64: Final = (1 << 64) - 1
XORSHIFT: Final = 29
SHA_BLOCK: Final = 4096
INT_ROUNDS: Final = 200_000
FLOAT_ROUNDS: Final = 150_000
NICE: Final = 10
GRACE_S: Final = 3
STRESS_NG_SLACK_S: Final = 10


def int_kernel(rounds: int, seed: int) -> int:
    """Return the state after ROUNDS of a 64-bit LCG with xorshift, then a SHA-256 of it (integer ALU and SHA)."""
    state = seed & MASK64
    for _ in range(rounds):
        state = (state * LCG_MUL + LCG_ADD) & MASK64
        state ^= state >> XORSHIFT
    digest = hashlib.sha256(state.to_bytes(8, "little") * SHA_BLOCK).digest()
    return int.from_bytes(digest[:8], "little")


def float_kernel(rounds: int) -> float:
    """Return a sum of sin and sqrt terms over ROUNDS values (floating point)."""
    total = 0.0
    for i in range(1, rounds):
        total += math.sin(i) * math.sqrt(i) + math.fma(i, 1e-9, 1.0)
    return total


def mem_kernel(src: bytearray, dst: bytearray, table: bytes) -> None:
    """Copy SRC into DST through a byte translation, then back: reads and writes the whole buffers (bandwidth)."""
    dst[:] = src.translate(table)
    src[:] = dst[::-1]


def parse_kernels(text: str) -> tuple[str, ...]:
    """Return the kernel names in a comma list; raise ValueError for an unknown one or an empty list."""
    names = tuple(n.strip() for n in text.split(",") if n.strip())
    bad = [n for n in names if n not in KERNELS]
    if bad or not names:
        msg = f"kernels are {', '.join(KERNELS)}; got {text!r}"
        raise ValueError(msg)
    return names


def cpu_worker(stop: MpEvent, index: int, kernels: tuple[str, ...]) -> None:
    """Loop the chosen kernels until STOP is set (checked after each kernel, about every 50 ms)."""
    with contextlib.suppress(OSError):
        _ = os.nice(NICE)
    size = WORKER_MEM_MIB * 1024 * 1024
    src, dst = bytearray(os.urandom(SHA_BLOCK) * (size // SHA_BLOCK)), bytearray(size)
    table = bytes((i * 167 + 13) & 255 for i in range(256))
    seed = index + 1
    while not stop.is_set():
        for name in kernels:
            if name == "int":
                seed = int_kernel(INT_ROUNDS, seed)
            elif name == "float":
                _ = float_kernel(FLOAT_ROUNDS)
            else:
                mem_kernel(src, dst, table)
            if stop.is_set():
                return


@final
class PythonCpuLoad:
    """One process per thread, each cycling the integer, float and memory kernels."""

    name = "cpu"

    def __init__(self, threads: int, kernels: tuple[str, ...]) -> None:
        self.threads, self.kernels = threads, kernels
        self.ctx = multiprocessing.get_context("spawn")
        self.event: MpEvent = self.ctx.Event()
        self.procs: list[SpawnProcess] = []

    def start(self) -> None:
        """Start the worker processes."""
        for i in range(self.threads):
            proc = self.ctx.Process(target=cpu_worker, args=(self.event, i, self.kernels), daemon=True)
            proc.start()
            self.procs.append(proc)

    def alive(self) -> bool:
        """Return True while at least half of the workers run (a killed one must not end the test)."""
        return sum(p.is_alive() for p in self.procs) * 2 >= len(self.procs)

    def stop(self) -> None:
        """Ask the workers to stop, then terminate and kill the ones that do not."""
        self.event.set()
        deadline = time.monotonic() + GRACE_S
        for proc in self.procs:
            proc.join(max(0.0, deadline - time.monotonic()))
        for proc in self.procs:
            if proc.is_alive():
                proc.terminate()
        for proc in self.procs:
            proc.join(1)
            if proc.is_alive():
                proc.kill()


@final
class StressNgLoad:
    """The stress-ng binary: matrix products on every thread plus two memory workers."""

    name = "cpu"

    def __init__(self, exe: str, threads: int, seconds: int) -> None:
        self.cmd = [
            "nice", "-n", str(NICE), exe, "--cpu", str(threads), "--cpu-method", "matrixprod",
            "--vm", "2", "--vm-bytes", "512M", "--timeout", f"{seconds + STRESS_NG_SLACK_S}s",
        ]  # fmt: skip
        self.proc: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        """Start stress-ng."""
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603 - fixed args

    def alive(self) -> bool:
        """Return True while stress-ng runs."""
        return self.proc is not None and self.proc.poll() is None

    def stop(self) -> None:
        """Terminate stress-ng, kill it after 3 s."""
        if self.proc is None:
            return
        self.proc.terminate()
        try:
            _ = self.proc.wait(GRACE_S)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            _ = self.proc.wait()


def make_cpu_load(engine: Engine, threads: int, kernels: str, seconds: int) -> tuple[Load, list[str]]:
    """Return the CPU load for an engine and notes about it; raise EngineError for a bad request."""
    exe = shutil.which("stress-ng")
    if engine == "stress-ng":
        if exe is None:
            msg = "stress-ng is not on PATH: use --engine python"
            raise EngineError(msg)
        return StressNgLoad(exe, threads, seconds), ["engine: stress-ng"]
    try:
        names = parse_kernels(kernels)
    except ValueError as error:
        raise EngineError(str(error)) from error
    hint = "; stress-ng is on PATH (--engine stress-ng)" if exe else ""
    return PythonCpuLoad(threads, names), [
        f"engine: python workers{hint}, {threads} processes, kernels {','.join(names)}"
    ]
