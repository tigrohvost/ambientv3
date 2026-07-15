from __future__ import annotations

import json
import math
import re
import shutil
from pathlib import Path
from typing import Any

from ambientgen.errors import QAError
from ambientgen.loudness import parse_loudnorm
from ambientgen.process import ProcessTimeoutError, run_process


def _run(args: list[str], log: Path, timeout: float, home: Path) -> Any:
    try:
        return run_process(args, log, timeout_s=timeout, home=home)
    except ProcessTimeoutError as exc:
        raise QAError(str(exc), "QA_TIMEOUT") from exc


def _silence_intervals(text: str, duration: float) -> list[tuple[float, float]]:
    starts = [float(value) for value in re.findall(r"silence_start:\s*([0-9.]+)", text)]
    ends = [float(value) for value in re.findall(r"silence_end:\s*([0-9.]+)", text)]
    intervals: list[tuple[float, float]] = []
    for index, start in enumerate(starts):
        end = ends[index] if index < len(ends) else duration
        intervals.append((start, end))
    return intervals


def inspect_audio(
    audio: Path,
    requested_duration: float,
    content_end_s: float,
    master: dict[str, Any],
    work_dir: Path,
) -> tuple[dict[str, Any], dict[str, Any]]:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise QAError("ffmpeg/ffprobe not found", "DEPENDENCY_MISSING")
    timeout = max(60.0, requested_duration)
    results = []
    decode_log = work_dir / "qa-decode.log"
    result = _run(
        [ffmpeg, "-hide_banner", "-nostdin", "-v", "error", "-i", str(audio), "-f", "null", "-"],
        decode_log,
        timeout,
        work_dir,
    )
    results.append(result)
    if result.exit_code != 0:
        raise QAError("final audio does not decode", "AUDIO_DECODE_FAILED")

    probe_log = work_dir / "qa-probe.log"
    result = _run(
        [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(audio)],
        probe_log,
        timeout,
        work_dir,
    )
    results.append(result)
    if result.exit_code != 0:
        raise QAError("ffprobe failed", "AUDIO_PROBE_FAILED")
    try:
        probe = json.loads(probe_log.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise QAError("ffprobe returned invalid JSON", "AUDIO_PROBE_FAILED") from exc
    audio_streams = [
        stream for stream in probe.get("streams", []) if stream.get("codec_type") == "audio"
    ]
    if len(audio_streams) != 1:
        raise QAError("final file must contain exactly one audio stream", "AUDIO_FORMAT_INVALID")
    stream = audio_streams[0]
    if (
        stream.get("codec_name") != "flac"
        or int(stream.get("sample_rate", 0)) != 48000
        or int(stream.get("channels", 0)) != 2
    ):
        raise QAError("final audio must be stereo 48 kHz FLAC", "AUDIO_FORMAT_INVALID")
    duration = float(probe.get("format", {}).get("duration", stream.get("duration", 0)))
    if abs(duration - requested_duration) > 0.30:
        raise QAError(
            f"duration {duration:.3f}s differs from requested {requested_duration:.3f}s",
            "AUDIO_DURATION_INVALID",
        )
    if audio.stat().st_size <= 64 * 1024:
        raise QAError("final audio is unexpectedly small", "AUDIO_FILE_TOO_SMALL")

    loudness_log = work_dir / "qa-loudness.log"
    loudness_filter = (
        f"loudnorm=I={float(master['target_lufs'])}:"
        f"LRA={float(master['target_lra_lu'])}:"
        f"TP={float(master['true_peak_dbtp'])}:print_format=json"
    )
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-threads",
            "2",
            "-i",
            str(audio),
            "-af",
            loudness_filter,
            "-f",
            "null",
            "-",
        ],
        loudness_log,
        timeout,
        work_dir,
    )
    results.append(result)
    if result.exit_code != 0:
        raise QAError("final loudness analysis failed", "LOUDNESS_ANALYSIS_FAILED")
    loudness = parse_loudnorm(loudness_log.read_text(encoding="utf-8", errors="replace"))
    integrated = float(loudness["input_i"])
    true_peak = float(loudness["input_tp"])
    lra = float(loudness["input_lra"])
    if abs(integrated - float(master["target_lufs"])) > 0.8:
        raise QAError(
            f"integrated loudness {integrated:.2f} LUFS is outside target tolerance",
            "LOUDNESS_OUT_OF_RANGE",
        )
    if true_peak > float(master["true_peak_dbtp"]) + 0.2:
        raise QAError(f"true peak {true_peak:.2f} dBTP exceeds target", "TRUE_PEAK_TOO_HIGH")
    if not math.isfinite(lra):
        raise QAError("LRA is not finite", "LOUDNESS_NONFINITE")

    silence_log = work_dir / "qa-silence.log"
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-i",
            str(audio),
            "-af",
            "silencedetect=noise=-75dB:d=5",
            "-f",
            "null",
            "-",
        ],
        silence_log,
        timeout,
        work_dir,
    )
    results.append(result)
    if result.exit_code != 0:
        raise QAError("silence analysis failed", "SILENCE_ANALYSIS_FAILED")
    for start, end in _silence_intervals(
        silence_log.read_text(encoding="utf-8", errors="replace"), duration
    ):
        inside_start = max(start, 5.0)
        inside_end = min(end, content_end_s - 2.0)
        if inside_end - inside_start > 5.0:
            raise QAError(f"internal silence from {start:.2f}s to {end:.2f}s", "INTERNAL_SILENCE")

    stereo_log = work_dir / "qa-stereo.log"
    side_filter = "pan=mono|c0=c0-c1,volumedetect"
    result = _run(
        [
            ffmpeg,
            "-hide_banner",
            "-nostdin",
            "-i",
            str(audio),
            "-af",
            side_filter,
            "-f",
            "null",
            "-",
        ],
        stereo_log,
        timeout,
        work_dir,
    )
    results.append(result)
    if result.exit_code != 0:
        raise QAError("stereo analysis failed", "STEREO_ANALYSIS_FAILED")
    stereo_text = stereo_log.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"mean_volume:\s*(-?inf|-?[0-9.]+) dB", stereo_text, re.IGNORECASE)
    if not match or match.group(1).lower() in {"-inf", "inf"}:
        raise QAError("left and right channels are identical", "IDENTICAL_STEREO_CHANNELS")
    side_mean_db = float(match.group(1))
    warnings = ["LOW_STEREO_WIDTH"] if side_mean_db < -50.0 else []
    audio_info = {
        "filename": audio.name,
        "codec": "flac",
        "sample_rate": 48000,
        "channels": 2,
        "duration_s": round(duration, 6),
        "integrated_lufs": integrated,
        "true_peak_dbtp": true_peak,
        "lra_lu": lra,
        "size_bytes": audio.stat().st_size,
        "side_mean_db": side_mean_db,
    }
    process_info = {
        "wall_s": round(sum(item.wall_s for item in results), 6),
        "max_child_rss_kib": max(item.max_child_rss_kib for item in results),
        "warnings": warnings,
    }
    return audio_info, process_info
