"""Rain Radio adapter for AmbientGen v2.

The core composer remains an offline, deterministic renderer.  This module is
the deliberately small bridge to Rain's existing radio pool: it translates the
persisted five-axis mood and optional high-level composition intent into a
strict v2 blueprint, renders through the normal pipeline, and exports one MP3.

It intentionally does not implement HTTP or TTS.  Those contracts already live
in Rain Radio and stay independent, so Rain can still speak over the music even
while a new track is being rendered.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from ambientgen.config import load_config_value
from ambientgen.evaluation import evaluate_loaded
from ambientgen.history import record_play
from ambientgen.pipeline import generate_loaded
from ambientgen.process import sanitized_environment

MOOD_AXES = ("energy", "brightness", "density", "glitch", "warmth")
RADIO_FORMS = ("orbit_return", "harmonic_cloud", "two_waves")
PALETTES = (
    "warm_glass",
    "dark_orbit",
    "breathing_air",
    "soft_mineral",
    "distant_signal",
    "deep_organic",
)
PULSE_SPECS: dict[str, tuple[int | None, int | None]] = {
    "none": (1, 0),
    "sparse_8": (8, 2),
    "euclidean_3_8": (8, 3),
    "euclidean_5_13": (13, 5),
    "asymmetric_7": (7, 3),
    "broken_arpeggio": (7, 3),
    "long_short_cycle": (9, 4),
    "offbeat_echo": (8, 3),
    "free_low_trigger": (None, None),
}
STYLE_FORM = {
    "organic_lullaby_console": "harmonic_cloud",
    "psybient_bell_melody": "two_waves",
    "console_theme_ambient": "orbit_return",
}
NOTE_TO_PC = {
    "c": 0,
    "c#": 1,
    "db": 1,
    "d": 2,
    "d#": 3,
    "eb": 3,
    "e": 4,
    "f": 5,
    "f#": 6,
    "gb": 6,
    "g": 7,
    "g#": 8,
    "ab": 8,
    "a": 9,
    "a#": 10,
    "bb": 10,
    "b": 11,
}
PC_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")


def _clip(value: Any, low: float = 0.0, high: float = 1.0, default: float = 0.5) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _integer(value: Any, low: int, high: int, default: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        number = default
    return max(low, min(high, number))


def _intent(preset: Any) -> Any:
    return getattr(preset, "generation_intent", None)


def _mood_from_preset(preset: Any) -> dict[str, float]:
    intent = _intent(preset)
    if intent is not None:
        raw = dict(getattr(intent, "requested_mood", {}) or {})
    else:
        raw = dict(getattr(preset, "requested_mood", {}) or {})
    fallback = {
        "energy": _clip(getattr(preset, "sidechain", 0.35)),
        "brightness": _clip((float(getattr(preset, "cutoff", 3200.0)) - 1800.0) / 3600.0),
        "density": _clip(getattr(preset, "melody_density", 0.5)),
        "glitch": _clip(getattr(preset, "glitch_aggressive", 0.25)),
        "warmth": _clip(getattr(preset, "pad_gain", 1.0) - 0.25),
    }
    return {axis: _clip(raw.get(axis, fallback[axis])) for axis in MOOD_AXES}


def _request_from_preset(preset: Any) -> dict[str, Any]:
    request = getattr(preset, "ambientgen_request", None)
    return copy.deepcopy(request) if isinstance(request, dict) else {}


def _style_from_preset(preset: Any, request: dict[str, Any]) -> str | None:
    if str(request.get("style") or "") in STYLE_FORM:
        return str(request["style"])
    intent = _intent(preset)
    control = getattr(intent, "control", None)
    forced = getattr(control, "style_force", None)
    if forced in STYLE_FORM:
        return str(forced)
    return None


def _root_midi(value: Any, seed: int, fallback: int = 45) -> int:
    if isinstance(value, str):
        pc = NOTE_TO_PC.get(value.strip().lower())
        if pc is not None:
            # Keep the roots in a warm low-mid register while covering every key.
            return 36 + pc + (12 if pc < 5 else 0)
    if value is not None:
        return _integer(value, 36, 59, fallback)
    roots = (38, 40, 41, 43, 45, 47, 50, 52, 55)
    return roots[seed % len(roots)]


def _characters(mood: dict[str, float]) -> list[str]:
    result = ["earthy" if mood["warmth"] >= 0.62 else "weightless"]
    if mood["brightness"] >= 0.62:
        result.append("luminous")
    elif mood["brightness"] <= 0.34:
        result.append("nocturnal")
    else:
        result.append("distant")
    if mood["energy"] >= 0.68:
        result.append("restless")
    elif mood["energy"] <= 0.42:
        result.append("serene")
    else:
        result.append("mysterious")
    return result


def _orbit_template() -> dict[str, Any]:
    return {
        "creative_direction": {
            "form": "orbit_return",
            "character": ["weightless", "wistful", "luminous"],
            "melodic_presence": 0.58,
            "continuity": 0.82,
            "surprise": 0.24,
            "signature_event": "motif_reveal",
        },
        "sections": [
            {
                "id": "emergence",
                "role": "emergence",
                "weight": 0.16,
                "energy": 0.12,
                "brightness": 0.20,
                "motion": 0.14,
                "space": 0.90,
                "focus": "drone",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "hold",
                "percussion_action": "absent",
            },
            {
                "id": "establish",
                "role": "establish",
                "weight": 0.22,
                "energy": 0.31,
                "brightness": 0.34,
                "motion": 0.26,
                "space": 0.80,
                "focus": "pad",
                "melody_action": "fragment_head",
                "pulse_action": "sparse",
                "harmony_action": "slow",
                "percussion_action": "rare",
            },
            {
                "id": "wander",
                "role": "wander",
                "weight": 0.23,
                "energy": 0.47,
                "brightness": 0.41,
                "motion": 0.48,
                "space": 0.73,
                "focus": "pulse",
                "melody_action": "answer",
                "pulse_action": "asymmetric",
                "harmony_action": "depart",
                "percussion_action": "soft",
            },
            {
                "id": "reveal",
                "role": "reveal",
                "weight": 0.22,
                "energy": 0.66,
                "brightness": 0.57,
                "motion": 0.39,
                "space": 0.78,
                "focus": "melody",
                "melody_action": "full",
                "pulse_action": "broken_arpeggio",
                "harmony_action": "color",
                "percussion_action": "soft",
            },
            {
                "id": "return",
                "role": "return",
                "weight": 0.17,
                "energy": 0.25,
                "brightness": 0.38,
                "motion": 0.19,
                "space": 0.92,
                "focus": "balanced",
                "melody_action": "augmented",
                "pulse_action": "fade",
                "harmony_action": "return",
                "percussion_action": "fade",
            },
        ],
        "harmony": {
            "route": ["home", "float", "color", "away", "suspend", "return", "open_end"],
            "chord_palette": ["sus2", "add9", "quartal", "minor6"],
            "pedal_policy": "mostly_tonic",
            "cadence": "open",
            "harmonic_motion": 0.34,
            "color_note_probability": 0.05,
            "voicing_spread": 0.78,
        },
        "motif": {
            "scale_steps": [0, 2, 4, 3, 1],
            "durations_beats": [1.5, 0.5, 1.0, 2.0, 3.0],
            "register": "upper_mid",
            "character": "breathing",
            "recurrence": 0.68,
            "transformations": ["fragment", "answer_phrase", "diatonic_transpose", "augmentation"],
            "harmonic_anchor": "chord_tones",
        },
        "rhythm": {
            "pulse_family": "asymmetric_7",
            "cycle_steps": 7,
            "active_steps": 3,
            "step_division": "eighth",
            "mutation_rate": 0.18,
            "humanize_ms": 24,
            "accent_rotation": True,
            "swing": 0.03,
        },
        "palette": {
            "family": "warm_glass",
            "variation": 2,
            "role_overrides": {"melody": "breathy_low_index_fm", "texture": "filtered_air"},
        },
    }


def _cloud_template() -> dict[str, Any]:
    return {
        "creative_direction": {
            "form": "harmonic_cloud",
            "character": ["earthy", "distant", "serene"],
            "melodic_presence": 0.08,
            "continuity": 0.90,
            "surprise": 0.18,
            "signature_event": "texture_exposure",
        },
        "sections": [
            {
                "id": "air_entry",
                "role": "emergence",
                "weight": 0.18,
                "energy": 0.13,
                "brightness": 0.46,
                "motion": 0.10,
                "space": 0.94,
                "focus": "texture",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "slow",
                "percussion_action": "absent",
            },
            {
                "id": "mineral_field",
                "role": "establish",
                "weight": 0.22,
                "energy": 0.28,
                "brightness": 0.58,
                "motion": 0.19,
                "space": 0.84,
                "focus": "pad",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "color",
                "percussion_action": "rare",
            },
            {
                "id": "open_breath",
                "role": "suspension",
                "weight": 0.25,
                "energy": 0.12,
                "brightness": 0.31,
                "motion": 0.07,
                "space": 0.98,
                "focus": "texture",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "hold",
                "percussion_action": "absent",
            },
            {
                "id": "high_cloud",
                "role": "wander",
                "weight": 0.22,
                "energy": 0.34,
                "brightness": 0.63,
                "motion": 0.25,
                "space": 0.88,
                "focus": "pad",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "depart",
                "percussion_action": "rare",
            },
            {
                "id": "air_coda",
                "role": "coda",
                "weight": 0.13,
                "energy": 0.17,
                "brightness": 0.39,
                "motion": 0.09,
                "space": 0.97,
                "focus": "drone",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "open",
                "percussion_action": "absent",
            },
        ],
        "harmony": {
            "route": ["float", "suspend", "color", "away", "float", "open_end"],
            "chord_palette": ["dyad_pedal", "quartal", "cluster_high", "omit_third"],
            "pedal_policy": "sectional",
            "cadence": "fade_unresolved",
            "harmonic_motion": 0.16,
            "color_note_probability": 0.02,
            "voicing_spread": 0.93,
        },
        "rhythm": {
            "pulse_family": "none",
            "cycle_steps": 1,
            "active_steps": 0,
            "step_division": "quarter",
            "mutation_rate": 0.0,
            "humanize_ms": 32,
            "accent_rotation": False,
            "swing": 0.0,
        },
        "palette": {
            "family": "breathing_air",
            "variation": 1,
            "role_overrides": {"pad": "glass_fog"},
        },
    }


def _waves_template() -> dict[str, Any]:
    return {
        "creative_direction": {
            "form": "two_waves",
            "character": ["nocturnal", "restless", "mysterious"],
            "melodic_presence": 0.43,
            "continuity": 0.69,
            "surprise": 0.30,
            "signature_event": "pulse_dissolve",
        },
        "sections": [
            {
                "id": "dark_entry",
                "role": "emergence",
                "weight": 0.14,
                "energy": 0.14,
                "brightness": 0.22,
                "motion": 0.18,
                "space": 0.91,
                "focus": "drone",
                "melody_action": "absent",
                "pulse_action": "absent",
                "harmony_action": "hold",
                "percussion_action": "absent",
            },
            {
                "id": "first_tide",
                "role": "establish",
                "weight": 0.22,
                "energy": 0.58,
                "brightness": 0.36,
                "motion": 0.55,
                "space": 0.69,
                "focus": "pulse",
                "melody_action": "hint",
                "pulse_action": "base",
                "harmony_action": "color",
                "percussion_action": "soft",
            },
            {
                "id": "signal_gap",
                "role": "suspension",
                "weight": 0.18,
                "energy": 0.19,
                "brightness": 0.28,
                "motion": 0.16,
                "space": 0.96,
                "focus": "texture",
                "melody_action": "absent",
                "pulse_action": "sparse",
                "harmony_action": "slow",
                "percussion_action": "absent",
            },
            {
                "id": "second_tide",
                "role": "reveal",
                "weight": 0.29,
                "energy": 0.68,
                "brightness": 0.49,
                "motion": 0.63,
                "space": 0.74,
                "focus": "melody",
                "melody_action": "full",
                "pulse_action": "mutated",
                "harmony_action": "depart",
                "percussion_action": "soft",
            },
            {
                "id": "signal_dissolve",
                "role": "dissolve",
                "weight": 0.17,
                "energy": 0.21,
                "brightness": 0.44,
                "motion": 0.31,
                "space": 0.94,
                "focus": "balanced",
                "melody_action": "echo",
                "pulse_action": "dissolve",
                "harmony_action": "return",
                "percussion_action": "fade",
            },
        ],
        "harmony": {
            "route": ["home", "color", "suspend", "away", "float", "return"],
            "chord_palette": ["open_fifth", "sus4", "open_seventh", "omit_third"],
            "pedal_policy": "wandering",
            "cadence": "home",
            "harmonic_motion": 0.52,
            "color_note_probability": 0.07,
            "voicing_spread": 0.66,
        },
        "motif": {
            "scale_steps": [0, 3, 1, 4, 2, 5],
            "durations_beats": [1.0, 0.5, 1.5, 0.5, 2.0, 3.0],
            "register": "mid",
            "character": "distant",
            "recurrence": 0.54,
            "transformations": [
                "fragment",
                "diatonic_transpose",
                "contour_inversion",
                "answer_phrase",
            ],
            "harmonic_anchor": "floating",
        },
        "rhythm": {
            "pulse_family": "euclidean_5_13",
            "cycle_steps": 13,
            "active_steps": 5,
            "step_division": "eighth",
            "mutation_rate": 0.24,
            "humanize_ms": 19,
            "accent_rotation": True,
            "swing": 0.05,
        },
        "palette": {
            "family": "distant_signal",
            "variation": 3,
            "role_overrides": {"melody": "resonant_air_tone"},
        },
    }


def _template(form: str) -> dict[str, Any]:
    if form == "harmonic_cloud":
        return _cloud_template()
    if form == "two_waves":
        return _waves_template()
    return _orbit_template()


def _shape_sections(config: dict[str, Any], mood: dict[str, float]) -> None:
    energy_shift = (mood["energy"] - 0.5) * 0.26
    brightness_shift = (mood["brightness"] - 0.5) * 0.28
    motion_target = mood["energy"] * 0.45 + mood["density"] * 0.55
    motion_shift = (motion_target - 0.5) * 0.22
    space_target = (1.0 - mood["density"]) * 0.55 + mood["warmth"] * 0.45
    space_shift = (space_target - 0.5) * 0.14
    for section in config["sections"]:
        section["energy"] = round(_clip(section["energy"] + energy_shift, 0.05, 0.85), 3)
        section["brightness"] = round(
            _clip(section["brightness"] + brightness_shift, 0.05, 0.85), 3
        )
        section["motion"] = round(_clip(section["motion"] + motion_shift, 0.05, 0.8), 3)
        section["space"] = round(_clip(section["space"] + space_shift, 0.4, 1.0), 3)
    if config["creative_direction"]["form"] == "orbit_return":
        opening = config["sections"][0]
        returned = config["sections"][-1]
        # Preserve the form rule even when extreme mood shifts clamp both ends
        # of an axis: the return must be recognisably transformed, not copied.
        returned["energy"] = round(_clip(opening["energy"] + 0.13, 0.05, 0.85), 3)
        returned["motion"] = round(_clip(opening["motion"] + 0.10, 0.05, 0.8), 3)


def _apply_pulse(config: dict[str, Any], family: str) -> None:
    if family not in PULSE_SPECS:
        return
    if config["profile"] == "organic_space" and family not in {
        "none",
        "sparse_8",
        "euclidean_3_8",
        "free_low_trigger",
    }:
        family = "sparse_8"
    rhythm = config["rhythm"]
    rhythm["pulse_family"] = family
    cycle, active = PULSE_SPECS[family]
    if cycle is None:
        rhythm.pop("cycle_steps", None)
        rhythm.pop("active_steps", None)
    else:
        rhythm["cycle_steps"] = cycle
        rhythm["active_steps"] = active
    if family == "none":
        for section in config["sections"]:
            section["pulse_action"] = "absent"
            section["percussion_action"] = "absent"
        if config["creative_direction"]["signature_event"] == "pulse_dissolve":
            config["creative_direction"]["signature_event"] = "space_bloom"
    elif all(section["pulse_action"] == "absent" for section in config["sections"]):
        config["sections"][1]["pulse_action"] = "sparse"
        config["sections"][-2]["pulse_action"] = "sparse"


def _title(seed: int, form: str, warmth: float) -> str:
    first = ("Quiet", "Northern", "Silver", "Distant", "Pale", "Soft", "Last")
    second = ("Canopy", "Moss", "Hearth") if warmth >= 0.62 else ("Meridian", "Tide", "Orbit")
    if form == "two_waves":
        second = ("Tides", "Signals", "Currents")
    return f"{first[seed % len(first)]} {second[(seed // 7) % len(second)]}"


def build_radio_blueprint(
    *,
    seed: int,
    duration_s: int = 180,
    mood: dict[str, Any] | None = None,
    request: dict[str, Any] | None = None,
    style: str | None = None,
    root_hint: Any = None,
    mode_hint: str | None = None,
) -> dict[str, Any]:
    """Build and validate one safe radio blueprint.

    ``request`` exposes musical intent, never executable code: Rain may choose
    form, characters, palette, pulse, mode, register, and macro-composition
    values.  A complete strict v2 ``blueprint`` is also accepted, which gives
    Rain the full AmbientGen contract without weakening validation.
    """
    request = copy.deepcopy(request or {})
    supplied = request.get("blueprint")
    if isinstance(supplied, dict):
        return load_config_value(supplied).effective

    clean_mood = {axis: _clip((mood or {}).get(axis, 0.5)) for axis in MOOD_AXES}
    request_mood = request.get("mood")
    if isinstance(request_mood, dict):
        for axis in MOOD_AXES:
            if axis in request_mood:
                clean_mood[axis] = _clip(request_mood[axis])

    requested_form = str(request.get("form") or "")
    if requested_form not in RADIO_FORMS:
        requested_form = STYLE_FORM.get(str(style or ""), "")
    if requested_form not in RADIO_FORMS:
        if clean_mood["warmth"] >= 0.68 and clean_mood["energy"] <= 0.52:
            requested_form = "harmonic_cloud"
        elif clean_mood["energy"] >= 0.62 or clean_mood["density"] >= 0.68:
            requested_form = "two_waves"
        else:
            requested_form = "orbit_return"

    config = _template(requested_form)
    radio_duration = _integer(request.get("duration_s", duration_s), 90, 600, 180)
    if requested_form == "harmonic_cloud":
        # Very short beatless material can force FFmpeg loudnorm into a dynamic
        # fallback that misses the strict integrated-LUFS gate.  Two minutes is
        # still reactive on this renderer while giving the estimator enough arc.
        radio_duration = max(120, radio_duration)
    config.update(
        {
            "schema_version": 2,
            "seed": _integer(seed, 0, 2_147_483_647, 0),
            "duration_s": radio_duration,
            "profile": "organic_space" if requested_form == "harmonic_cloud" else "cosmic_pulse",
            "bpm": _integer(request.get("bpm", round(56 + clean_mood["energy"] * 28)), 56, 84, 70),
            "root_midi": _root_midi(request.get("root_midi", request.get("root", root_hint)), seed),
            "mode": str(request.get("mode") or mode_hint or ""),
            "master": {
                "target_lufs": -19.0 if requested_form == "harmonic_cloud" else -18.0,
                "true_peak_dbtp": -1.5,
                "target_lra_lu": 12.0 if requested_form == "harmonic_cloud" else 11.0,
            },
        }
    )
    if config["mode"] not in {"dorian", "aeolian", "lydian"}:
        config["mode"] = (
            "aeolian"
            if clean_mood["brightness"] < 0.36
            else "lydian"
            if clean_mood["brightness"] > 0.68
            else "dorian"
        )

    direction = config["creative_direction"]
    direction["character"] = _characters(clean_mood)
    direction["melodic_presence"] = round(
        _clip(
            request.get(
                "melodic_presence",
                direction["melodic_presence"] + (clean_mood["density"] - 0.5) * 0.18,
            ),
            0.0,
            0.14 if requested_form == "harmonic_cloud" else 0.85,
        ),
        3,
    )
    direction["continuity"] = round(
        _clip(request.get("continuity", 0.94 - clean_mood["glitch"] * 0.30), 0.5, 0.95),
        3,
    )
    direction["surprise"] = round(
        _clip(request.get("surprise", 0.10 + clean_mood["glitch"] * 0.30), 0.05, 0.45),
        3,
    )
    config["harmony"]["color_note_probability"] = round(
        min(
            float(config["harmony"]["color_note_probability"]),
            float(direction["surprise"]) * 0.30,
        ),
        4,
    )
    requested_characters = request.get("character")
    if isinstance(requested_characters, list) and requested_characters:
        direction["character"] = [str(value) for value in requested_characters[:3]]

    allowed_signatures = {
        "orbit_return": {
            "none",
            "motif_reveal",
            "false_return",
            "modal_color",
            "register_lift",
            "space_bloom",
            "drone_change",
            "harmonic_freeze",
        },
        "harmonic_cloud": {
            "none",
            "texture_exposure",
            "modal_color",
            "register_lift",
            "space_bloom",
            "drone_change",
            "harmonic_freeze",
        },
        "two_waves": {
            "none",
            "pulse_dissolve",
            "modal_color",
            "register_lift",
            "space_bloom",
            "drone_change",
            "harmonic_freeze",
        },
    }
    signature = str(request.get("signature_event") or "")
    if signature in allowed_signatures[requested_form]:
        direction["signature_event"] = signature

    palette = str(request.get("palette") or "")
    if palette in PALETTES:
        config["palette"] = {
            "family": palette,
            "variation": seed % 4,
        }
    elif clean_mood["warmth"] >= 0.72 and requested_form != "harmonic_cloud":
        config["palette"]["family"] = "deep_organic"
        config["palette"].pop("role_overrides", None)
    elif clean_mood["brightness"] <= 0.30 and requested_form != "harmonic_cloud":
        config["palette"]["family"] = "dark_orbit"
        config["palette"].pop("role_overrides", None)

    _shape_sections(config, clean_mood)
    pulse = str(request.get("pulse_family") or "")
    if pulse:
        _apply_pulse(config, pulse)
    if config["profile"] == "organic_space":
        for section in config["sections"]:
            if section["percussion_action"] not in {"absent", "rare"}:
                section["percussion_action"] = "rare"

    config["title"] = str(
        request.get("title") or _title(seed, requested_form, clean_mood["warmth"])
    )[:80]
    config["editorial_note"] = (
        "Rain shaped this piece from her current radio mood and composition intent."
    )
    loaded = load_config_value(config)
    return loaded.effective


def blueprint_from_preset(preset: Any) -> dict[str, Any]:
    request = _request_from_preset(preset)
    style = _style_from_preset(preset, request)
    root_hint = request.get("root")
    if root_hint is None:
        root_hint = 45 + int(getattr(preset, "root_offset", 0))
    resolved_mood = _mood_from_preset(preset)
    preset.ambientgen_mood = resolved_mood
    return build_radio_blueprint(
        seed=_integer(getattr(preset, "seed", int(time.time())), 0, 2_147_483_647, 0),
        duration_s=_integer(getattr(preset, "duration", 180), 90, 600, 180),
        mood=resolved_mood,
        request=request,
        style=style,
        root_hint=root_hint,
        mode_hint=str(getattr(preset, "mode", "") or ""),
    )


def _output_root(out_path: Path) -> Path:
    configured = os.environ.get("AMBIENTGEN_RADIO_ROOT")
    if configured:
        return Path(configured).expanduser()
    # out_path is normally radio_static/tracks/<name>.mp3.tmp.
    static_root = out_path.parent.parent if out_path.parent.name == "tracks" else out_path.parent
    return static_root / "data" / "ambientgen"


def _encode_mp3(source: Path, destination: Path, duration_s: int) -> None:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("ffmpeg not found")
    destination.parent.mkdir(parents=True, exist_ok=True)
    home = destination.parent / ".ambientgen-home"
    home.mkdir(exist_ok=True)
    subprocess.run(
        [
            ffmpeg,
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-i",
            str(source),
            "-codec:a",
            "libmp3lame",
            "-b:a",
            "160k",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-f",
            "mp3",
            str(destination),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=max(120, duration_s * 2),
        env=sanitized_environment(home),
    )


def _attach_manifest(preset: Any, manifest: dict[str, Any], manifest_path: Path) -> None:
    config = blueprint_from_preset(preset)
    audio = dict(manifest.get("audio") or {})
    plan = dict(manifest.get("plan_metrics") or {})
    novelty = dict(manifest.get("novelty_at_generation") or {})
    plan["novelty_score"] = novelty.get("score", 1.0)
    plan["intrusiveness"] = round(
        _clip(plan.get("pulse_onsets_per_minute", 0.0), 0.0, 80.0, 0.0) / 80.0,
        4,
    )
    radio_audio = {
        "channels": audio.get("channels"),
        "duration_sec": audio.get("duration_s"),
        "sample_rate": audio.get("sample_rate"),
        "integrated_lufs": audio.get("integrated_lufs"),
        "loudness_proxy_db": audio.get("integrated_lufs"),
        "lra_lu": audio.get("lra_lu"),
        "true_peak_db": audio.get("true_peak_dbtp"),
        "peak_dbfs": audio.get("true_peak_dbtp"),
        "side_mean_db": audio.get("side_mean_db"),
        "clipping_samples": 0,
        "silence_ratio": 0.0,
    }
    root_midi = int(config["root_midi"])
    preset.render_engine = "ambientv3"
    preset.render_backend = "ambientgen_v2_csound"
    preset.melodic_style = config["creative_direction"]["form"]
    preset.melodic_style_source = "rain_ambientgen_intent"
    preset.melodic_microstyle = config["palette"]["family"]
    preset.melodic_microstyle_source = "rain_ambientgen_intent"
    preset.melodic_root = PC_NAMES[root_midi % 12]
    preset.melodic_mode = config["mode"]
    preset.melodic_score = 0.82 if plan.get("signature_event_realized") else 0.68
    preset.track_title = manifest.get("title")
    preset.audio_metrics = radio_audio
    preset.composition_metrics = plan
    preset.composition_signature = manifest.get("creative_signature") or {}
    preset.ambientgen_track_id = manifest.get("track_id")
    preset.ambientgen_manifest = str(manifest_path)
    preset.radio_warnings = list(getattr(preset, "radio_warnings", []) or []) + list(
        manifest.get("warnings") or []
    )


def render_track(preset: Any, out_path: str) -> str:
    """Rain ``radio_regen`` renderer contract: ``(preset, mp3_path)``."""
    blueprint = blueprint_from_preset(preset)
    loaded = load_config_value(blueprint)
    root = _output_root(Path(out_path))
    preset.ambientgen_output_root = str(root)
    evaluation, novelty = evaluate_loaded(loaded, root, history_limit=24, min_novelty=0.38)
    novelty["enforced"] = False
    result = generate_loaded(loaded, root, novelty=novelty)
    source = Path(str(result["audio_path"]))
    manifest_path = Path(str(result["manifest_path"]))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if evaluation.get("status") == "reject":
        warnings = list(manifest.get("warnings") or [])
        warnings.append("RADIO_NOVELTY_SOFT_REJECT")
        manifest["warnings"] = list(dict.fromkeys(warnings))
    _encode_mp3(source, Path(out_path), int(blueprint["duration_s"]))
    _attach_manifest(preset, manifest, manifest_path)
    return out_path


def compatible_metadata(preset: Any) -> dict[str, Any]:
    intent = _intent(preset)
    control = getattr(intent, "control", None)
    priority: dict[str, Any] = {"is_priority": False}
    if intent is not None and bool(getattr(intent, "is_fresh_agent_intent", False)):
        revision = int(getattr(control, "revision", 0) or 0)
        priority = {
            "is_priority": True,
            "control_revision": revision,
            "priority_score": round(float(getattr(intent, "priority_score", 1.0)), 4),
            "play_once_asap": True,
        }
    return {
        "schema_version": 2,
        "title": getattr(preset, "track_title", None),
        "bpm": round(float(getattr(preset, "bpm", 70))),
        "key": getattr(preset, "melodic_root", "A"),
        "mode": getattr(preset, "melodic_mode", "dorian"),
        "engine": "ambientv3",
        "backend": "ambientgen_v2_csound",
        "style": getattr(preset, "melodic_style", "ambient"),
        "microstyle": getattr(preset, "melodic_microstyle", "warm_glass"),
        "mood": {
            "requested": dict(getattr(preset, "ambientgen_mood", {}) or {}),
        },
        "audio": dict(getattr(preset, "audio_metrics", {}) or {}),
        "composition": dict(getattr(preset, "composition_metrics", {}) or {}),
        "signature": dict(getattr(preset, "composition_signature", {}) or {}),
        "quality": {
            "novelty_score": _clip(
                dict(getattr(preset, "composition_metrics", {}) or {}).get("novelty_score"),
                default=1.0,
            ),
            "warnings": list(getattr(preset, "radio_warnings", []) or []),
        },
        "priority": priority,
        "ambientgen": {
            "track_id": getattr(preset, "ambientgen_track_id", None),
            "manifest_path": getattr(preset, "ambientgen_manifest", None),
            "output_root": getattr(preset, "ambientgen_output_root", None),
        },
    }


def render_request_to_radio(
    request: dict[str, Any], static_dir: str | None = None
) -> dict[str, Any]:
    """Render Rain's explicit high-level request directly into the radio pool."""
    inner = request.get("composition_request", request)
    if not isinstance(inner, dict):
        raise ValueError("composition_request must be an object")
    seed = _integer(inner.get("seed", int(time.time())), 0, 2_147_483_647, 0)
    duration = _integer(inner.get("duration_s", inner.get("duration_sec", 180)), 90, 600, 180)
    preset = SimpleNamespace(
        seed=seed,
        duration=duration,
        bpm=_integer(inner.get("bpm", inner.get("tempo_bpm", 70)), 56, 84, 70),
        root_offset=0,
        mode=str(inner.get("mode") or "dorian"),
        requested_mood=dict(inner.get("mood") or {}),
        ambientgen_request=copy.deepcopy(inner),
        radio_warnings=[],
    )
    base = Path(static_dir or os.environ.get("RAIN_RADIO_STATIC_DIR") or "radio_static")
    tracks = base / "tracks"
    tracks.mkdir(parents=True, exist_ok=True)
    name = f"trk-{int(time.time())}-ambientv3-{seed}.mp3"
    final = tracks / name
    temporary = tracks / f"{name}.tmp"
    render_track(preset, str(temporary))
    meta = compatible_metadata(preset)
    sidecar = final.with_name(final.name + ".json")
    sidecar_temporary = sidecar.with_name(sidecar.name + ".tmp")
    sidecar_temporary.write_text(
        json.dumps(meta, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )
    os.replace(sidecar_temporary, sidecar)
    try:
        # The pool enumerates only MP3 files. Publishing audio last guarantees
        # that every selectable track already has complete metadata beside it.
        os.replace(temporary, final)
    except OSError:
        sidecar.unlink(missing_ok=True)
        raise
    return {"mp3": str(final), "manifest": meta["ambientgen"], "meta": meta}


def record_radio_play(meta: dict[str, Any]) -> dict[str, Any] | None:
    """Record novelty history only after the station selects a rendered track."""
    ambient: dict[str, Any] = (
        dict(meta["ambientgen"]) if isinstance(meta.get("ambientgen"), dict) else {}
    )
    manifest = ambient.get("manifest_path")
    output_root = ambient.get("output_root")
    if not manifest or not output_root:
        return None
    return record_play(Path(str(manifest)), Path(str(output_root)))
