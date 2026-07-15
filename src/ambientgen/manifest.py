from __future__ import annotations

import platform
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ambientgen import __version__
from ambientgen.process import sanitized_environment


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def _version(command: list[str], home: Path) -> str:
    executable = shutil.which(command[0])
    if not executable:
        return "missing"
    try:
        result = subprocess.run(
            [executable, *command[1:]],
            shell=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
            env=sanitized_environment(home),
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    text = (result.stdout + "\n" + result.stderr).strip()
    return text.splitlines()[0] if text else "unknown"


def tool_versions(home: Path) -> dict[str, str]:
    return {
        "ambientgen": __version__,
        "python": platform.python_version(),
        "csound": _version(["csound", "--version"], home),
        "ffmpeg": _version(["ffmpeg", "-version"], home),
    }


def build_manifest(
    config: dict[str, Any],
    track_id: str,
    hashes: dict[str, str],
    audio: dict[str, Any],
    render: dict[str, Any],
    plan: dict[str, Any],
    warnings: list[str],
    novelty: dict[str, Any] | None,
    home: Path,
) -> dict[str, Any]:
    manifest: dict[str, Any] = {
        "schema_version": int(config["schema_version"]),
        "config_schema_version": int(config["schema_version"]),
        "status": "ready",
        "track_id": track_id,
        "created_at_utc": utc_now(),
        "title": config.get("title", f"Ambient {config['seed']}"),
        "seed": int(config["seed"]),
        "profile": config["profile"],
        "hashes": hashes,
        "audio": audio,
        "render": render,
        "tool_versions": tool_versions(home),
        "warnings": list(dict.fromkeys(warnings)),
    }
    if config["schema_version"] == 2:
        manifest["editorial_note"] = config.get("editorial_note")
        manifest["creative_signature"] = plan["creative_signature"]
        manifest["plan_metrics"] = plan["metrics"]
        manifest["novelty_at_generation"] = novelty or {
            "history_source": "none",
            "history_count": 0,
            "score": 1.0,
            "threshold": 0.38,
            "enforced": False,
            "nearest_track_id": None,
            "hard_conflicts": [],
        }
    return manifest
