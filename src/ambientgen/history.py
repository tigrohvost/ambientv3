from __future__ import annotations

import fcntl
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ambientgen.canonical import canonical_bytes, sha256_file
from ambientgen.errors import AmbientError, ConfigError


def _valid_signature(value: Any) -> bool:
    required = {
        "schema_version",
        "form",
        "mode",
        "root_pitch_class",
        "harmony_route",
        "motif_enabled",
        "pulse_family",
        "palette_family",
        "signature_event",
    }
    return isinstance(value, dict) and value.get("schema_version") == 1 and required <= value.keys()


def read_played(output_root: Path) -> tuple[list[dict[str, Any]], list[str]]:
    path = output_root / "history" / "plays.jsonl"
    if not path.exists():
        return [], []
    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise AmbientError("HISTORY_CORRUPT_FATAL", str(exc), 4, "history") from exc
    for line in lines:
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            warnings.append("HISTORY_LINE_SKIPPED")
            continue
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("track_id"), str)
            or not _valid_signature(record.get("creative_signature"))
        ):
            warnings.append("HISTORY_LINE_SKIPPED")
            continue
        records.append(record)
    return records, list(dict.fromkeys(warnings))


def read_ready(output_root: Path) -> tuple[list[dict[str, Any]], int, list[str]]:
    root = output_root / "ready"
    records: list[dict[str, Any]] = []
    legacy = 0
    warnings: list[str] = []
    if not root.exists():
        return records, legacy, warnings
    for manifest_path in sorted(root.glob("*/manifest.json"))[:200]:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            warnings.append("HISTORY_LINE_SKIPPED")
            continue
        if manifest.get("schema_version") != 2:
            legacy += 1
            continue
        signature = manifest.get("creative_signature")
        if not _valid_signature(signature):
            warnings.append("HISTORY_LINE_SKIPPED")
            continue
        records.append(
            {
                "track_id": manifest.get("track_id"),
                "created_at_utc": manifest.get("created_at_utc", ""),
                "creative_signature": signature,
                "manifest_path": str(manifest_path),
            }
        )
    records.sort(
        key=lambda item: (str(item.get("created_at_utc", "")), str(item.get("track_id", "")))
    )
    return records[-200:], legacy, list(dict.fromkeys(warnings))


def history_records(
    output_root: Path, limit: int, source: str = "auto"
) -> tuple[list[dict[str, Any]], str, int, list[str]]:
    played, played_warnings = read_played(output_root)
    ready, legacy, ready_warnings = read_ready(output_root)
    selected = source
    if source == "auto":
        selected = "played" if len(played) >= 5 else "ready"
    records = played if selected == "played" else ready
    warnings = played_warnings if selected == "played" else ready_warnings
    if legacy:
        warnings = [*warnings, "LEGACY_HISTORY_IGNORED"]
    return records[-limit:], selected, legacy, list(dict.fromkeys(warnings))


def _parse_time(value: str | None) -> str:
    if value is None:
        return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ConfigError("played_at_utc must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ConfigError("played_at_utc must include timezone")
    return parsed.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


def record_play(
    manifest_path: Path, output_root: Path, played_at_utc: str | None = None
) -> dict[str, Any]:
    output_root = output_root.expanduser().resolve()
    ready_root = (output_root / "ready").resolve()
    resolved = manifest_path.expanduser().resolve(strict=True)
    if ready_root not in resolved.parents or resolved.name != "manifest.json":
        raise ConfigError("manifest must be inside output_root/ready")
    try:
        manifest = json.loads(resolved.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError("manifest is invalid JSON") from exc
    if (
        manifest.get("schema_version") != 2
        or manifest.get("status") != "ready"
        or not _valid_signature(manifest.get("creative_signature"))
    ):
        raise ConfigError("manifest is not a valid ready v2 manifest")
    audio = resolved.parent / str(manifest.get("audio", {}).get("filename", "track.flac"))
    if not audio.is_file() or sha256_file(audio) != manifest.get("hashes", {}).get("audio_sha256"):
        raise ConfigError("manifest audio hash does not match")
    record = {
        "schema_version": 1,
        "played_at_utc": _parse_time(played_at_utc),
        "track_id": manifest["track_id"],
        "manifest_sha256": sha256_file(resolved),
        "creative_signature": manifest["creative_signature"],
    }
    history_dir = output_root / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    lock_path = history_dir / "plays.lock"
    with lock_path.open("a+") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        try:
            descriptor = os.open(
                history_dir / "plays.jsonl", os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o640
            )
            try:
                os.write(descriptor, canonical_bytes(record) + b"\n")
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
    return {
        "status": "recorded",
        "track_id": record["track_id"],
        "played_at_utc": record["played_at_utc"],
    }
