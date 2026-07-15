from __future__ import annotations

from typing import Any

from ambientgen.errors import ComposeError
from ambientgen.rng import rng_for


def realize_signature(
    config: dict[str, Any],
    sections: list[dict[str, Any]],
    harmony: list[dict[str, Any]],
    motif_instances: list[dict[str, Any]],
) -> dict[str, Any]:
    event_type = str(config["creative_direction"]["signature_event"])
    if event_type == "none":
        return {"type": "none", "start_s": 0.0, "end_s": 0.0, "section_id": None, "parameters": {}}
    bar_s = 240.0 / float(config["bpm"])
    rng = rng_for(int(config["seed"]), "signature-event")
    section = sections[len(sections) // 2]
    parameters: dict[str, Any] = {}
    if event_type == "motif_reveal":
        full = [item for item in motif_instances if item["action"] == "full"]
        if not full:
            raise ComposeError(
                "motif_reveal has no full motif instance", "SIGNATURE_EVENT_NOT_REALIZED"
            )
        instance = full[0]
        section = next(item for item in sections if item["id"] == instance["section_id"])
        start = float(instance["start_s"])
        end = max(float(note["start_s"]) + float(note["duration_s"]) for note in instance["notes"])
        parameters = {"first_full_motif": True}
    elif event_type == "texture_exposure":
        candidates = [
            item for item in sections if item["focus"] == "texture" or item["role"] == "suspension"
        ]
        section = candidates[0] if candidates else section
        start = float(section["start_s"]) + bar_s
        end = min(float(section["end_s"]), start + 2 * bar_s)
        parameters = {"pad_gain_db": -24.0, "tonal_layers_reduced": True}
    elif event_type == "near_silence":
        candidates = [item for item in sections if item["role"] == "suspension"]
        section = candidates[0] if candidates else section
        start = float(section["start_s"]) + bar_s
        end = min(float(section["end_s"]), start + rng.choice((1, 2)) * bar_s)
        parameters = {"pad_gain_db": -24.0, "pulse_muted": True, "texture_floor": True}
    elif event_type == "register_lift":
        section = sections[max(len(sections) // 2, len(sections) - 2)]
        start, end = float(section["start_s"]), float(section["end_s"])
        parameters = {"scale_steps": 7, "bass_unchanged": True}
    elif event_type == "pulse_dissolve":
        candidates = [item for item in sections if item["actions"]["pulse"] in {"dissolve", "fade"}]
        section = candidates[0] if candidates else sections[-2]
        start, end = float(section["start_s"]), float(section["end_s"])
        parameters = {"onset_reduction": 0.65, "wet_increase": 0.20}
    elif event_type == "harmonic_freeze":
        block = harmony[len(harmony) // 2]
        section = next(item for item in sections if item["id"] == block["section_id"])
        start = float(block["start_s"])
        factor = round(rng.uniform(1.75, 2.25), 3)
        end = min(float(section["end_s"]), start + float(block["duration_s"]) * factor)
        block["signature_duration_multiplier"] = factor
        parameters = {"duration_multiplier": factor, "density_reduced_first_half": True}
    elif event_type == "modal_color":
        section = next(
            (item for item in sections if item["actions"]["harmony"] == "color"), section
        )
        start = float(section["start_s"]) + 0.55 * (
            float(section["end_s"]) - float(section["start_s"])
        )
        end = start + min(1.0, bar_s / 4)
        parameters = {"semitone_offset": rng.choice((-1, 1)), "is_color_note": True}
    elif event_type == "drone_change":
        start, end = float(section["start_s"]), float(section["end_s"])
        parameters = {
            "pedal_scale_degree": rng.choice((3, 4)),
            "returns_to_tonic": config["harmony"]["cadence"] == "home",
        }
    elif event_type == "false_return":
        section = next(item for item in sections if item["role"] == "return")
        start = float(section["start_s"])
        end = min(float(section["end_s"]), start + 2 * bar_s)
        parameters = {"home_like_degree": 6, "non_tonic": True}
    elif event_type == "space_bloom":
        candidates = [item for item in sections if float(item["controls"]["space"]) <= 0.85]
        section = max(candidates, key=lambda item: float(item["controls"]["energy"]))
        start = float(section["start_s"]) + 0.45 * (
            float(section["end_s"]) - float(section["start_s"])
        )
        end = min(float(section["end_s"]), start + 2 * bar_s)
        parameters = {"send_increase": round(rng.uniform(0.18, 0.28), 3), "dry_reduction": 0.08}
    else:
        start, end = float(section["start_s"]), float(section["end_s"])
    return {
        "type": event_type,
        "start_s": round(start, 6),
        "end_s": round(end, 6),
        "section_id": section["id"],
        "parameters": parameters,
    }
