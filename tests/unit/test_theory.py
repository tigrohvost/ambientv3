from __future__ import annotations

from ambientgen.theory import (
    bjorklund,
    midi_to_hz,
    normalized_contour,
    normalized_rhythm,
    scale_midi,
)


def test_midi_frequency() -> None:
    assert midi_to_hz(69) == 440.0


def test_scale_midi_handles_negative_steps() -> None:
    assert scale_midi(50, "dorian", -1) == 48
    assert scale_midi(50, "dorian", 7) == 62


def test_bjorklund_has_requested_pulses() -> None:
    pattern = bjorklund(13, 5)
    assert len(pattern) == 13
    assert sum(pattern) == 5


def test_normalized_motif_signature() -> None:
    assert normalized_contour([0, 2, 4, 3, 1]) == [2, 2, -1, -2]
    assert normalized_rhythm([1.5, 0.5, 1.0, 2.0, 3.0]) == [3, 1, 2, 4, 6]
