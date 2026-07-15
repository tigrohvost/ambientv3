from __future__ import annotations

from ambientgen.theory import clamp

CHARACTER_BIASES: dict[str, dict[str, float]] = {
    "weightless": {"register": 0.10, "drone_amp": -0.06, "pulse_amp": -0.05, "width": 0.08},
    "wistful": {"descending_answer": 0.16, "melody_release": 0.10},
    "luminous": {"brightness": 0.07, "shimmer_rate": 0.15, "register": 0.06},
    "earthy": {"noise_blend": 0.10, "register": -0.07, "cutoff": -0.07},
    "mysterious": {"float_bias": 0.10, "exact_recurrence": -0.08, "space": 0.04},
    "serene": {"motion": -0.08, "mutation": -0.05, "attack": 0.12},
    "distant": {"dry": -0.10, "space": 0.08, "cutoff": -0.05},
    "restless": {"motion": 0.08, "mutation": 0.06, "humanize_ms": 8.0},
    "tender": {"melody_amp": -0.08, "pulse_amp": -0.08, "chord_landing": 0.10},
    "austere": {"layer_count": -1.0, "open_voicing": 0.14, "shimmer_rate": -0.18},
    "nocturnal": {"brightness": -0.08, "register": -0.06, "dark_variant": 0.12},
    "expansive": {"voicing_spread": 0.10, "width": 0.06, "block_length": 0.12},
}


def combine_biases(tags: list[str]) -> dict[str, float]:
    combined: dict[str, float] = {}
    for tag in tags:
        for key, amount in CHARACTER_BIASES[tag].items():
            combined[key] = combined.get(key, 0.0) + amount
    return {key: round(clamp(value, -1.0, 1.0), 6) for key, value in sorted(combined.items())}
