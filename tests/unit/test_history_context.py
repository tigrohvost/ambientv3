from __future__ import annotations

from pathlib import Path

import pytest

from ambientgen.canonical import canonical_bytes, sha256_file
from ambientgen.composer import compose
from ambientgen.config import load_config
from ambientgen.context import build_context
from ambientgen.errors import ConfigError
from ambientgen.history import read_played, record_play

ROOT = Path(__file__).resolve().parents[2]


def _ready(tmp_path: Path) -> Path:
    loaded = load_config(ROOT / "presets" / "demo_melodic_orbit.json")
    signature = compose(loaded.effective, loaded.track_id)["creative_signature"]
    ready = tmp_path / "ready" / loaded.track_id
    ready.mkdir(parents=True)
    audio = ready / "track.flac"
    audio.write_bytes(b"fake-audio-for-history")
    manifest = {
        "schema_version": 2,
        "status": "ready",
        "track_id": loaded.track_id,
        "audio": {"filename": "track.flac"},
        "hashes": {"audio_sha256": sha256_file(audio)},
        "creative_signature": signature,
    }
    path = ready / "manifest.json"
    path.write_bytes(canonical_bytes(manifest))
    return path


def test_history_record_and_read(tmp_path: Path) -> None:
    manifest = _ready(tmp_path)
    result = record_play(manifest, tmp_path, "2026-07-13T12:00:00Z")
    assert result["status"] == "recorded"
    records, warnings = read_played(tmp_path)
    assert len(records) == 1
    assert warnings == []


def test_corrupt_history_line_skipped(tmp_path: Path) -> None:
    history = tmp_path / "history"
    history.mkdir()
    (history / "plays.jsonl").write_text("not json\n", encoding="utf-8")
    records, warnings = read_played(tmp_path)
    assert records == []
    assert warnings == ["HISTORY_LINE_SKIPPED"]


def test_manifest_outside_ready_rejected(tmp_path: Path) -> None:
    path = tmp_path / "manifest.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(ConfigError, match="inside"):
        record_play(path, tmp_path)


def test_empty_context_is_deterministic(tmp_path: Path) -> None:
    first = build_context(tmp_path)
    second = build_context(tmp_path)
    assert first == second
    assert first["history_count"] == 0
    assert len(first["recommendations"]["prefer_forms"]) == 3
