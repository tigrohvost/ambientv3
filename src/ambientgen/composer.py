from __future__ import annotations

from typing import Any

from ambientgen.composer_v2 import compose_v2

PROFILE_ENERGY = {
    "cosmic_pulse": (0.15, 0.45, 0.75, 0.22),
    "organic_space": (0.18, 0.32, 0.48, 0.16),
}


def _v1_as_internal_v2(config: dict[str, Any]) -> dict[str, Any]:
    controls = config["controls"]
    energies = [
        max(0.05, min(0.95, value * (0.65 + 0.7 * float(controls["density"]))))
        for value in PROFILE_ENERGY[str(config["profile"])]
    ]
    pulse_active = float(controls["pulse"]) >= 0.04
    section_defs = (
        ("intro", "emergence", 0.20, "drone", "absent", "hold", "absent"),
        (
            "develop",
            "establish",
            0.35,
            "pad",
            "sparse" if pulse_active else "absent",
            "normal",
            "rare",
        ),
        (
            "peak",
            "reveal",
            0.27,
            "pulse" if pulse_active else "pad",
            "base" if pulse_active else "absent",
            "normal",
            "soft",
        ),
        ("outro", "dissolve", 0.18, "texture", "absent", "slow", "absent"),
    )
    sections = []
    for index, (identifier, role, weight, focus, pulse, harmony, percussion) in enumerate(
        section_defs
    ):
        sections.append(
            {
                "id": identifier,
                "role": role,
                "weight": weight,
                "energy": energies[index],
                "brightness": max(
                    0.05, min(0.85, float(controls["brightness"]) * (0.72 + index * 0.08))
                ),
                "motion": max(0.05, min(0.8, float(controls["motion"]) * (0.72 + index * 0.09))),
                "space": max(
                    0.4, min(1.0, float(controls["space"]) + (0.07 if index in {0, 3} else -0.04))
                ),
                "focus": focus,
                "melody_action": "absent",
                "pulse_action": pulse,
                "harmony_action": harmony,
                "percussion_action": percussion
                if float(controls["percussion"]) >= 0.01
                else "absent",
            }
        )
    route = ["home", "float", "color", "away", "return"]
    if config["profile"] == "organic_space":
        route = ["home", "color", "suspend", "float", "open_end"]
    return {
        "schema_version": 2,
        "seed": config["seed"],
        "duration_s": config["duration_s"],
        "profile": config["profile"],
        "bpm": config["bpm"],
        "root_midi": config["root_midi"],
        "mode": config["mode"],
        "creative_direction": {
            "form": "slow_bloom",
            "character": ["serene"],
            "melodic_presence": 0.0,
            "continuity": 0.78,
            "surprise": 0.12,
            "signature_event": "none",
        },
        "sections": sections,
        "harmony": {
            "route": route,
            "chord_palette": ["open_fifth", "sus2", "add9", "quartal"],
            "pedal_policy": "mostly_tonic",
            "cadence": "open" if route[-1] == "open_end" else "home",
            "harmonic_motion": max(0.05, min(0.75, float(controls["motion"]))),
            "color_note_probability": 0.0,
            "voicing_spread": 0.72,
        },
        "rhythm": {
            "pulse_family": "sparse_8" if pulse_active else "none",
            "cycle_steps": 8 if pulse_active else 1,
            "active_steps": 2 if pulse_active else 0,
            "step_division": "eighth",
            "mutation_rate": 0.08,
            "humanize_ms": 18,
            "accent_rotation": True,
            "swing": 0.02,
        },
        "palette": {
            "family": "warm_glass" if config["profile"] == "cosmic_pulse" else "deep_organic",
            "variation": int(config["seed"]) % 4,
        },
        "master": config["master"],
    }


def compose(
    config: dict[str, Any], track_id: str, warnings: tuple[str, ...] = ()
) -> dict[str, Any]:
    if config["schema_version"] == 2:
        return compose_v2(config, track_id, warnings)
    internal = _v1_as_internal_v2(config)
    plan = compose_v2(internal, track_id, warnings)
    plan["schema_version"] = 1
    plan.pop("creative_signature", None)
    plan.pop("signature_event", None)
    plan.pop("motif_definition", None)
    plan.pop("motif_instances", None)
    plan.pop("effective_palette", None)
    plan.pop("applied_character_biases", None)
    return plan
