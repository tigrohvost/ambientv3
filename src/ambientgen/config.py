from __future__ import annotations

import copy
import json
import math
import os
import re
from pathlib import Path
from typing import Any, NoReturn

from ambientgen.canonical import track_identity
from ambientgen.errors import ConfigError
from ambientgen.models import LoadedConfig

PROFILES = {"cosmic_pulse", "organic_space"}
MODES = {"dorian", "aeolian", "lydian"}
FORMS = {
    "slow_bloom",
    "orbit_return",
    "two_waves",
    "drift_interrupt",
    "theme_and_echo",
    "through_composed",
    "harmonic_cloud",
}
CHARACTERS = {
    "weightless",
    "wistful",
    "luminous",
    "earthy",
    "mysterious",
    "serene",
    "distant",
    "restless",
    "tender",
    "austere",
    "nocturnal",
    "expansive",
}
SIGNATURE_EVENTS = {
    "none",
    "harmonic_freeze",
    "near_silence",
    "register_lift",
    "pulse_dissolve",
    "motif_reveal",
    "modal_color",
    "drone_change",
    "false_return",
    "space_bloom",
    "texture_exposure",
}
ROLES = {"emergence", "establish", "wander", "suspension", "reveal", "return", "dissolve", "coda"}
FOCI = {"drone", "pad", "pulse", "melody", "texture", "balanced"}
MELODY_ACTIONS = {
    "absent",
    "hint",
    "fragment_head",
    "fragment_tail",
    "answer",
    "full",
    "transposed",
    "augmented",
    "diminished",
    "echo",
}
PULSE_ACTIONS = {
    "absent",
    "sparse",
    "base",
    "mutated",
    "asymmetric",
    "broken_arpeggio",
    "dissolve",
    "fade",
}
HARMONY_ACTIONS = {"hold", "slow", "normal", "color", "depart", "return", "open"}
PERCUSSION_ACTIONS = {"absent", "rare", "soft", "fade"}
HARMONY_FUNCTIONS = {"home", "float", "color", "away", "suspend", "return", "open_end"}
VOICINGS = {
    "open_fifth",
    "sus2",
    "sus4",
    "add9",
    "quartal",
    "minor6",
    "open_seventh",
    "dyad_pedal",
    "cluster_high",
    "omit_third",
}
PEDAL_POLICIES = {"tonic", "mostly_tonic", "sectional", "wandering", "none"}
CADENCES = {"open", "home", "suspended", "fade_unresolved"}
MOTIF_REGISTERS = {"low_mid", "mid", "upper_mid", "high"}
MOTIF_CHARACTERS = {"breathing", "bell_like", "vocal_soft", "fragile", "round", "distant"}
TRANSFORMATIONS = {
    "exact",
    "fragment",
    "diatonic_transpose",
    "augmentation",
    "diminution",
    "contour_inversion",
    "answer_phrase",
    "register_shift",
    "ornament",
}
ANCHORS = {"chord_tones", "tonic_gravity", "floating"}
PULSE_FAMILIES = {
    "none",
    "sparse_8",
    "euclidean_3_8",
    "euclidean_5_13",
    "asymmetric_7",
    "broken_arpeggio",
    "long_short_cycle",
    "offbeat_echo",
    "free_low_trigger",
}
STEP_DIVISIONS = {"half", "quarter", "eighth", "dotted_eighth"}
PALETTES = {
    "warm_glass",
    "dark_orbit",
    "breathing_air",
    "soft_mineral",
    "distant_signal",
    "deep_organic",
}

ROLE_VARIANTS = {
    "drone": {
        "hollow_fifth",
        "deep_sine_bloom",
        "soft_detuned_reed",
        "dark_pulse_bed",
        "subharmonic_air",
    },
    "pad": {
        "slow_triangle_cloud",
        "soft_saw_veil",
        "quartal_breath",
        "glass_fog",
        "mineral_cluster",
        "distant_strings",
        "dark_resonant_pad",
    },
    "pulse": {
        "muted_round_sequence",
        "soft_pluck",
        "filtered_tone",
        "hollow_clickless_pulse",
        "subdued_fm_pulse",
    },
    "melody": {
        "breathy_low_index_fm",
        "soft_triangle_lead",
        "sine_breath",
        "muted_square_triangle",
        "inharmonic_soft_dual",
        "resonant_air_tone",
    },
    "shimmer": {"soft_glass_partial", "distant_bell", "air_chime", "dim_fm_star"},
    "texture": {
        "filtered_air",
        "slow_pink_breath",
        "distant_static",
        "soft_granular_like_noise",
        "dark_room_tone",
    },
    "percussion": {"soft_thump", "rounded_sub_drop", "air_tick", "muted_wood_noise"},
}

RHYTHM_DEFAULTS = {
    "none": (1, 0),
    "sparse_8": (8, 2),
    "euclidean_3_8": (8, 3),
    "euclidean_5_13": (13, 5),
    "asymmetric_7": (7, 3),
    "long_short_cycle": (9, 4),
    "offbeat_echo": (8, 3),
}


def _fail(path: str, message: str) -> NoReturn:
    raise ConfigError(f"{path}: {message}")


def _obj(value: Any, path: str, required: set[str], allowed: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict):
        _fail(path, "expected object")
    missing = required - value.keys()
    unknown = value.keys() - allowed
    if missing:
        _fail(path, f"missing fields: {', '.join(sorted(missing))}")
    if unknown:
        _fail(path, f"unknown fields: {', '.join(sorted(unknown))}")
    return value


def _integer(value: Any, path: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        _fail(path, "expected integer")
    if not low <= value <= high:
        _fail(path, f"must be in {low}..{high}")
    return value


def _number(value: Any, path: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        _fail(path, "expected number")
    result = float(value)
    if not math.isfinite(result):
        _fail(path, "must be finite")
    if not low <= result <= high:
        _fail(path, f"must be in {low}..{high}")
    return result


def _enum(value: Any, path: str, allowed: set[str]) -> str:
    if not isinstance(value, str) or value not in allowed:
        _fail(path, f"expected one of {', '.join(sorted(allowed))}")
    return value


def _string(value: Any, path: str, low: int, high: int) -> str:
    if not isinstance(value, str) or not low <= len(value) <= high:
        _fail(path, f"expected string of length {low}..{high}")
    return value


def _list(value: Any, path: str, low: int, high: int) -> list[Any]:
    if not isinstance(value, list) or not low <= len(value) <= high:
        _fail(path, f"expected array of length {low}..{high}")
    return value


def _unique(values: list[Any], path: str) -> None:
    encoded = [json.dumps(value, sort_keys=True, ensure_ascii=False) for value in values]
    if len(encoded) != len(set(encoded)):
        _fail(path, "items must be unique")


def _load_json(path: Path) -> tuple[dict[str, Any], int]:
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(path, flags)
        try:
            raw = os.read(descriptor, 128 * 1024 + 1)
        finally:
            os.close(descriptor)
    except OSError as exc:
        raise ConfigError(f"cannot read config: {exc}") from exc
    if len(raw) > 128 * 1024:
        raise ConfigError("config exceeds 128 KiB")
    try:
        value = json.loads(
            raw.decode("utf-8"),
            parse_constant=lambda token: (_ for _ in ()).throw(ValueError(token)),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ConfigError(f"invalid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise ConfigError("top-level JSON value must be an object")
    return value, len(raw)


def load_config(path: Path) -> LoadedConfig:
    value, byte_count = _load_json(path)
    version = value.get("schema_version")
    if isinstance(version, bool) or version not in (1, 2):
        raise ConfigError("schema_version must be integer 1 or 2")
    if version == 1 and byte_count > 64 * 1024:
        raise ConfigError("v1 config exceeds 64 KiB")
    return load_config_value(value)


def load_config_value(value: dict[str, Any]) -> LoadedConfig:
    """Validate an in-memory blueprint through the canonical config path.

    Radio integrations build a safe composition object from Rain's persisted
    intent.  Keeping that object in memory avoids a second, loosely validated
    temporary-file contract while preserving exactly the same identity and
    effective-config rules as the CLI.
    """
    original = copy.deepcopy(value)
    effective, warnings = validate_config(original)
    track_id, digest = track_identity(effective)
    return LoadedConfig(original, effective, tuple(warnings), track_id, digest)


def validate_config(value: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    version = value.get("schema_version")
    if version == 1:
        return _validate_v1(value)
    if version == 2:
        return _validate_v2(value)
    raise ConfigError("schema_version must be integer 1 or 2")


def _validate_master(value: Any, path: str = "master") -> None:
    master = _obj(
        value,
        path,
        {"target_lufs", "true_peak_dbtp", "target_lra_lu"},
        {"target_lufs", "true_peak_dbtp", "target_lra_lu"},
    )
    _number(master["target_lufs"], f"{path}.target_lufs", -22, -14)
    _number(master["true_peak_dbtp"], f"{path}.true_peak_dbtp", -3, -1)
    _number(master["target_lra_lu"], f"{path}.target_lra_lu", 7, 20)


def _validate_common(value: dict[str, Any]) -> None:
    _integer(value["seed"], "seed", 0, 2_147_483_647)
    _integer(value["duration_s"], "duration_s", 30, 600)
    _enum(value["profile"], "profile", PROFILES)
    _integer(value["bpm"], "bpm", 56, 84)
    _integer(value["root_midi"], "root_midi", 36, 59)
    _enum(value["mode"], "mode", MODES)
    if "title" in value:
        _string(value["title"], "title", 1, 80)
    _validate_master(value["master"])


def _validate_v1(value: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    required = {
        "schema_version",
        "seed",
        "duration_s",
        "profile",
        "bpm",
        "root_midi",
        "mode",
        "controls",
        "master",
    }
    allowed = required | {"title"}
    _obj(value, "$", required, allowed)
    if isinstance(value["schema_version"], bool) or value["schema_version"] != 1:
        _fail("schema_version", "must be integer 1")
    _validate_common(value)
    controls = _obj(
        value["controls"],
        "controls",
        {"density", "brightness", "motion", "pulse", "percussion", "space"},
        {"density", "brightness", "motion", "pulse", "percussion", "space"},
    )
    for key in controls:
        _number(controls[key], f"controls.{key}", 0, 1)
    effective = copy.deepcopy(value)
    effective.setdefault("title", f"Ambient {value['seed']}")
    warnings: list[str] = []
    if value["profile"] == "organic_space":
        if float(controls["pulse"]) > 0.25:
            effective["controls"]["pulse"] = 0.25
            warnings.append("PROFILE_VALUE_CLAMPED")
        if float(controls["percussion"]) > 0.10:
            effective["controls"]["percussion"] = 0.10
            if "PROFILE_VALUE_CLAMPED" not in warnings:
                warnings.append("PROFILE_VALUE_CLAMPED")
    if value["mode"] == "lydian" and float(controls["brightness"]) < 0.2:
        warnings.append("LOW_LYDIAN_BRIGHTNESS")
    return effective, warnings


def _validate_v2(value: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    required = {
        "schema_version",
        "seed",
        "duration_s",
        "profile",
        "bpm",
        "root_midi",
        "mode",
        "creative_direction",
        "sections",
        "harmony",
        "rhythm",
        "palette",
        "master",
    }
    allowed = required | {"title", "editorial_note", "motif"}
    _obj(value, "$", required, allowed)
    if isinstance(value["schema_version"], bool) or value["schema_version"] != 2:
        _fail("schema_version", "must be integer 2")
    _validate_common(value)
    if "editorial_note" in value:
        _string(value["editorial_note"], "editorial_note", 1, 240)
    direction = _obj(
        value["creative_direction"],
        "creative_direction",
        {"form", "character", "melodic_presence", "continuity", "surprise", "signature_event"},
        {"form", "character", "melodic_presence", "continuity", "surprise", "signature_event"},
    )
    form = _enum(direction["form"], "creative_direction.form", FORMS)
    characters = _list(direction["character"], "creative_direction.character", 1, 3)
    for index, tag in enumerate(characters):
        _enum(tag, f"creative_direction.character[{index}]", CHARACTERS)
    _unique(characters, "creative_direction.character")
    melodic_presence = _number(
        direction["melodic_presence"], "creative_direction.melodic_presence", 0, 0.85
    )
    _number(direction["continuity"], "creative_direction.continuity", 0.5, 0.95)
    surprise = _number(direction["surprise"], "creative_direction.surprise", 0.05, 0.45)
    signature = _enum(
        direction["signature_event"], "creative_direction.signature_event", SIGNATURE_EVENTS
    )
    for conflict in ({"weightless", "earthy"}, {"luminous", "nocturnal"}, {"serene", "restless"}):
        if conflict <= set(characters):
            _fail(
                "creative_direction.character", f"conflicting tags: {', '.join(sorted(conflict))}"
            )

    sections = _list(value["sections"], "sections", 3, 7)
    duration = int(value["duration_s"])
    allowed_counts = (3, 4) if duration < 90 else (4, 5) if duration < 180 else (4, 5, 6, 7)
    if len(sections) not in allowed_counts:
        _fail("sections", f"duration {duration}s allows {allowed_counts}")
    section_required = {
        "id",
        "role",
        "weight",
        "energy",
        "brightness",
        "motion",
        "space",
        "focus",
        "melody_action",
        "pulse_action",
        "harmony_action",
        "percussion_action",
    }
    identifiers: list[str] = []
    for index, item in enumerate(sections):
        path = f"sections[{index}]"
        section = _obj(item, path, section_required, section_required)
        identifier = _string(section["id"], f"{path}.id", 1, 24)
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", identifier):
            _fail(f"{path}.id", "must match ^[a-z][a-z0-9_]{0,23}$")
        identifiers.append(identifier)
        _enum(section["role"], f"{path}.role", ROLES)
        _number(section["weight"], f"{path}.weight", 0.05, 0.45)
        _number(section["energy"], f"{path}.energy", 0.05, 0.85)
        _number(section["brightness"], f"{path}.brightness", 0.05, 0.85)
        _number(section["motion"], f"{path}.motion", 0.05, 0.8)
        _number(section["space"], f"{path}.space", 0.4, 1)
        _enum(section["focus"], f"{path}.focus", FOCI)
        _enum(section["melody_action"], f"{path}.melody_action", MELODY_ACTIONS)
        _enum(section["pulse_action"], f"{path}.pulse_action", PULSE_ACTIONS)
        _enum(section["harmony_action"], f"{path}.harmony_action", HARMONY_ACTIONS)
        _enum(section["percussion_action"], f"{path}.percussion_action", PERCUSSION_ACTIONS)
    if len(identifiers) != len(set(identifiers)):
        _fail("sections", "section ids must be unique")
    weight_sum = sum(float(section["weight"]) for section in sections)
    if not 0.8 <= weight_sum <= 1.2:
        _fail("sections", "weight sum must be in 0.80..1.20")
    warnings: list[str] = []
    if not 0.98 <= weight_sum <= 1.02:
        warnings.append("SECTION_WEIGHTS_NORMALIZED")
    energy_range = max(float(item["energy"]) for item in sections) - min(
        float(item["energy"]) for item in sections
    )
    required_energy = 0.10 if form == "harmonic_cloud" else 0.18
    if energy_range + 1e-9 < required_energy:
        _fail("sections", "LOW_SECTION_CONTRAST: energy range is too small")
    ranges = {
        axis: max(float(item[axis]) for item in sections)
        - min(float(item[axis]) for item in sections)
        for axis in ("brightness", "motion", "space")
    }
    if form != "harmonic_cloud" and max(ranges.values()) + 1e-9 < 0.12:
        _fail("sections", "LOW_SECTION_CONTRAST: secondary axes do not vary")
    if len({item["focus"] for item in sections}) < 2:
        _fail("sections", "at least two focus values are required")
    for index, (left, right) in enumerate(zip(sections, sections[1:], strict=False)):
        identical_actions = all(
            left[key] == right[key]
            for key in ("focus", "melody_action", "pulse_action", "harmony_action")
        )
        if identical_actions and index + 2 < len(sections):
            third = sections[index + 2]
            if all(
                right[key] == third[key]
                for key in ("focus", "melody_action", "pulse_action", "harmony_action")
            ):
                _fail("sections", "more than two adjacent sections repeat all principal actions")
        if signature not in {"near_silence", "texture_exposure"}:
            for axis in ("energy", "brightness", "motion", "space"):
                if abs(float(left[axis]) - float(right[axis])) > 0.55 + 1e-9:
                    _fail(f"sections[{index + 1}].{axis}", "adjacent change exceeds 0.55")

    motif = value.get("motif")
    motif_required = (
        melodic_presence >= 0.15
        or any(item["melody_action"] != "absent" for item in sections)
        or signature == "motif_reveal"
        or form == "theme_and_echo"
    )
    if motif_required and motif is None:
        _fail("motif", "MOTIF_MISSING")
    if motif is None:
        if melodic_presence >= 0.15 or any(item["melody_action"] != "absent" for item in sections):
            _fail("motif", "motif-less track must have presence <0.15 and absent melody actions")
    else:
        _validate_motif(motif, melodic_presence, int(value["bpm"]))

    harmony = _validate_harmony(value["harmony"], surprise, form, set(characters))
    rhythm = _validate_rhythm(value["rhythm"], value["profile"], sections)
    _validate_palette(value["palette"])
    _validate_form(form, sections, harmony, motif is not None)
    _validate_signature(signature, value, sections, harmony, rhythm, motif is not None)

    effective = copy.deepcopy(value)
    effective.setdefault("title", f"Ambient {value['seed']}")
    if duration < 90:
        warnings.append("SHORT_SECTION_FOR_SMOKE")
    return effective, warnings


def _validate_motif(value: Any, presence: float, bpm: int) -> None:
    required = {
        "scale_steps",
        "durations_beats",
        "register",
        "character",
        "recurrence",
        "transformations",
        "harmonic_anchor",
    }
    motif = _obj(value, "motif", required, required)
    steps = _list(motif["scale_steps"], "motif.scale_steps", 4, 7)
    durations = _list(motif["durations_beats"], "motif.durations_beats", 4, 7)
    if len(steps) != len(durations):
        _fail("motif", "scale_steps and durations_beats lengths differ")
    for index, step in enumerate(steps):
        _integer(step, f"motif.scale_steps[{index}]", -7, 14)
    for index, duration in enumerate(durations):
        number = _number(duration, f"motif.durations_beats[{index}]", 0.5, 8)
        if abs(number * 4 - round(number * 4)) > 1e-9:
            _fail(f"motif.durations_beats[{index}]", "must be a multiple of 0.25")
    if not 4 <= sum(float(item) for item in durations) <= 24:
        _fail("motif.durations_beats", "total duration must be 4..24 beats")
    if len(set(steps)) < 3:
        _fail("motif.scale_steps", "at least three different steps are required")
    if any(steps[index] == steps[index + 1] == steps[index + 2] for index in range(len(steps) - 2)):
        _fail("motif.scale_steps", "more than two repeated steps")
    intervals = [right - left for left, right in zip(steps, steps[1:], strict=False)]
    nonzero = [value for value in intervals if value]
    direction_change = any(
        left * right < 0 for left, right in zip(nonzero, nonzero[1:], strict=False)
    )
    if not direction_change and not any(abs(value) >= 3 for value in intervals):
        _fail("motif.scale_steps", "contour needs a direction change or expressive leap")
    _enum(motif["register"], "motif.register", MOTIF_REGISTERS)
    _enum(motif["character"], "motif.character", MOTIF_CHARACTERS)
    recurrence = _number(motif["recurrence"], "motif.recurrence", 0.3, 0.9)
    transformations = _list(motif["transformations"], "motif.transformations", 1, 5)
    for index, transformation in enumerate(transformations):
        _enum(transformation, f"motif.transformations[{index}]", TRANSFORMATIONS)
    _unique(transformations, "motif.transformations")
    if set(transformations) == {"exact"} and recurrence > 0.45:
        _fail("motif.transformations", "MOTIF_NOT_VARIATED")
    if "diminution" in transformations and presence > 0.75 and bpm > 78:
        _fail("motif.transformations", "diminution conflicts with high presence and tempo")
    if "contour_inversion" in transformations and len(nonzero) < 2:
        _fail("motif.transformations", "contour_inversion needs two nonzero intervals")
    _enum(motif["harmonic_anchor"], "motif.harmonic_anchor", ANCHORS)


def _validate_harmony(
    value: Any, surprise: float, form: str, characters: set[str]
) -> dict[str, Any]:
    required = {
        "route",
        "chord_palette",
        "pedal_policy",
        "cadence",
        "harmonic_motion",
        "color_note_probability",
        "voicing_spread",
    }
    harmony = _obj(value, "harmony", required, required)
    route = _list(harmony["route"], "harmony.route", 3, 8)
    for index, function in enumerate(route):
        _enum(function, f"harmony.route[{index}]", HARMONY_FUNCTIONS)
    if form != "harmonic_cloud" and route[0] != "home":
        _fail("harmony.route", "route must begin with home")
    if form == "harmonic_cloud" and route[0] not in {"home", "float", "suspend"}:
        _fail("harmony.route", "harmonic_cloud must begin with home/float/suspend")
    if any(
        route[index] == route[index + 1] == route[index + 2] == route[index + 3]
        for index in range(len(route) - 3)
    ):
        _fail("harmony.route", "more than three identical functions")
    palette = _list(harmony["chord_palette"], "harmony.chord_palette", 2, 5)
    for index, voicing in enumerate(palette):
        _enum(voicing, f"harmony.chord_palette[{index}]", VOICINGS)
    _unique(palette, "harmony.chord_palette")
    if not set(palette) & {"open_fifth", "sus2", "sus4", "add9", "quartal", "omit_third"}:
        _fail("harmony.chord_palette", "requires an open/sus/quartal voicing")
    pedal = _enum(harmony["pedal_policy"], "harmony.pedal_policy", PEDAL_POLICIES)
    cadence = _enum(harmony["cadence"], "harmony.cadence", CADENCES)
    if cadence == "home" and route[-1] not in {"return", "home"}:
        _fail("harmony.route", "home cadence requires return/home ending")
    if cadence in {"open", "fade_unresolved"} and route[-1] not in {
        "open_end",
        "float",
        "color",
        "suspend",
    }:
        _fail("harmony.route", "open cadence requires an unresolved ending")
    if cadence == "suspended" and route[-1] not in {"suspend", "open_end", "float"}:
        _fail("harmony.route", "suspended cadence needs suspend/open_end/float")
    if pedal == "none" and form == "harmonic_cloud" and "austere" in characters:
        _fail("harmony.pedal_policy", "none conflicts with austere harmonic_cloud")
    _number(harmony["harmonic_motion"], "harmony.harmonic_motion", 0.05, 0.75)
    color = _number(harmony["color_note_probability"], "harmony.color_note_probability", 0, 0.12)
    if color > surprise * 0.30 + 1e-9:
        _fail("harmony.color_note_probability", "must not exceed surprise * 0.30")
    _number(harmony["voicing_spread"], "harmony.voicing_spread", 0.3, 1)
    return harmony


def _validate_rhythm(value: Any, profile: str, sections: list[dict[str, Any]]) -> dict[str, Any]:
    required = {
        "pulse_family",
        "step_division",
        "mutation_rate",
        "humanize_ms",
        "accent_rotation",
        "swing",
    }
    rhythm = _obj(value, "rhythm", required, required | {"cycle_steps", "active_steps"})
    family = _enum(rhythm["pulse_family"], "rhythm.pulse_family", PULSE_FAMILIES)
    cycle = rhythm.get("cycle_steps")
    active = rhythm.get("active_steps")
    if cycle is not None:
        _integer(cycle, "rhythm.cycle_steps", 1, 16)
    if active is not None:
        _integer(active, "rhythm.active_steps", 0, 12)
    if cycle is not None and active is not None and active > cycle:
        _fail("rhythm.active_steps", "must not exceed cycle_steps")
    if family in RHYTHM_DEFAULTS and (cycle, active) != RHYTHM_DEFAULTS[family]:
        _fail("rhythm", f"{family} requires cycle/active {RHYTHM_DEFAULTS[family]}")
    if family == "broken_arpeggio" and (
        cycle is None
        or active is None
        or not 5 <= cycle <= 9
        or not 2 <= active <= min(6, cycle - 1)
    ):
        _fail("rhythm", "broken_arpeggio requires cycle 5..9 and valid active steps")
    if family == "free_low_trigger" and (cycle is not None or active is not None):
        _fail("rhythm", "free_low_trigger does not accept cycle/active")
    active_actions = any(section["pulse_action"] != "absent" for section in sections)
    if active_actions and family == "none":
        _fail("rhythm.pulse_family", "PULSE_FAMILY_CONFLICT")
    if family == "none" and active_actions:
        _fail("sections", "pulse actions must be absent for family none")
    if profile == "organic_space":
        if family not in {"none", "sparse_8", "euclidean_3_8", "free_low_trigger"}:
            _fail("rhythm.pulse_family", "family not allowed for organic_space")
        if active is not None and active > 3:
            _fail("rhythm.active_steps", "organic_space allows at most 3")
        if any(section["percussion_action"] not in {"absent", "rare"} for section in sections):
            _fail("sections", "organic_space percussion must be absent/rare")
    _enum(rhythm["step_division"], "rhythm.step_division", STEP_DIVISIONS)
    _number(rhythm["mutation_rate"], "rhythm.mutation_rate", 0, 0.35)
    _integer(rhythm["humanize_ms"], "rhythm.humanize_ms", 0, 45)
    if not isinstance(rhythm["accent_rotation"], bool):
        _fail("rhythm.accent_rotation", "expected boolean")
    _number(rhythm["swing"], "rhythm.swing", 0, 0.12)
    return rhythm


def _validate_palette(value: Any) -> None:
    palette = _obj(
        value, "palette", {"family", "variation"}, {"family", "variation", "role_overrides"}
    )
    _enum(palette["family"], "palette.family", PALETTES)
    _integer(palette["variation"], "palette.variation", 0, 3)
    if "role_overrides" in palette:
        overrides = _obj(
            palette["role_overrides"], "palette.role_overrides", set(), set(ROLE_VARIANTS)
        )
        if len(overrides) > 2:
            _fail("palette.role_overrides", "at most two overrides")
        for role, variant in overrides.items():
            _enum(variant, f"palette.role_overrides.{role}", ROLE_VARIANTS[role])


def _section_positions(sections: list[dict[str, Any]]) -> list[tuple[float, float, float]]:
    total = sum(float(section["weight"]) for section in sections)
    position = 0.0
    result: list[tuple[float, float, float]] = []
    for section in sections:
        start = position
        position += float(section["weight"]) / total
        result.append((start, (start + position) / 2, position))
    return result


def _validate_form(
    form: str, sections: list[dict[str, Any]], harmony: dict[str, Any], motif_enabled: bool
) -> None:
    roles = [section["role"] for section in sections]
    positions = _section_positions(sections)
    energies = [float(section["energy"]) for section in sections]
    if form == "slow_bloom":
        if roles[0] not in {"emergence", "establish"} or roles[-1] not in {
            "dissolve",
            "coda",
            "return",
        }:
            _fail("sections", "FORM_RULE_VIOLATION: invalid slow_bloom endpoints")
        peak = max(range(len(energies)), key=energies.__getitem__)
        if positions[peak][1] <= 0.5 or not any(
            section["role"] == "reveal" or section["focus"] in {"melody", "pad"}
            for section in sections[peak:]
        ):
            _fail("sections", "FORM_RULE_VIOLATION: slow_bloom reveal/peak")
    elif form == "orbit_return":
        if (
            "wander" not in roles
            or "return" not in roles
            or roles.index("return") <= roles.index("wander")
            or roles[-1] not in {"return", "coda"}
        ):
            _fail("sections", "FORM_RULE_VIOLATION: orbit_return roles")
        if "away" not in harmony["route"] or "return" not in harmony["route"]:
            _fail("harmony.route", "FORM_RULE_VIOLATION: orbit_return route")
        returned = sections[roles.index("return")]
        first = sections[0]
        changed = sum(
            abs(float(returned[axis]) - float(first[axis])) >= 0.08
            for axis in ("energy", "brightness", "motion", "space")
        )
        if changed < 2:
            _fail("sections", "FORM_RULE_VIOLATION: return too similar to opening")
    elif form == "two_waves":
        if len(sections) < 5:
            _fail("sections", "FORM_RULE_VIOLATION: two_waves needs five sections")
        peaks = [
            index
            for index in range(1, len(energies) - 1)
            if energies[index] > energies[index - 1] and energies[index] > energies[index + 1]
        ]
        if len(peaks) < 2:
            _fail("sections", "FORM_RULE_VIOLATION: two local peaks required")
        left, right = peaks[0], peaks[-1]
        valley = min(range(left + 1, right), key=energies.__getitem__)
        if (
            sections[valley]["role"] not in {"suspension", "dissolve"}
            or min(energies[left], energies[right]) - energies[valley] < 0.18
        ):
            _fail("sections", "FORM_RULE_VIOLATION: two_waves central dip")
        if (sections[left]["melody_action"], sections[left]["pulse_action"]) == (
            sections[right]["melody_action"],
            sections[right]["pulse_action"],
        ):
            _fail("sections", "FORM_RULE_VIOLATION: waves need different actions")
    elif form == "drift_interrupt":
        candidates = [
            index
            for index, section in enumerate(sections)
            if section["role"] == "suspension" and 0.25 <= positions[index][1] <= 0.75
        ]
        if not candidates:
            _fail("sections", "FORM_RULE_VIOLATION: drift_interrupt suspension")
        index = candidates[0]
        if (
            not 0 < index < len(sections) - 1
            or sections[index]["focus"] not in {"drone", "texture"}
            or (energies[index - 1] + energies[index + 1]) / 2 - energies[index] < 0.15
        ):
            _fail("sections", "FORM_RULE_VIOLATION: interruption is not deep enough")
        before, after = sections[index - 1], sections[index + 1]
        if all(
            before[key] == after[key]
            for key in ("focus", "melody_action", "pulse_action", "harmony_action")
        ):
            _fail("sections", "FORM_RULE_VIOLATION: exact material return")
    elif form == "theme_and_echo":
        if not motif_enabled:
            _fail("motif", "MOTIF_MISSING")
        early = any(
            positions[index][0] <= 0.45
            and section["melody_action"] in {"hint", "full", "fragment_head"}
            for index, section in enumerate(sections)
        )
        absence = any(
            positions[index][0] <= 0.70
            and positions[index][2] >= 0.35
            and section["melody_action"] == "absent"
            for index, section in enumerate(sections)
        )
        late = any(
            positions[index][2] >= 0.65
            and section["melody_action"] in {"echo", "augmented", "fragment_tail", "transposed"}
            for index, section in enumerate(sections)
        )
        if not (early and absence and late):
            _fail("sections", "FORM_RULE_VIOLATION: theme_and_echo timing")
    elif form == "through_composed":
        if (
            "return" in roles
            or harmony["cadence"] not in {"open", "suspended", "fade_unresolved"}
            or len({section["harmony_action"] for section in sections}) < 3
        ):
            _fail("sections", "FORM_RULE_VIOLATION: through_composed")
        pairs = list(zip(harmony["route"], harmony["route"][1:], strict=False))
        if len(pairs) != len(set(pairs)):
            _fail("harmony.route", "FORM_RULE_VIOLATION: repeated route segment")
    elif form == "harmonic_cloud":
        if any(section["melody_action"] == "full" for section in sections):
            _fail("sections", "FORM_RULE_VIOLATION: full melody in harmonic_cloud")


def _validate_signature(
    signature: str,
    value: dict[str, Any],
    sections: list[dict[str, Any]],
    harmony: dict[str, Any],
    rhythm: dict[str, Any],
    motif_enabled: bool,
) -> None:
    if signature == "harmonic_freeze" and len(harmony["route"]) < 4:
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "near_silence" and int(value["duration_s"]) < 120:
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "register_lift" and len(sections) < 4:
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "pulse_dissolve" and (
        rhythm["pulse_family"] == "none"
        or not any(section["pulse_action"] != "absent" for section in sections)
    ):
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "motif_reveal" and (
        not motif_enabled
        or not any(
            section["melody_action"] in {"reveal", "full"}
            for section in sections[len(sections) // 2 :]
        )
    ):
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "modal_color" and float(harmony["color_note_probability"]) <= 0:
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "drone_change" and harmony["pedal_policy"] == "none":
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "false_return" and (
        not any(section["role"] == "return" for section in sections)
        or "return" not in harmony["route"]
    ):
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "space_bloom" and not any(
        float(section["space"]) <= 0.85 for section in sections
    ):
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
    if signature == "texture_exposure" and int(value["duration_s"]) < 90:
        _fail("creative_direction.signature_event", "SIGNATURE_EVENT_INCOMPATIBLE")
