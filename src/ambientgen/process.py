from __future__ import annotations

import contextlib
import os
import resource
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

THREAD_ENV = {
    "OMP_NUM_THREADS": "2",
    "MKL_NUM_THREADS": "2",
    "OPENBLAS_NUM_THREADS": "2",
    "NUMEXPR_NUM_THREADS": "2",
    "VECLIB_MAXIMUM_THREADS": "2",
    "TORCH_NUM_THREADS": "2",
}


@dataclass(frozen=True)
class ProcessResult:
    args: tuple[str, ...]
    exit_code: int
    wall_s: float
    max_child_rss_kib: int
    log_path: Path


class ProcessTimeoutError(TimeoutError):
    pass


def sanitized_environment(home: Path) -> dict[str, str]:
    environment = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
    }
    environment.update(THREAD_ENV)
    return environment


def _nice_child() -> None:
    with contextlib.suppress(OSError):
        os.nice(10)


def run_process(
    args: list[str],
    log_path: Path,
    *,
    timeout_s: float,
    home: Path,
    nice: bool = True,
) -> ProcessResult:
    start = time.monotonic()
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            args,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=sanitized_environment(home),
            preexec_fn=_nice_child if nice and os.name == "posix" else None,
        )
        try:
            exit_code = process.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired as exc:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
            raise ProcessTimeoutError(f"process timed out after {timeout_s:.1f}s") from exc
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return ProcessResult(
        tuple(args), exit_code, round(time.monotonic() - start, 6), int(usage.ru_maxrss), log_path
    )
