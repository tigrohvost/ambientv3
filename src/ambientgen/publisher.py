from __future__ import annotations

import json
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ambientgen.canonical import sha256_file
from ambientgen.errors import PublishError


def validate_ready(output_root: Path, track_id: str, config_hash: str) -> dict[str, Any] | None:
    ready = output_root / "ready" / track_id
    manifest_path = ready / "manifest.json"
    audio_path = ready / "track.flac"
    if not manifest_path.is_file() or not audio_path.is_file():
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    hashes = manifest.get("hashes", {})
    if manifest.get("status") != "ready" or manifest.get("track_id") != track_id:
        return None
    if hashes.get("config_sha256") != config_hash or hashes.get("audio_sha256") != sha256_file(
        audio_path
    ):
        return None
    return {
        "status": "ready",
        "track_id": track_id,
        "audio_path": str(audio_path.resolve()),
        "manifest_path": str(manifest_path.resolve()),
        "existing": True,
    }


def quarantine_existing(output_root: Path, track_id: str, reason: str) -> None:
    source = output_root / "ready" / track_id
    if not source.exists():
        return
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = output_root / "failed" / f"{reason}-{track_id}-{stamp}"
    destination.parent.mkdir(parents=True, exist_ok=True)
    os.replace(source, destination)


def _fsync_path(path: Path) -> None:
    descriptor = os.open(path, os.O_RDONLY)
    try:
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def publish(
    output_root: Path,
    track_id: str,
    artifacts: dict[str, Path],
    *,
    force: bool,
) -> Path:
    ready_root = output_root / "ready"
    ready_root.mkdir(parents=True, exist_ok=True)
    staging = ready_root / f".{track_id}.staging.{os.getpid()}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(mode=0o750)
    try:
        for name, source in artifacts.items():
            target = staging / name
            shutil.copy2(source, target)
            _fsync_path(target)
        _fsync_path(staging)
        destination = ready_root / track_id
        if destination.exists():
            if not force:
                raise PublishError("ready destination appeared during render", "READY_RACE")
            quarantine_existing(output_root, track_id, "replaced")
        os.replace(staging, destination)
        _fsync_path(ready_root)
        return destination
    except Exception:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise
