from __future__ import annotations

import math
from typing import Any


def content_end(duration_s: float) -> float:
    tail_s = max(6.0, min(15.0, duration_s * 0.08))
    return duration_s - tail_s


def allocate_sections(config: dict[str, Any]) -> list[dict[str, Any]]:
    duration = float(config["duration_s"])
    bpm = float(config["bpm"])
    beat_s = 60.0 / bpm
    bar_s = beat_s * 4.0
    end_s = content_end(duration)
    full_bars = max(len(config["sections"]), math.floor(end_s / bar_s))
    grid = 1 if duration < 90 else 2 if duration < 180 else 4
    total_units = max(len(config["sections"]), full_bars // grid)
    sections = config["sections"]
    weight_total = sum(float(section["weight"]) for section in sections)
    weights = [float(section["weight"]) / weight_total for section in sections]
    remaining = total_units - len(sections)
    raw_extra = [remaining * weight for weight in weights]
    extras = [math.floor(value) for value in raw_extra]
    leftover = remaining - sum(extras)
    order = sorted(
        range(len(sections)), key=lambda index: (-(raw_extra[index] - extras[index]), index)
    )
    for index in order[:leftover]:
        extras[index] += 1
    start_bar = 0
    result: list[dict[str, Any]] = []
    for index, (section, extra, normalized) in enumerate(
        zip(sections, extras, weights, strict=True)
    ):
        bars = (1 + extra) * grid
        start_s = start_bar * bar_s
        actual_end_s = min(end_s, (start_bar + bars) * bar_s)
        if index == len(sections) - 1:
            actual_end_s = end_s
        result.append(
            {
                "id": section["id"],
                "role": section["role"],
                "requested_weight": round(float(section["weight"]), 6),
                "normalized_weight": round(normalized, 6),
                "start_bar": start_bar,
                "bars": bars,
                "start_beat": start_bar * 4,
                "end_beat": (start_bar + bars) * 4,
                "start_s": round(start_s, 6),
                "end_s": round(actual_end_s, 6),
                "controls": {
                    axis: float(section[axis])
                    for axis in ("energy", "brightness", "motion", "space")
                },
                "focus": section["focus"],
                "actions": {
                    "melody": section["melody_action"],
                    "pulse": section["pulse_action"],
                    "harmony": section["harmony_action"],
                    "percussion": section["percussion_action"],
                },
            }
        )
        start_bar += bars
    return result
