from __future__ import annotations

import math
from collections.abc import Iterable, Sequence

SCALES: dict[str, tuple[int, ...]] = {
    "dorian": (0, 2, 3, 5, 7, 9, 10),
    "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11),
}

FUNCTION_DEGREES = {
    "dorian": {
        "home": (0,),
        "float": (6, 1),
        "color": (3,),
        "away": (5, 2),
        "suspend": (1, 4),
        "return": (6, 3, 0),
        "open_end": (3, 6, 1),
    },
    "aeolian": {
        "home": (0,),
        "float": (6, 3),
        "color": (5, 1),
        "away": (2, 4),
        "suspend": (3, 1),
        "return": (6, 3, 0),
        "open_end": (5, 6, 1),
    },
    "lydian": {
        "home": (0,),
        "float": (1, 4),
        "color": (1, 6),
        "away": (2, 5),
        "suspend": (4, 1),
        "return": (4, 1, 0),
        "open_end": (1, 4, 6),
    },
}

VOICINGS = {
    "open_fifth": (0, 4, 7),
    "sus2": (0, 1, 4, 7),
    "sus4": (0, 3, 4, 7),
    "add9": (0, 2, 4, 8),
    "quartal": (0, 3, 6, 9),
    "minor6": (0, 2, 4, 5, 7),
    "open_seventh": (0, 4, 6, 8),
    "dyad_pedal": (0, 4, 8),
    "cluster_high": (0, 7, 8, 9),
    "omit_third": (0, 4, 6, 8),
}


def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def midi_to_hz(midi: int | float) -> float:
    return 440.0 * math.pow(2.0, (float(midi) - 69.0) / 12.0)


def scale_midi(root_midi: int, mode: str, step: int) -> int:
    octave, degree = divmod(step, 7)
    return root_midi + 12 * octave + SCALES[mode][degree]


def fit_to_range(note: int, low: int, high: int) -> int:
    while note < low:
        note += 12
    while note > high:
        note -= 12
    return max(low, min(high, note))


def nearest_scale_note(note: int, root_midi: int, mode: str, low: int, high: int) -> int:
    candidates = [midi for midi in range(low, high + 1) if (midi - root_midi) % 12 in SCALES[mode]]
    return min(candidates, key=lambda value: (abs(value - note), value))


def voice_lead(targets: Sequence[int], previous: Sequence[int] | None) -> list[int]:
    if not previous:
        return list(targets)
    result: list[int] = []
    for index, target in enumerate(targets):
        anchor = previous[min(index, len(previous) - 1)]
        choices = (target - 24, target - 12, target, target + 12, target + 24)
        result.append(min(choices, key=lambda value: (abs(value - anchor), value)))
    return result


def normalized_contour(steps: Sequence[int]) -> list[int]:
    output: list[int] = []
    for left, right in zip(steps, steps[1:], strict=False):
        delta = right - left
        output.append(
            0
            if delta == 0
            else (1 if delta == 1 else 2)
            if delta > 0
            else (-1 if delta == -1 else -2)
        )
    return output


def normalized_rhythm(durations: Sequence[float]) -> list[int]:
    ticks = [round(value * 4) for value in durations]
    common = ticks[0]
    for value in ticks[1:]:
        common = math.gcd(common, value)
    return [value // max(common, 1) for value in ticks]


def bjorklund(steps: int, pulses: int) -> list[int]:
    if pulses <= 0:
        return [0] * steps
    if pulses >= steps:
        return [1] * steps
    pattern = [1 if (index * pulses) % steps < pulses else 0 for index in range(steps)]
    return pattern


def resample_piecewise(values: Sequence[tuple[float, float]], samples: int = 12) -> list[float]:
    result: list[float] = []
    for index in range(samples):
        point = (index + 0.5) / samples
        chosen = values[-1][1]
        for end, value in values:
            if point <= end + 1e-12:
                chosen = value
                break
        result.append(round(chosen, 3))
    return result


def finite_numbers(values: Iterable[float]) -> bool:
    return all(math.isfinite(value) for value in values)
