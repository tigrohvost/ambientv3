from __future__ import annotations

import math
from typing import Any

from ambientgen.errors import ComposeError

INSTRUMENT_NUMBERS = {
    "drone": 10,
    "pad": 20,
    "pulse": 30,
    "melody": 35,
    "shimmer": 40,
    "percussion": 50,
    "texture": 60,
    "master": 900,
}
PARAMETERS = {
    "drone": (
        "amp",
        "frequency_hz",
        "pan",
        "brightness",
        "reverb_send",
        "variant",
        "attack_s",
        "release_s",
        "variation",
    ),
    "pad": (
        "amp",
        "frequency_hz",
        "pan",
        "cutoff_hz",
        "reverb_send",
        "delay_send",
        "attack_s",
        "release_s",
        "variant",
        "variation",
    ),
    "pulse": (
        "amp",
        "frequency_hz",
        "pan",
        "cutoff_hz",
        "reverb_send",
        "delay_send",
        "variant",
        "variation",
    ),
    "melody": (
        "amp",
        "frequency_hz",
        "pan",
        "variant",
        "brightness",
        "vibrato_depth_cents",
        "vibrato_rate_hz",
        "breath_mix",
        "reverb_send",
        "delay_send",
        "attack_s",
        "release_s",
        "variation",
    ),
    "shimmer": (
        "amp",
        "frequency_hz",
        "pan",
        "fm_index",
        "reverb_send",
        "delay_send",
        "attack_s",
        "release_s",
        "variant",
        "variation",
    ),
    "percussion": ("amp", "variant", "pan", "reverb_send", "variation"),
    "texture": (
        "amp",
        "pan",
        "highpass_hz",
        "lowpass_hz",
        "reverb_send",
        "motion",
        "variant",
        "variation",
    ),
    "master": (
        "reverb_feedback",
        "reverb_cutoff_hz",
        "delay_time_s",
        "delay_feedback",
        "wet_mix",
        "master_gain",
    ),
}
INTEGER_PARAMS = {"variant", "variation"}


def _format(value: Any, integer: bool = False) -> str:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ComposeError(f"nonnumeric Csound p-field: {value!r}", "INVALID_SCORE_FIELD")
    number = float(value)
    if not math.isfinite(number):
        raise ComposeError("nonfinite Csound p-field", "INVALID_SCORE_FIELD")
    return str(int(round(number))) if integer else format(number, ".6f")


def event_to_score(event: dict[str, Any]) -> str:
    instrument = str(event["instrument"])
    params = event["params"]
    fields = [
        "i",
        str(INSTRUMENT_NUMBERS[instrument]),
        _format(event["start_s"]),
        _format(event["duration_s"]),
    ]
    for name in PARAMETERS[instrument]:
        if name not in params:
            raise ComposeError(f"missing {instrument} p-field {name}", "INVALID_SCORE_FIELD")
        fields.append(_format(params[name], name in INTEGER_PARAMS))
    return " ".join(fields)


def build_score(events: list[dict[str, Any]]) -> str:
    lines = ["i 1 0.000000 0.001000"]
    lines.extend(event_to_score(event) for event in events)
    lines.append("e")
    return "\n".join(lines)
