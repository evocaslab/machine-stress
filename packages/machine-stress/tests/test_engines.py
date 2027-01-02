import multiprocessing
import os
import signal
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from machine_stress.cli import app
from machine_stress.engines import cpu, gpu
from machine_stress.engines.base import EngineError
from machine_stress.engines.cpu import Lease, PythonCpuLoad, cpu_worker, make_cpu_load
from machine_stress.engines.gpu import DockerLoad, OllamaLoad, make_gpu_load
from typer.testing import CliRunner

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
    lease = Lease(parent=os.getppid(), until=time.monotonic() + 0.05)
    cpu_worker(never, 0, (), lease)
    assert time.monotonic() >= lease.until
    assert not never.is_set()


def test_a_lease_holds_while_the_parent_lives_and_time_is_left() -> None:
    event = multiprocessing.get_context("spawn").Event()
    lease = Lease(parent=os.getppid(), until=time.monotonic() + LONG_S)
    assert not lease.over(event)
    event.set()
    assert lease.over(event)


@pytest.fixture
def docker(tmp_path: Path) -> Path:
    """A `docker` that logs its calls, knows the image `here` only, and whose `run` never gets to a container."""
    exe = tmp_path / "docker"
    _ = exe.write_text(
        "#!/bin/sh\n"
        f'echo "$1" >> {tmp_path}/calls\n'
        'case "$1" in\n'
        "  run) exec sleep 60 ;;\n"
        '  kill) echo "No such container" >&2; exit 1 ;;\n'
        '  image) [ "$3" = here ] ;;\n'
        "esac\n",
    )
    exe.chmod(0o755)
    return exe


def test_a_docker_client_that_never_started_its_container_is_killed(
    docker: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(gpu, "JOIN_S", 0.2)
    load = DockerLoad(str(docker), "here", 1)
    load.start()
    proc = load.proc
    assert proc is not None
    try:
        assert load.alive()
        load.stop()
        assert not load.alive()  # a client left running would start the container after the tool has exited
    finally:
        proc.kill()
        _ = proc.wait()
    # The second kill: the daemon may have started the container while the client was being killed.
    assert (docker.parent / "calls").read_text().split() == ["run", "kill", "kill"]


def test_docker_never_pulls_during_a_run(docker: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", f"{docker.parent}:/usr/bin:/bin")
    load, _ = make_gpu_load("docker", "here", 1)
    assert isinstance(load, DockerLoad)
    assert "--pull=never" in load.cmd
    with pytest.raises(EngineError, match="docker pull missing"):
        _ = make_gpu_load("docker", "missing", 1)


def test_an_ollama_load_that_never_started_can_be_stopped() -> None:
    OllamaLoad("m").stop()  # Ctrl-C during the baseline stops loads that have not started


def test_an_ollama_error_answer_ends_the_load(monkeypatch: pytest.MonkeyPatch) -> None:
    # Retried without end, it would give a "completed" run with no load on the GPU.
    with HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler) as server:  # no handler method: every POST gets a 501
        monkeypatch.setattr(gpu, "OLLAMA_PORT", server.server_port)
        load = OllamaLoad("missing")
        load.start()
        try:
            server.timeout = 5
            server.handle_request()
            load.thread.join(5)
            assert not load.alive()
            assert load.error is not None
            assert "501" in load.error
        finally:
            load.halt.set()


class _TruncatedReply(BaseHTTPRequestHandler):
    """An Ollama that dies in the middle of its answer."""

    def do_GET(self) -> None:
        _ = self.wfile.write(b'HTTP/1.1 200 OK\r\nContent-Length: 100\r\n\r\n{"models"')

    def do_POST(self) -> None:
        _ = self.rfile.read(int(self.headers["Content-Length"]))  # unread input would reset the connection
        _ = self.wfile.write(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\nff\r\n{")


@pytest.fixture
def truncating_ollama(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    with HTTPServer(("127.0.0.1", 0), _TruncatedReply) as server:
        monkeypatch.setattr(gpu, "OLLAMA_PORT", server.server_port)
        server.timeout = 5
        answering = threading.Thread(target=server.handle_request)
        answering.start()
        yield
        answering.join(10)


@pytest.mark.usefixtures("truncating_ollama")
def test_a_truncated_model_list_is_an_ollama_that_does_not_answer() -> None:
    assert gpu.model_names("/api/tags") == []


@pytest.mark.usefixtures("truncating_ollama")
def test_a_truncated_generation_ends_the_load_with_its_reason() -> None:
    load = OllamaLoad("m")
    load.start()
    try:
        load.thread.join(5)
        assert not load.alive()
        assert load.error is not None
        assert "IncompleteRead" in load.error
    finally:
        load.halt.set()


def test_a_stress_ng_that_ignores_sigterm_is_killed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    exe = tmp_path / "stress-ng"
    _ = exe.write_text("#!/bin/sh\nexec sleep 30\n")
    exe.chmod(0o755)
    monkeypatch.setattr(cpu, "GRACE_S", 0.2)
    load = cpu.StressNgLoad(str(exe), 1, 1)
    before = signal.signal(signal.SIGTERM, signal.SIG_IGN)  # the child inherits it, with no start-up race
    try:
        load.start()
    finally:
        _ = signal.signal(signal.SIGTERM, before)
    proc = load.proc
    assert proc is not None
    try:
        load.stop()
        assert proc.returncode == -signal.SIGKILL
    finally:
        proc.kill()
        _ = proc.wait()


def test_workers_outlive_the_planned_run() -> None:
    # Without slack they would end first, and the run would report "ended early".
    assert PythonCpuLoad(1, ("int",), 60).limit_s > 60


class _NotJson(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        _ = self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n\r\nnope")


def test_an_ollama_that_answers_bad_json_has_no_models(monkeypatch: pytest.MonkeyPatch) -> None:
    with HTTPServer(("127.0.0.1", 0), _NotJson) as server:
        monkeypatch.setattr(gpu, "OLLAMA_PORT", server.server_port)
        server.timeout = 5
        answering = threading.Thread(target=server.handle_request)
        answering.start()
        assert gpu.model_names("/api/tags") == []
        answering.join(10)


def test_an_unreachable_ollama_refuses_the_gpu_load(monkeypatch: pytest.MonkeyPatch) -> None:
    with HTTPServer(("127.0.0.1", 0), _NotJson, bind_and_activate=False) as bound:
        bound.server_bind()  # bound and never listening: every connection is refused
        monkeypatch.setattr(gpu, "OLLAMA_PORT", bound.server_port)
        assert gpu.model_names("/api/tags") == []
        with pytest.raises(EngineError, match="has no model"):
            _ = make_gpu_load("ollama", None, 1)


def test_stress_ng_not_installed_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(EngineError, match="stress-ng is not on PATH"):
        _ = make_cpu_load("stress-ng", 1, "int", 1)


def test_an_unknown_kernel_is_refused() -> None:
    with pytest.raises(EngineError, match="got 'nope'"):
        _ = make_cpu_load("python", 1, "nope", 1)


def test_a_refused_gpu_command_exits_2_with_the_reason(tmp_path: Path) -> None:
    result = CliRunner().invoke(app, ["--state-dir", str(tmp_path), "gpu", "--backend", "docker"])
    assert result.exit_code == 2
    assert "needs --target" in result.output
