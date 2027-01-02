"""GPU load: long generations on a model Ollama has (llama.cpp), or a hardened docker GPU burn image."""

import contextlib
import http.client
import json
import os
import shutil
import subprocess
import threading
import time
from typing import Final, Literal, final

from pydantic import BaseModel

from machine_stress.engines.base import EngineError, Load

Backend = Literal["ollama", "docker"]
OLLAMA_HOST: Final = "127.0.0.1"
OLLAMA_PORT: Final = 11434
OLLAMA: Final = f"http://{OLLAMA_HOST}:{OLLAMA_PORT}"
FILLER: Final = "The quick brown fox jumps over the lazy dog while the machine measures its own heat. "
HTTP_TIMEOUT_S: Final = 5
GENERATE_TIMEOUT_S: Final = 60
JOIN_S: Final = 10
KILL_S: Final = 30
DOCKER_SLACK_S: Final = 5
NUM_PREDICT: Final = 1500
PROMPT_REPEAT: Final = 200


class ModelInfo(BaseModel):
    """One model in an Ollama /api/tags or /api/ps answer."""

    name: str
    size: int = 0


class Listing(BaseModel):
    """An Ollama model listing."""

    models: list[ModelInfo] = []


def model_names(path: str) -> list[tuple[str, int]]:
    """Return (name, size in bytes) of the models at an Ollama path, smallest first; empty when it does not answer."""
    try:
        conn = http.client.HTTPConnection(OLLAMA_HOST, OLLAMA_PORT, timeout=HTTP_TIMEOUT_S)
        with contextlib.closing(conn):
            conn.request("GET", path)
            body = conn.getresponse().read()
        listing = Listing.model_validate_json(body)
    except (OSError, ValueError, http.client.HTTPException):
        return []
    return sorted(((m.name, m.size) for m in listing.models), key=lambda m: m[1])


def pick_model(requested: str | None) -> str | None:
    """Return the model to burn with: the requested one, else the loaded one, else the smallest installed."""
    if requested:
        return requested
    loaded = model_names("/api/ps")
    installed = model_names("/api/tags")
    return (loaded or installed or [(None, 0)])[0][0]


@final
class OllamaLoad:
    """Streams long generations from Ollama in a thread; closing the stream cancels the generation."""

    name = "gpu"

    def __init__(self, model: str) -> None:
        self.model = model
        self.halt = threading.Event()
        self.error: str | None = None
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def _prompt(self) -> str:
        nonce = f"{time.time_ns():x}"  # a fresh prompt each time: the prefix cache cannot skip the compute
        return f"[{nonce}] {FILLER * PROMPT_REPEAT}\nWrite the numbers from 1 to 5000 in words, one per line."

    def _once(self) -> None:
        body = json.dumps(
            {"model": self.model, "prompt": self._prompt(), "stream": True, "options": {"num_predict": NUM_PREDICT}},
        ).encode()
        conn = http.client.HTTPConnection(OLLAMA_HOST, OLLAMA_PORT, timeout=GENERATE_TIMEOUT_S)
        with contextlib.closing(conn):  # closing the connection makes Ollama cancel the generation
            conn.request("POST", "/api/generate", body, {"Content-Type": "application/json"})
            response = conn.getresponse()
            if response.status != http.client.OK:
                # an unknown model or a full GPU: asking again generates nothing and the run would look loaded
                detail = response.read(200).decode(errors="replace")
                msg = f"HTTP {response.status} {response.reason} for model {self.model}: {detail}"
                raise OSError(msg)
            while response.readline():
                if self.halt.is_set():
                    return  # leaving the `with` closes the connection: Ollama cancels the generation

    def _loop(self) -> None:
        while not self.halt.is_set():
            try:
                self._once()
            except (OSError, ValueError, http.client.HTTPException) as error:
                self.error = f"ollama request failed: {type(error).__name__}: {error}"
                return

    def start(self) -> None:
        """Start the generation thread."""
        self.thread.start()

    def alive(self) -> bool:
        """Return True while the thread runs."""
        return self.thread.is_alive()

    def stop(self) -> None:
        """Stop after the current chunk (the stream closes, Ollama cancels)."""
        self.halt.set()
        if self.thread.ident is not None:  # None: never started
            self.thread.join(JOIN_S)


@final
class DockerLoad:
    """A GPU burn container: hardened flags, no network, killed by name on stop."""

    name = "gpu"
    error: str | None = None

    def __init__(self, exe: str, image: str, seconds: int) -> None:
        self.exe = exe
        self.container = f"machine-stress-gpu-{os.getpid()}"
        self.cmd = [
            exe, "run", "--rm", "--pull=never", "--name", self.container, "--gpus", "all", "--read-only",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--network", "none",
            "--memory", "2g", "--pids-limit", "256", image, "gpu_burn", str(seconds + DOCKER_SLACK_S),
        ]  # fmt: skip
        self.proc: subprocess.Popen[bytes] | None = None

    def start(self) -> None:
        """Start the container."""
        self.proc = subprocess.Popen(self.cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # noqa: S603 - fixed args

    def alive(self) -> bool:
        """Return True while the container runs."""
        return self.proc is not None and self.proc.poll() is None

    def _kill_container(self) -> None:
        with contextlib.suppress(subprocess.TimeoutExpired):  # a stuck daemon: the container's own time limit is left
            _ = subprocess.run(  # noqa: S603 - fixed args
                [self.exe, "kill", self.container],
                capture_output=True,
                check=False,
                timeout=KILL_S,
            )

    def stop(self) -> None:
        """Kill the container by name, then reap the client; kill a client that has not started its container yet."""
        if self.proc is None:
            return
        self._kill_container()
        try:
            _ = self.proc.wait(JOIN_S)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            _ = self.proc.wait()
            self._kill_container()  # it may have started in the meantime


def has_image(exe: str, image: str) -> bool:
    """Return True when docker has the image: a download during the run would start the burn late, or after it."""
    try:
        done = subprocess.run(  # noqa: S603 - fixed args
            [exe, "image", "inspect", image],
            capture_output=True,
            check=False,
            timeout=KILL_S,
        )
    except subprocess.TimeoutExpired:
        return False
    return done.returncode == 0


def make_gpu_load(backend: Backend, target: str | None, seconds: int) -> tuple[Load, list[str]]:
    """Return the GPU load and notes about it; TARGET is the Ollama model or the docker image."""
    if backend == "docker":
        if not target:
            msg = "--backend docker needs --target <a digest-pinned CUDA gpu-burn image>"
            raise EngineError(msg)
        exe = shutil.which("docker")
        if exe is None:
            msg = "docker is not on PATH"
            raise EngineError(msg)
        if not has_image(exe, target):
            msg = f"the image is not on this machine (or docker does not answer): run `docker pull {target}` first"
            raise EngineError(msg)
        return DockerLoad(exe, target, seconds), [f"backend: docker, image {target}"]
    chosen = pick_model(target)
    if chosen is None:
        msg = f"Ollama at {OLLAMA} has no model (or does not answer)"
        raise EngineError(msg)
    return OllamaLoad(chosen), [f"backend: ollama, model {chosen} (llama.cpp load: below the card's power limit)"]
