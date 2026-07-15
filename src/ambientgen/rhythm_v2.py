from __future__ import annotations

from typing import Any

from ambientgen.rng import rng_for
from ambientgen.theory import bjorklund, fit_to_range, scale_midi

DIVISION_BEATS = {"half": 2.0, "quarter": 1.0, "eighth": 0.5, "dotted_eighth": 0.75}


def base_pattern(family: str, cycle: int, active: int) -> list[int]:
    if family == "none":
        return [0]
    if family in {"euclidean_3_8", "euclidean_5_13"}:
        return bjorklund(cycle, active)
    if family == "asymmetric_7":
        return [1, 0, 0, 1, 0, 1, 0]
    if family == "long_short_cycle":
        return [1, 0, 1, 0, 0, 1, 0, 0, 1]
    if family == "offbeat_echo":
        return [0, 1, 0, 0, 1, 0, 0, 1]
    if family == "sparse_8":
        return [1, 0, 0, 0, 1, 0, 0, 0]
    return bjorklund(cycle, active)


def build_rhythm(config: dict[str, Any], sections: list[dict[str, Any]]) -> dict[str, Any]:
    rhythm = config["rhythm"]
    family = str(rhythm["pulse_family"])
    if family == "free_low_trigger":
        cycle, active = 0, 0
    else:
        cycle = int(rhythm.get("cycle_steps", 1))
        active = int(rhythm.get("active_steps", 0))
    pattern = base_pattern(family, cycle or 1, active)
    rotation_rng = rng_for(int(config["seed"]), "pulse")
    if family not in {"none", "free_low_trigger"}:
        rotation = rotation_rng.randrange(len(pattern))
        pattern = pattern[rotation:] + pattern[:rotation]
    beat_s = 60.0 / float(config["bpm"])
    step_s = DIVISION_BEATS[str(rhythm["step_division"])] * beat_s
    cycles: list[dict[str, Any]] = []
    onsets: list[dict[str, Any]] = []
    cycle_index = 0
    for section in sections:
        action = section["actions"]["pulse"]
        if action == "absent" or family == "none":
            continue
        local_rng = rng_for(int(config["seed"]), "pulse-cycle", cycle_index)
        if family == "free_low_trigger":
            cursor = float(section["start_s"]) + local_rng.uniform(1.0, 4.0)
            while cursor < float(section["end_s"]):
                step = local_rng.choice((0, 2, 4, 6))
                midi = fit_to_range(
                    scale_midi(int(config["root_midi"]) - 12, str(config["mode"]), step), 32, 62
                )
                onsets.append(
                    {
                        "section_id": section["id"],
                        "cycle": cycle_index,
                        "step": 0,
                        "start_s": round(cursor, 6),
                        "duration_s": round(beat_s * 0.8, 6),
                        "midi": midi,
                        "accent": 0.72,
                    }
                )
                cursor += local_rng.expovariate(1 / max(4.0, 8.0 * beat_s))
                cycle_index += 1
            continue
        cycle_s = len(pattern) * step_s
        cursor = float(section["start_s"])
        local_cycle = 0
        while cursor + step_s <= float(section["end_s"]):
            cycle_rng = rng_for(int(config["seed"]), "pulse-cycle", cycle_index)
            working = list(pattern)
            mutation = "none"
            if action in {
                "mutated",
                "asymmetric",
                "broken_arpeggio",
                "dissolve",
            } and cycle_rng.random() < max(0.08, float(rhythm["mutation_rate"])):
                shift = cycle_rng.choice((1, 2))
                working = working[shift:] + working[:shift]
                mutation = f"rotate_{shift}"
            active_positions = [index for index, enabled in enumerate(working) if enabled]
            for step_index in active_positions:
                start = cursor + step_index * step_s
                if start >= float(section["end_s"]):
                    continue
                if action == "sparse" and (step_index + local_cycle) % 2:
                    continue
                if action in {"fade", "dissolve"}:
                    progress = (start - float(section["start_s"])) / max(
                        0.001, float(section["end_s"]) - float(section["start_s"])
                    )
                    keep = 1.0 - progress * (0.55 if action == "fade" else 0.80)
                    if cycle_rng.random() > keep:
                        continue
                humanize = (
                    cycle_rng.uniform(-int(rhythm["humanize_ms"]), int(rhythm["humanize_ms"]))
                    / 1000.0
                )
                if rhythm["swing"] and step_index % 2:
                    humanize += float(rhythm["swing"]) * step_s
                degree = (step_index + cycle_index) % 5
                if action == "broken_arpeggio":
                    degree = (0, 2, 4, 1, 3)[degree]
                midi = fit_to_range(
                    scale_midi(int(config["root_midi"]) - 12, str(config["mode"]), degree), 32, 62
                )
                accent = 0.70 + (0.20 if step_index == 0 else 0.0)
                if rhythm["accent_rotation"]:
                    accent += 0.10 if step_index == cycle_index % len(pattern) else 0.0
                onsets.append(
                    {
                        "section_id": section["id"],
                        "cycle": cycle_index,
                        "step": step_index,
                        "start_s": round(max(float(section["start_s"]), start + humanize), 6),
                        "duration_s": round(step_s * (0.45 if action == "sparse" else 0.62), 6),
                        "midi": midi,
                        "accent": round(min(1.0, accent), 3),
                    }
                )
            cycles.append(
                {
                    "index": cycle_index,
                    "section_id": section["id"],
                    "start_s": round(cursor, 6),
                    "pattern": working,
                    "mutation": mutation,
                }
            )
            cursor += cycle_s
            local_cycle += 1
            cycle_index += 1
    return {
        "family": family,
        "cycle_steps": cycle or None,
        "active_steps": active or None,
        "base_pattern": pattern,
        "step_division": rhythm["step_division"],
        "cycles": cycles,
        "onsets": onsets,
    }
