#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from ambientgen.canonical import canonical_bytes, sha256_file  # noqa: E402
from ambientgen.config import load_config  # noqa: E402
from ambientgen.evaluation import evaluate_loaded  # noqa: E402
from ambientgen.pipeline import generate_loaded  # noqa: E402
from ambientgen.process import sanitized_environment  # noqa: E402

PRESETS = (
    ("01_quiet_meridian", ROOT / "presets" / "demo_melodic_orbit.json"),
    ("02_breathing_canopy", ROOT / "presets" / "demo_organic_cloud.json"),
    ("03_signal_tides", ROOT / "presets" / "demo_two_waves_signal.json"),
)


def _probe(path: Path) -> dict[str, object]:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        shell=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
        env=sanitized_environment(ROOT),
    )
    if result.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {result.stderr}")
    return json.loads(result.stdout)


def main() -> int:
    os.umask(0o027)
    force = "--force" in sys.argv[1:]
    output_root = ROOT / "var" / "demo"
    export_root = ROOT / "demo_tracks"
    export_root.mkdir(parents=True, exist_ok=True)
    entries = []
    for slug, config_path in PRESETS:
        loaded = load_config(config_path)
        evaluation, novelty = evaluate_loaded(
            loaded, output_root, history_limit=24, min_novelty=0.38
        )
        if evaluation["status"] == "reject":
            raise RuntimeError(f"{config_path.name} rejected: {evaluation['novelty']}")
        novelty["enforced"] = True
        generated = generate_loaded(loaded, output_root, novelty=novelty, force=force)
        source = Path(generated["audio_path"])
        target = export_root / f"{slug}.mp3"
        command = [
            "ffmpeg",
            "-hide_banner",
            "-nostdin",
            "-y",
            "-threads",
            "2",
            "-i",
            str(source),
            "-map_metadata",
            "-1",
            "-metadata",
            f"title={loaded.effective['title']}",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-write_xing",
            "1",
            str(target),
        ]
        converted = subprocess.run(
            command,
            shell=False,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            timeout=300,
            check=False,
            env=sanitized_environment(ROOT),
        )
        if converted.returncode != 0:
            raise RuntimeError(f"MP3 conversion failed: {converted.stderr}")
        probe = _probe(target)
        streams = [item for item in probe["streams"] if item.get("codec_type") == "audio"]
        if (
            len(streams) != 1
            or streams[0].get("codec_name") != "mp3"
            or int(streams[0].get("channels", 0)) != 2
        ):
            raise RuntimeError(f"invalid MP3 export: {target}")
        manifest = json.loads(Path(generated["manifest_path"]).read_text(encoding="utf-8"))
        entries.append(
            {
                "title": loaded.effective["title"],
                "track_id": loaded.track_id,
                "preset": str(config_path.relative_to(ROOT)),
                "mp3": str(target.relative_to(ROOT)),
                "sha256": sha256_file(target),
                "size_bytes": target.stat().st_size,
                "codec": "mp3",
                "bitrate_kbps": 160,
                "sample_rate": int(streams[0]["sample_rate"]),
                "channels": int(streams[0]["channels"]),
                "duration_s": round(float(probe["format"]["duration"]), 3),
                "creative_signature": manifest["creative_signature"],
                "audio_qa": manifest["audio"],
            }
        )
    result = {
        "schema_version": 1,
        "created_at_utc": datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "tracks": entries,
    }
    manifest_path = export_root / "manifest.json"
    manifest_path.write_bytes(canonical_bytes(result) + b"\n")
    sys.stdout.buffer.write(
        canonical_bytes({"status": "ready", "tracks": entries, "manifest_path": str(manifest_path)})
        + b"\n"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
