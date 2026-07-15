from __future__ import annotations

import shutil
from pathlib import Path

from ambientgen.errors import DependencyError, RenderError
from ambientgen.process import ProcessTimeoutError, run_process


def require_tools() -> dict[str, str]:
    found: dict[str, str] = {}
    for name in ("csound", "ffmpeg", "ffprobe"):
        location = shutil.which(name)
        if not location:
            raise DependencyError(f"required program not found: {name}")
        found[name] = location
    return found


def render_csound(
    csd_path: Path, output_path: Path, log_path: Path, duration_s: float, home: Path
) -> dict[str, float | int]:
    tools = require_tools()
    timeout = max(120.0, duration_s * 3.0)
    try:
        result = run_process(
            [
                tools["csound"],
                "-d",
                "-m0",
                "--format=wav",
                "--format=float",
                f"--output={output_path}",
                str(csd_path),
            ],
            log_path,
            timeout_s=timeout,
            home=home,
        )
    except ProcessTimeoutError as exc:
        raise RenderError(str(exc), "RENDER_TIMEOUT") from exc
    if result.exit_code != 0:
        raise RenderError(f"Csound exited with {result.exit_code}; see {log_path.name}")
    if not output_path.is_file() or output_path.stat().st_size < 4096:
        raise RenderError("Csound did not produce a usable premaster", "RENDER_OUTPUT_MISSING")
    return {
        "wall_s": result.wall_s,
        "exit_code": result.exit_code,
        "max_child_rss_kib": result.max_child_rss_kib,
        "size_bytes": output_path.stat().st_size,
    }
