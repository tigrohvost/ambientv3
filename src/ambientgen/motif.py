from __future__ import annotations

from typing import Any

from ambientgen.rng import rng_for
from ambientgen.theory import fit_to_range, normalized_contour, normalized_rhythm, scale_midi

REGISTER_RANGES = {
    "low_mid": (48, 67),
    "mid": (55, 74),
    "upper_mid": (62, 81),
    "high": (69, 88),
}


def _transform(
    base_steps: list[int],
    base_durations: list[float],
    action: str,
    allowed: list[str],
    rng: Any,
) -> tuple[list[int], list[float], list[str], int]:
    steps = list(base_steps)
    durations = list(base_durations)
    applied: list[str] = []
    octave_shift = 0
    if action in {"hint", "fragment_head"}:
        length = min(3, len(steps))
        steps, durations = steps[:length], durations[:length]
        applied.append("fragment")
    elif action == "fragment_tail":
        length = min(3, len(steps))
        steps, durations = steps[-length:], durations[-length:]
        applied.append("fragment")
    elif action == "answer":
        steps = steps[:3] + [steps[1], 0]
        durations = durations[:3] + [max(1.0, durations[-2]), max(2.0, durations[-1])]
        applied.append("answer_phrase")
    elif action == "transposed":
        amount = rng.choice((-2, -1, 1, 2, 3))
        steps = [step + amount for step in steps]
        applied.append("diatonic_transpose")
    elif action == "augmented":
        factor = rng.choice((1.5, 2.0))
        durations = [duration * factor for duration in durations]
        applied.append("augmentation")
    elif action == "diminished":
        factor = rng.choice((0.5, 0.75))
        durations = [max(0.25, duration * factor) for duration in durations]
        applied.append("diminution")
    elif action == "echo":
        if len(steps) > 4:
            steps, durations = steps[-4:], durations[-4:]
            applied.append("fragment")
        durations = [duration * 1.5 for duration in durations]
        applied.append("augmentation")
    elif action == "full":
        applied.append("exact")

    optional = [name for name in allowed if name not in applied and name != "exact"]
    if action not in {"hint", "fragment_head", "fragment_tail", "echo"} and optional:
        selected = rng.choice(optional)
        if selected == "diatonic_transpose":
            amount = rng.choice((-2, -1, 1, 2))
            steps = [step + amount for step in steps]
        elif selected == "augmentation":
            durations = [duration * 1.5 for duration in durations]
        elif selected == "diminution":
            durations = [max(0.25, duration * 0.75) for duration in durations]
        elif selected == "contour_inversion":
            anchor = steps[0]
            steps = [anchor - (step - anchor) for step in steps]
        elif selected == "answer_phrase":
            steps = steps[:3] + [steps[1], 0]
            durations = durations[:3] + [1.0, 2.0]
        elif selected == "register_shift":
            octave_shift = rng.choice((-12, 12))
        elif selected == "ornament":
            target = max(range(len(durations)), key=durations.__getitem__)
            neighbor = steps[target] + rng.choice((-1, 1))
            steps.insert(target, neighbor)
            durations[target] = max(0.5, durations[target] - 0.5)
            durations.insert(target, 0.5)
        elif selected == "fragment" and len(steps) > 4:
            steps, durations = steps[:4], durations[:4]
        applied.append(selected)
    return steps, durations, applied or ["exact"], octave_shift


def build_motif(
    config: dict[str, Any], sections: list[dict[str, Any]]
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    motif = config.get("motif")
    if motif is None:
        return None, []
    beat_s = 60.0 / float(config["bpm"])
    duration_min = max(section["end_s"] for section in sections) / 60.0
    presence = float(config["creative_direction"]["melodic_presence"])
    target = round(duration_min * (0.20 + 1.15 * presence))
    if presence >= 0.25 and float(config["duration_s"]) >= 120:
        target = max(2, target)
    target = min(12, max(1, target))
    eligible = [section for section in sections if section["actions"]["melody"] != "absent"]
    if not eligible:
        return {
            "scale_steps": motif["scale_steps"],
            "durations_beats": motif["durations_beats"],
            "normalized_contour": normalized_contour(motif["scale_steps"]),
            "normalized_rhythm": normalized_rhythm(motif["durations_beats"]),
        }, []
    # Section actions are editorial decisions and take precedence over the density formula.
    # At least one phrase is created in every explicitly active melody section.
    target = max(target, len(eligible))
    instances: list[dict[str, Any]] = []
    low, high = REGISTER_RANGES[motif["register"]]
    for index in range(target):
        section = eligible[index % len(eligible)]
        action = section["actions"]["melody"]
        local_rng = rng_for(int(config["seed"]), f"motif-instance:{index}")
        steps, durations, transformations, octave_shift = _transform(
            list(motif["scale_steps"]),
            [float(value) for value in motif["durations_beats"]],
            action,
            list(motif["transformations"]),
            local_rng,
        )
        if index > 0 and transformations == ["exact"]:
            amount = local_rng.choice((-1, 1, 2))
            steps = [step + amount for step in steps]
            transformations = ["diatonic_transpose"]
        phrase_beats = sum(durations)
        phrase_s = phrase_beats * beat_s
        section_span = float(section["end_s"]) - float(section["start_s"])
        slot = (index // len(eligible) + 1) / (target // len(eligible) + 2)
        start_s = float(section["start_s"]) + max(beat_s * 2, section_span * slot)
        start_s = round(start_s / (beat_s / 2)) * (beat_s / 2)
        if start_s + phrase_s > float(section["end_s"]) - beat_s:
            start_s = max(
                float(section["start_s"]) + beat_s, float(section["end_s"]) - phrase_s - beat_s
            )
        humanize = local_rng.uniform(-0.03, 0.03)
        start_s = max(float(section["start_s"]), start_s + humanize)
        notes: list[dict[str, Any]] = []
        cursor = start_s
        for note_index, (step, duration_beats) in enumerate(zip(steps, durations, strict=True)):
            midi = scale_midi(int(config["root_midi"]), str(config["mode"]), step) + octave_shift
            midi = fit_to_range(midi, low, high)
            note_s = duration_beats * beat_s
            if cursor >= float(section["end_s"]) - 0.1:
                break
            note_s = min(note_s, float(section["end_s"]) - cursor)
            notes.append(
                {
                    "index": note_index,
                    "midi": midi,
                    "scale_step": step,
                    "start_s": round(cursor, 6),
                    "duration_s": round(max(0.1, note_s), 6),
                    "is_color_note": False,
                }
            )
            cursor += note_s
        instances.append(
            {
                "index": index,
                "section_id": section["id"],
                "action": action,
                "transformations": transformations[:2],
                "start_s": round(start_s, 6),
                "notes": notes,
                "repairs": [],
            }
        )
    definition = {
        "scale_steps": motif["scale_steps"],
        "durations_beats": motif["durations_beats"],
        "normalized_contour": normalized_contour(motif["scale_steps"]),
        "normalized_rhythm": normalized_rhythm(motif["durations_beats"]),
        "register": motif["register"],
        "character": motif["character"],
        "harmonic_anchor": motif["harmonic_anchor"],
    }
    return definition, instances
