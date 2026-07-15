from __future__ import annotations

from typing import Any

from ambientgen.errors import ComposeError


def _max_polyphony(events: list[dict[str, Any]]) -> int:
    points: list[tuple[float, int]] = []
    for event in events:
        if event["instrument"] == "master":
            continue
        start = float(event["start_s"])
        end = start + float(event["duration_s"])
        points.append((start, 1))
        points.append((end, -1))
    active = maximum = 0
    for _time, delta in sorted(points, key=lambda item: (item[0], item[1])):
        active += delta
        maximum = max(maximum, active)
    return maximum


def validate_plan(config: dict[str, Any], plan: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    events = plan["events"]
    duration = float(plan["duration_s"])
    content_end = float(plan["content_end_s"])
    if len(events) > 20_000:
        raise ComposeError("event count exceeds 20000", "PLAN_EVENT_LIMIT")
    for index, event in enumerate(events):
        start = float(event["start_s"])
        event_duration = float(event["duration_s"])
        if start < -1e-6 or event_duration <= 0 or start + event_duration > duration + 1e-3:
            raise ComposeError(f"event {index} is outside track bounds", "PLAN_EVENT_BOUNDS")
        if event["instrument"] not in {"master", "drone", "texture"} and start > content_end + 1e-6:
            raise ComposeError(
                f"event {index} starts after content_end", "PLAN_EVENT_AFTER_CONTENT"
            )
        midi = event["params"].get("midi")
        if midi is not None and not 24 <= int(midi) <= 96:
            raise ComposeError(f"event {index} MIDI is outside 24..96", "PLAN_PITCH_BOUNDS")
    polyphony = _max_polyphony(events)
    if polyphony > 32:
        raise ComposeError(
            f"estimated max polyphony {polyphony} exceeds 32", "PLAN_POLYPHONY_TOO_HIGH"
        )
    motif_instances = plan.get("motif_instances", [])
    melody_notes = sum(len(item["notes"]) for item in motif_instances)
    minutes = content_end / 60.0
    melody_rate = melody_notes / max(minutes, 0.01)
    if melody_rate > 24.0:
        raise ComposeError(f"melody density {melody_rate:.2f}/min exceeds 24", "MOTIF_TOO_DENSE")
    presence = float(config.get("creative_direction", {}).get("melodic_presence", 0.0))
    if (
        config["schema_version"] == 2
        and config.get("motif")
        and duration >= 120
        and presence >= 0.25
    ):
        if len(motif_instances) < 2:
            raise ComposeError("motif needs at least two instances", "MOTIF_INSTANCE_MISSING")
        if all(item["transformations"] == ["exact"] for item in motif_instances):
            raise ComposeError("motif is not varied", "MOTIF_NOT_VARIATED")
    phrase_spans = []
    for instance in motif_instances:
        if instance["notes"]:
            start = min(float(note["start_s"]) for note in instance["notes"])
            end = max(
                float(note["start_s"]) + float(note["duration_s"]) for note in instance["notes"]
            )
            phrase_spans.append(max(0.0, end - start))
    melody_silence = max(0.0, 1.0 - sum(phrase_spans) / max(content_end, 0.01))
    pulse_onsets = len(plan.get("rhythm_plan", {}).get("onsets", []))
    pulse_rate = pulse_onsets / max(minutes, 0.01)
    if config["profile"] == "organic_space" and pulse_rate > 20.0 + 1e-6:
        raise ComposeError(
            f"organic pulse density {pulse_rate:.2f}/min exceeds 20", "PULSE_TOO_DENSE"
        )
    signature = plan.get("signature_event", {})
    if (
        config["schema_version"] == 2
        and signature.get("type") != "none"
        and (
            not signature.get("section_id")
            or float(signature["end_s"]) <= float(signature["start_s"])
        )
    ):
        raise ComposeError(
            "signature event has no measurable window", "SIGNATURE_EVENT_NOT_REALIZED"
        )
    if signature.get("type") == "motif_reveal":
        full_instances = [item for item in motif_instances if item["action"] == "full"]
        if not full_instances or float(full_instances[0]["start_s"]) <= content_end * 0.50:
            raise ComposeError(
                "full motif was not revealed after 50% content",
                "MOTIF_REVEALED_TOO_EARLY",
            )
    section_ranges = {
        axis: round(
            max(float(item["controls"][axis]) for item in plan["sections"])
            - min(float(item["controls"][axis]) for item in plan["sections"]),
            3,
        )
        for axis in ("energy", "brightness", "motion", "space")
    }
    metrics = {
        "sections": len(plan["sections"]),
        "section_control_ranges": section_ranges,
        "harmony_blocks": len(plan["harmony_blocks"]),
        "unique_degrees": len({item["scale_degree"] for item in plan["harmony_blocks"]}),
        "unique_voicings": len({item["voicing"] for item in plan["harmony_blocks"]}),
        "melody_phrases": len(motif_instances),
        "melody_notes": melody_notes,
        "melody_notes_per_minute": round(melody_rate, 3),
        "melody_silence_ratio": round(melody_silence, 3),
        "pulse_onsets": pulse_onsets,
        "pulse_onsets_per_minute": round(pulse_rate, 3),
        "estimated_max_polyphony": polyphony,
        "signature_event_realized": signature.get("type") == "none"
        or bool(signature.get("section_id")),
        "events": len(events),
    }
    warnings: list[str] = []
    if motif_instances and melody_rate < 3:
        warnings.append("LOW_MELODIC_DENSITY")
    if melody_rate > 18:
        warnings.append("HIGH_MELODIC_DENSITY")
    return metrics, warnings
