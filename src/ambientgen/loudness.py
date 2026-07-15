from __future__ import annotations

import json
import math
import shutil
from pathlib import Path
from typing import Any

from ambientgen.errors import NormalizeError
from ambientgen.process import ProcessTimeoutError, run_process

LOUDNESS_KEYS = {"input_i", "input_tp", "input_lra", "input_thresh", "target_offset"}


def parse_loudnorm(text: str) -> dict[str, Any]:
    decoder = json.JSONDecoder()
    matches: list[dict[str, Any]] = []
    for index, character in enumerate(text):
        if character != "{":
            continue
        try:
            value, _end = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and value.keys() >= LOUDNESS_KEYS:
            matches.append(value)
    if not matches:
        raise NormalizeError("no valid loudnorm JSON report found", "LOUDNORM_REPORT_MISSING")
    report = matches[-1]
    for key in LOUDNESS_KEYS:
        try:
            number = float(report[key])
        except (TypeError, ValueError) as exc:
            raise NormalizeError(f"loudnorm {key} is not finite", "LOUDNORM_NONFINITE") from exc
        if not math.isfinite(number):
            raise NormalizeError(f"loudnorm {key} is not finite", "LOUDNORM_NONFINITE")
    return report


def _fmt(value: Any) -> str:
    return format(float(value), ".6f")


def normalize(
    premaster: Path,
    output: Path,
    master: dict[str, Any],
    work_dir: Path,
    duration_s: float,
) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise NormalizeError("ffmpeg not found", "DEPENDENCY_MISSING")
    target_i = float(master["target_lufs"])
    target_lra = float(master["target_lra_lu"])
    target_tp = float(master["true_peak_dbtp"])
    pass1_log = work_dir / "ffmpeg-pass1.log"
    timeout = max(90.0, duration_s * 2.0)
    pass1_filter = f"loudnorm=I={target_i}:LRA={target_lra}:TP={target_tp}:print_format=json"
    try:
        first = run_process(
            [
                ffmpeg,
                "-hide_banner",
                "-nostdin",
                "-threads",
                "2",
                "-i",
                str(premaster),
                "-af",
                pass1_filter,
                "-f",
                "null",
                "-",
            ],
            pass1_log,
            timeout_s=timeout,
            home=work_dir,
        )
    except ProcessTimeoutError as exc:
        raise NormalizeError(str(exc), "NORMALIZATION_TIMEOUT") from exc
    if first.exit_code != 0:
        raise NormalizeError(f"ffmpeg loudnorm pass 1 exited with {first.exit_code}")
    measured = parse_loudnorm(pass1_log.read_text(encoding="utf-8", errors="replace"))
    filter_graph = (
        f"loudnorm=I={target_i}:LRA={target_lra}:TP={target_tp}:"
        f"measured_I={_fmt(measured['input_i'])}:measured_LRA={_fmt(measured['input_lra'])}:"
        f"measured_TP={_fmt(measured['input_tp'])}:measured_thresh={_fmt(measured['input_thresh'])}:"
        f"offset={_fmt(measured['target_offset'])}:linear=true:print_format=json,aresample=48000"
    )
    pass2_log = work_dir / "ffmpeg-pass2.log"
    try:
        second = run_process(
            [
                ffmpeg,
                "-hide_banner",
                "-nostdin",
                "-y",
                "-threads",
                "2",
                "-filter_threads",
                "2",
                "-i",
                str(premaster),
                "-af",
                filter_graph,
                "-c:a",
                "flac",
                "-compression_level",
                "5",
                "-ar",
                "48000",
                "-ac",
                "2",
                str(output),
            ],
            pass2_log,
            timeout_s=timeout,
            home=work_dir,
        )
    except ProcessTimeoutError as exc:
        raise NormalizeError(str(exc), "NORMALIZATION_TIMEOUT") from exc
    if second.exit_code != 0 or not output.is_file():
        raise NormalizeError(f"ffmpeg loudnorm pass 2 exited with {second.exit_code}")
    output_report = parse_loudnorm(pass2_log.read_text(encoding="utf-8", errors="replace"))
    normalization_type = str(output_report.get("normalization_type", "unknown")).lower()
    return {
        "wall_s": round(first.wall_s + second.wall_s, 6),
        "max_child_rss_kib": max(first.max_child_rss_kib, second.max_child_rss_kib),
        "input_report": measured,
        "output_report": output_report,
        "normalization_type": normalization_type,
        "warnings": ["LOUDNORM_DYNAMIC_FALLBACK"] if normalization_type == "dynamic" else [],
    }
