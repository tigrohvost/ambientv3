from __future__ import annotations

from typing import Any

from ambientgen.rng import rng_for
from ambientgen.theory import FUNCTION_DEGREES, VOICINGS, fit_to_range, scale_midi, voice_lead


def _nearest_block(value: float) -> int:
    return min((4, 6, 8, 12), key=lambda candidate: (abs(candidate - value), candidate))


def _block_sizes(total_bars: int, target: int) -> list[int]:
    if total_bars <= target + 1:
        return [total_bars]
    count = max(1, round(total_bars / target))
    while total_bars / count < 2 and count > 1:
        count -= 1
    base, remainder = divmod(total_bars, count)
    return [base + (1 if index < remainder else 0) for index in range(count)]


def _route_function(route: list[str], progress: float, action: str) -> str:
    if action == "color":
        return "color"
    if action == "depart":
        candidates = [item for item in route if item in {"away", "float"}]
        if candidates:
            return candidates[min(int(progress * len(candidates)), len(candidates) - 1)]
    if action == "return":
        return "return" if "return" in route else "home"
    if action == "open":
        return "open_end" if "open_end" in route else "suspend"
    return route[min(int(progress * len(route)), len(route) - 1)]


def build_harmony(config: dict[str, Any], sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    harmony = config["harmony"]
    seed = int(config["seed"])
    mode = str(config["mode"])
    root = int(config["root_midi"])
    bpm = float(config["bpm"])
    bar_s = 240.0 / bpm
    route = list(harmony["route"])
    palette = list(harmony["chord_palette"])
    rng = rng_for(seed, "harmony")
    voicing_rng = rng_for(seed, "voicing")
    descriptors: list[tuple[dict[str, Any], int, int]] = []
    for section in sections:
        action = section["actions"]["harmony"]
        target = _nearest_block(12 - 10 * float(harmony["harmonic_motion"]))
        if action == "hold":
            target *= 2
        elif action == "slow":
            target = round(target * 1.5)
        sizes = _block_sizes(int(section["bars"]), target)
        cursor = int(section["start_bar"])
        for size in sizes:
            descriptors.append((section, cursor, size))
            cursor += size
    result: list[dict[str, Any]] = []
    previous_notes: list[int] | None = None
    previous_degree: int | None = None
    for index, (section, start_bar, bars) in enumerate(descriptors):
        progress = index / max(1, len(descriptors) - 1)
        function = _route_function(route, progress, section["actions"]["harmony"])
        degrees = list(FUNCTION_DEGREES[mode][function])
        rng.shuffle(degrees)
        degree = degrees[0]
        if (
            degree == previous_degree
            and len(degrees) > 1
            and section["actions"]["harmony"] != "hold"
        ):
            degree = degrees[1]
        previous_degree = degree
        voicing_choices = list(palette)
        if section["actions"]["harmony"] == "color":
            voicing_choices.sort(
                key=lambda name: name not in {"cluster_high", "minor6", "open_seventh", "add9"}
            )
        else:
            voicing_rng.shuffle(voicing_choices)
        voicing = voicing_choices[index % len(voicing_choices)]
        raw_notes = [scale_midi(root, mode, degree + offset) for offset in VOICINGS[voicing]]
        low = 52 if voicing == "cluster_high" else 45
        notes = sorted(fit_to_range(note, low, 88) for note in raw_notes)
        notes = [fit_to_range(note, low, 88) for note in voice_lead(notes, previous_notes)]
        notes = sorted(dict.fromkeys(notes))
        while len(notes) < 3:
            notes.append(fit_to_range(notes[-1] + 12, low, 88))
        notes = notes[:5]
        previous_notes = notes
        policy = harmony["pedal_policy"]
        if policy in {"tonic", "mostly_tonic"} or (policy == "wandering" and index % 3):
            pedal = root - 12
        elif policy == "none":
            pedal = None
        else:
            pedal = scale_midi(root - 12, mode, degree)
        start_s = start_bar * bar_s
        end_s = min(float(section["end_s"]), (start_bar + bars) * bar_s)
        result.append(
            {
                "index": index,
                "section_id": section["id"],
                "function": function,
                "scale_degree": degree,
                "voicing": voicing,
                "notes_midi": notes,
                "pedal_midi": pedal,
                "start_bar": start_bar,
                "bars": bars,
                "start_s": round(start_s, 6),
                "duration_s": round(max(0.25, end_s - start_s), 6),
            }
        )
    return result
