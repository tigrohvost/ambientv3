from __future__ import annotations

from typing import Any

from ambientgen.theory import resample_piecewise


def build_creative_signature(config: dict[str, Any], plan: dict[str, Any]) -> dict[str, Any]:
    sections = plan["sections"]
    total = max(float(section["end_s"]) for section in sections)
    curves: dict[str, list[float]] = {}
    for axis in ("energy", "brightness", "motion", "space"):
        values = [
            (float(section["end_s"]) / total, float(section["controls"][axis]))
            for section in sections
        ]
        curves[axis] = resample_piecewise(values)
    motif = plan.get("motif_definition")
    rhythm = config["rhythm"]
    return {
        "schema_version": 1,
        "profile": config["profile"],
        "form": config["creative_direction"]["form"],
        "section_roles": [section["role"] for section in sections],
        "section_curve": curves,
        "mode": config["mode"],
        "root_pitch_class": int(config["root_midi"]) % 12,
        "harmony_route": list(config["harmony"]["route"]),
        "chord_palette": list(config["harmony"]["chord_palette"]),
        "pedal_policy": config["harmony"]["pedal_policy"],
        "motif_enabled": motif is not None,
        "motif_contour": motif["normalized_contour"] if motif else [],
        "motif_rhythm": motif["normalized_rhythm"] if motif else [],
        "motif_register": config.get("motif", {}).get("register") if motif else None,
        "motif_anchor": config.get("motif", {}).get("harmonic_anchor") if motif else None,
        "pulse_family": rhythm["pulse_family"],
        "pulse_cycle_steps": rhythm.get("cycle_steps"),
        "pulse_active_steps": rhythm.get("active_steps"),
        "palette_family": config["palette"]["family"],
        "palette_variation": config["palette"]["variation"],
        "signature_event": config["creative_direction"]["signature_event"],
    }
