from __future__ import annotations

import pytest

from ambientgen.errors import ComposeError, NormalizeError
from ambientgen.loudness import parse_loudnorm
from ambientgen.score import event_to_score


def test_parse_last_loudnorm_report() -> None:
    text = (
        'noise {"x":1}\n'
        '{"input_i":"-21.0","input_tp":"-4.2","input_lra":"6.1",'
        '"input_thresh":"-31.0","target_offset":"0.2"}\n'
    )
    assert parse_loudnorm(text)["input_i"] == "-21.0"


def test_loudnorm_nonfinite_rejected() -> None:
    text = (
        '{"input_i":"-inf","input_tp":"-4.2","input_lra":"6.1",'
        '"input_thresh":"-31.0","target_offset":"0.2"}'
    )
    with pytest.raises(NormalizeError, match="not finite"):
        parse_loudnorm(text)


def test_score_rejects_string_fields() -> None:
    event = {
        "instrument": "master",
        "start_s": 0.0,
        "duration_s": 1.0,
        "params": {
            "reverb_feedback": "unsafe",
            "reverb_cutoff_hz": 8000,
            "delay_time_s": 0.5,
            "delay_feedback": 0.2,
            "wet_mix": 0.6,
            "master_gain": 0.8,
        },
    }
    with pytest.raises(ComposeError, match="nonnumeric"):
        event_to_score(event)
