from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def effective_audio_config(config: dict[str, Any]) -> dict[str, Any]:
    ignored = {"title"}
    if config.get("schema_version") == 2:
        ignored.add("editorial_note")
    return {key: value for key, value in config.items() if key not in ignored}


def track_identity(config: dict[str, Any]) -> tuple[str, str]:
    digest = sha256_bytes(canonical_bytes(effective_audio_config(config)))
    prefix = "ar2" if config["schema_version"] == 2 else "ar1"
    return f"{prefix}-{config['seed']}-{digest[:10]}", digest
