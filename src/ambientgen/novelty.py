from __future__ import annotations

from statistics import mean
from typing import Any


def _sequence(left: list[Any], right: list[Any]) -> float:
    if not left and not right:
        return 1.0
    rows = list(range(len(right) + 1))
    for i, left_value in enumerate(left, 1):
        next_row = [i]
        for j, right_value in enumerate(right, 1):
            next_row.append(
                min(next_row[-1] + 1, rows[j] + 1, rows[j - 1] + (left_value != right_value))
            )
        rows = next_row
    return 1.0 - rows[-1] / max(len(left), len(right), 1)


def _jaccard(left: list[Any], right: list[Any]) -> float:
    union = set(left) | set(right)
    return len(set(left) & set(right)) / len(union) if union else 1.0


def _numeric(left: list[float], right: list[float]) -> float:
    if not left and not right:
        return 1.0
    if len(left) != len(right) or not left:
        return 0.0
    return max(
        0.0,
        min(
            1.0,
            mean(
                max(0.0, 1.0 - abs(float(a) - float(b))) for a, b in zip(left, right, strict=True)
            ),
        ),
    )


def compare_signatures(
    left: dict[str, Any], right: dict[str, Any]
) -> tuple[float, dict[str, float]]:
    form = 0.50 * (left["form"] == right["form"]) + 0.50 * _sequence(
        left["section_roles"], right["section_roles"]
    )
    section_axes = [
        _numeric(left["section_curve"][axis], right["section_curve"][axis])
        for axis in ("energy", "brightness", "motion", "space")
    ]
    section_curve = mean(section_axes)
    root_distance = min(
        (int(left["root_pitch_class"]) - int(right["root_pitch_class"])) % 12,
        (int(right["root_pitch_class"]) - int(left["root_pitch_class"])) % 12,
    )
    tonality = 0.60 * (left["mode"] == right["mode"]) + 0.40 * (1.0 - root_distance / 6.0)
    harmony = (
        0.60 * _sequence(left["harmony_route"], right["harmony_route"])
        + 0.30 * _jaccard(left["chord_palette"], right["chord_palette"])
        + 0.10 * (left["pedal_policy"] == right["pedal_policy"])
    )
    if left["motif_enabled"] and right["motif_enabled"]:
        motif = (
            0.55 * _sequence(left["motif_contour"], right["motif_contour"])
            + 0.25 * _sequence(left["motif_rhythm"], right["motif_rhythm"])
            + 0.10 * (left["motif_register"] == right["motif_register"])
            + 0.10 * (left["motif_anchor"] == right["motif_anchor"])
        )
    elif not left["motif_enabled"] and not right["motif_enabled"]:
        motif = 0.50
    else:
        motif = 0.0
    left_cycle = left.get("pulse_cycle_steps") or 0
    right_cycle = right.get("pulse_cycle_steps") or 0
    cycle_similarity = 1.0 - abs(left_cycle - right_cycle) / max(left_cycle, right_cycle, 1)
    left_ratio = (left.get("pulse_active_steps") or 0) / max(left_cycle, 1)
    right_ratio = (right.get("pulse_active_steps") or 0) / max(right_cycle, 1)
    rhythm = (
        0.65 * (left["pulse_family"] == right["pulse_family"])
        + 0.20 * cycle_similarity
        + 0.15 * (1.0 - abs(left_ratio - right_ratio))
    )
    palette = 0.75 * (left["palette_family"] == right["palette_family"]) + 0.25 * (
        left["palette_variation"] == right["palette_variation"]
    )
    signature_event = float(left["signature_event"] == right["signature_event"])
    axes = {
        "form": form,
        "section_curve": section_curve,
        "tonality": tonality,
        "harmony": harmony,
        "motif": motif,
        "rhythm": rhythm,
        "palette": palette,
        "signature_event": signature_event,
    }
    score = (
        0.12 * form
        + 0.10 * section_curve
        + 0.08 * tonality
        + 0.18 * harmony
        + 0.22 * motif
        + 0.12 * rhythm
        + 0.10 * palette
        + 0.08 * signature_event
    )
    return round(score, 6), {key: round(value, 6) for key, value in axes.items()}


def hard_conflicts(signature: dict[str, Any], recent: list[dict[str, Any]]) -> list[str]:
    signatures = [record["creative_signature"] for record in recent]
    conflicts: list[str] = []
    if any(
        (item["form"], item["palette_family"]) == (signature["form"], signature["palette_family"])
        for item in signatures[-6:]
    ):
        conflicts.append("SAME_FORM_PALETTE_WITHIN_6")
    if any(
        (item["root_pitch_class"], item["mode"])
        == (signature["root_pitch_class"], signature["mode"])
        for item in signatures[-4:]
    ):
        conflicts.append("SAME_ROOT_MODE_WITHIN_4")
    if any(item["harmony_route"] == signature["harmony_route"] for item in signatures[-8:]):
        conflicts.append("SAME_HARMONY_ROUTE_WITHIN_8")
    if len(signatures) >= 2 and all(
        item["pulse_family"] == signature["pulse_family"] for item in signatures[-2:]
    ):
        conflicts.append("THIRD_SAME_PULSE_FAMILY")
    if signature["motif_enabled"] and any(
        item["motif_enabled"]
        and item["motif_contour"] == signature["motif_contour"]
        and item["motif_rhythm"] == signature["motif_rhythm"]
        for item in signatures[-20:]
    ):
        conflicts.append("SAME_MOTIF_WITHIN_20")
    if signature["signature_event"] != "none" and any(
        item["signature_event"] == signature["signature_event"] for item in signatures[-5:]
    ):
        conflicts.append("SAME_SIGNATURE_EVENT_WITHIN_5")
    return conflicts


def evaluate_novelty(
    signature: dict[str, Any], recent: list[dict[str, Any]], threshold: float
) -> dict[str, Any]:
    comparisons = []
    for record in recent:
        similarity, axes = compare_signatures(signature, record["creative_signature"])
        comparisons.append((similarity, str(record["track_id"]), axes))
    comparisons.sort(reverse=True, key=lambda item: (item[0], item[1]))
    if comparisons:
        maximum = comparisons[0][0]
        top_mean = mean(item[0] for item in comparisons[:3])
        aggregate = 0.70 * maximum + 0.30 * top_mean
        score = 1.0 - aggregate
        nearest_id = comparisons[0][1]
        axes = comparisons[0][2]
    else:
        score, maximum, nearest_id, axes = 1.0, 0.0, None, {}
    return {
        "score": round(score, 6),
        "threshold": threshold,
        "nearest_track_id": nearest_id,
        "nearest_similarity": round(maximum, 6),
        "hard_conflicts": hard_conflicts(signature, recent),
        "axis_similarity": axes,
    }
