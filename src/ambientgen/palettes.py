from __future__ import annotations

from typing import Any

PALETTE_DEFAULTS = {
    "warm_glass": {
        "drone": "hollow_fifth",
        "pad": "slow_triangle_cloud",
        "pulse": "muted_round_sequence",
        "melody": "breathy_low_index_fm",
        "shimmer": "soft_glass_partial",
        "texture": "filtered_air",
        "percussion": "soft_thump",
    },
    "dark_orbit": {
        "drone": "deep_sine_bloom",
        "pad": "dark_resonant_pad",
        "pulse": "subdued_fm_pulse",
        "melody": "muted_square_triangle",
        "shimmer": "dim_fm_star",
        "texture": "dark_room_tone",
        "percussion": "rounded_sub_drop",
    },
    "breathing_air": {
        "drone": "subharmonic_air",
        "pad": "quartal_breath",
        "pulse": "filtered_tone",
        "melody": "sine_breath",
        "shimmer": "air_chime",
        "texture": "slow_pink_breath",
        "percussion": "air_tick",
    },
    "soft_mineral": {
        "drone": "soft_detuned_reed",
        "pad": "mineral_cluster",
        "pulse": "soft_pluck",
        "melody": "inharmonic_soft_dual",
        "shimmer": "distant_bell",
        "texture": "soft_granular_like_noise",
        "percussion": "muted_wood_noise",
    },
    "distant_signal": {
        "drone": "dark_pulse_bed",
        "pad": "distant_strings",
        "pulse": "hollow_clickless_pulse",
        "melody": "resonant_air_tone",
        "shimmer": "dim_fm_star",
        "texture": "distant_static",
        "percussion": "rounded_sub_drop",
    },
    "deep_organic": {
        "drone": "deep_sine_bloom",
        "pad": "quartal_breath",
        "pulse": "filtered_tone",
        "melody": "sine_breath",
        "shimmer": "air_chime",
        "texture": "filtered_air",
        "percussion": "soft_thump",
    },
}

VARIANT_IDS = {
    "drone": {
        name: index
        for index, name in enumerate(
            (
                "hollow_fifth",
                "deep_sine_bloom",
                "soft_detuned_reed",
                "dark_pulse_bed",
                "subharmonic_air",
            )
        )
    },
    "pad": {
        name: index
        for index, name in enumerate(
            (
                "slow_triangle_cloud",
                "soft_saw_veil",
                "quartal_breath",
                "glass_fog",
                "mineral_cluster",
                "distant_strings",
                "dark_resonant_pad",
            )
        )
    },
    "pulse": {
        name: index
        for index, name in enumerate(
            (
                "muted_round_sequence",
                "soft_pluck",
                "filtered_tone",
                "hollow_clickless_pulse",
                "subdued_fm_pulse",
            )
        )
    },
    "melody": {
        name: index
        for index, name in enumerate(
            (
                "breathy_low_index_fm",
                "soft_triangle_lead",
                "sine_breath",
                "muted_square_triangle",
                "inharmonic_soft_dual",
                "resonant_air_tone",
            )
        )
    },
    "shimmer": {
        name: index
        for index, name in enumerate(
            ("soft_glass_partial", "distant_bell", "air_chime", "dim_fm_star")
        )
    },
    "texture": {
        name: index
        for index, name in enumerate(
            (
                "filtered_air",
                "slow_pink_breath",
                "distant_static",
                "soft_granular_like_noise",
                "dark_room_tone",
            )
        )
    },
    "percussion": {
        name: index
        for index, name in enumerate(
            ("soft_thump", "rounded_sub_drop", "air_tick", "muted_wood_noise")
        )
    },
}

FAMILY_BIASES = {
    "warm_glass": {"brightness": 0.03, "width": 0.05, "noise": 0.02, "delay": 0.02},
    "dark_orbit": {"brightness": -0.12, "width": -0.02, "noise": 0.01, "delay": 0.00},
    "breathing_air": {"brightness": -0.01, "width": 0.08, "noise": 0.14, "delay": 0.01},
    "soft_mineral": {"brightness": 0.06, "width": 0.02, "noise": 0.04, "delay": -0.02},
    "distant_signal": {"brightness": -0.06, "width": 0.10, "noise": 0.05, "delay": 0.12},
    "deep_organic": {"brightness": -0.08, "width": 0.04, "noise": 0.08, "delay": 0.02},
}

VARIATION_BIASES = (
    {
        "osc_mix": -0.08,
        "detune": -0.04,
        "attack": 0.06,
        "filter_motion": -0.03,
        "noise": 0.00,
        "width": -0.02,
    },
    {
        "osc_mix": 0.05,
        "detune": 0.03,
        "attack": -0.04,
        "filter_motion": 0.04,
        "noise": 0.03,
        "width": 0.01,
    },
    {
        "osc_mix": 0.11,
        "detune": -0.02,
        "attack": 0.08,
        "filter_motion": 0.07,
        "noise": -0.02,
        "width": 0.06,
    },
    {
        "osc_mix": -0.02,
        "detune": 0.08,
        "attack": -0.07,
        "filter_motion": -0.05,
        "noise": 0.07,
        "width": 0.04,
    },
)


def resolve_palette(config: dict[str, Any]) -> dict[str, Any]:
    family = str(config["family"])
    variation = int(config["variation"])
    effective = dict(PALETTE_DEFAULTS[family])
    effective.update(config.get("role_overrides", {}))
    return {
        "family": family,
        "variation": variation,
        "variants": effective,
        "variant_ids": {role: VARIANT_IDS[role][variant] for role, variant in effective.items()},
        "family_biases": FAMILY_BIASES[family],
        "variation_biases": VARIATION_BIASES[variation],
    }
