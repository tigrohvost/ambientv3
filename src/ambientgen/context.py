from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from ambientgen.history import history_records

FORM_ORDER = [
    "slow_bloom",
    "orbit_return",
    "two_waves",
    "drift_interrupt",
    "theme_and_echo",
    "through_composed",
    "harmonic_cloud",
]
MODE_ORDER = ["dorian", "aeolian", "lydian"]
PALETTE_ORDER = [
    "warm_glass",
    "dark_orbit",
    "breathing_air",
    "soft_mineral",
    "distant_signal",
    "deep_organic",
]
PULSE_ORDER = [
    "none",
    "sparse_8",
    "euclidean_3_8",
    "euclidean_5_13",
    "asymmetric_7",
    "broken_arpeggio",
    "long_short_cycle",
    "offbeat_echo",
    "free_low_trigger",
]
SIGNATURE_ORDER = [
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
]


def _least_used(order: list[str], values: list[str], excluded: set[str], count: int) -> list[str]:
    frequencies = Counter(values)
    return sorted(
        (value for value in order if value not in excluded),
        key=lambda value: (frequencies[value], order.index(value)),
    )[:count]


def build_context(output_root: Path, limit: int = 24, source: str = "auto") -> dict[str, Any]:
    records, selected, legacy, warnings = history_records(output_root, limit, source)
    signatures = [record["creative_signature"] for record in records]
    recent = {
        "profiles": [item.get("profile") for item in signatures],
        "forms": [item["form"] for item in signatures],
        "modes": [item["mode"] for item in signatures],
        "root_pitch_classes": [item["root_pitch_class"] for item in signatures],
        "palettes": [item["palette_family"] for item in signatures],
        "pulse_families": [item["pulse_family"] for item in signatures],
        "signature_events": [item["signature_event"] for item in signatures],
    }
    avoid_form_palette = sorted(
        {(item["form"], item["palette_family"]) for item in signatures[-6:]}
    )
    avoid_root_mode = sorted({(item["root_pitch_class"], item["mode"]) for item in signatures[-4:]})
    avoid_routes = []
    for item in signatures[-8:]:
        if item["harmony_route"] not in avoid_routes:
            avoid_routes.append(item["harmony_route"])
    avoid_pulse = []
    if len(signatures) >= 2 and signatures[-1]["pulse_family"] == signatures[-2]["pulse_family"]:
        avoid_pulse = [signatures[-1]["pulse_family"]]
    avoid_signature = sorted(
        {item["signature_event"] for item in signatures[-5:] if item["signature_event"] != "none"}
    )
    excluded_forms = {
        form
        for form, palette in avoid_form_palette
        if any(item["palette_family"] == palette for item in signatures[-2:])
    }
    roots = list(range(12))
    recent_roots = recent["root_pitch_classes"][-4:]
    if recent_roots:
        roots.sort(
            key=lambda root: (
                -min(min((root - other) % 12, (other - root) % 12) for other in recent_roots),
                root,
            )
        )
    recommendations = {
        "prefer_forms": _least_used(FORM_ORDER, recent["forms"], excluded_forms, 3),
        "prefer_modes": _least_used(MODE_ORDER, recent["modes"], set(), 2),
        "prefer_root_pitch_classes": roots[:3],
        "prefer_palettes": _least_used(PALETTE_ORDER, recent["palettes"], set(), 3),
        "prefer_pulse_families": _least_used(
            PULSE_ORDER, recent["pulse_families"], set(avoid_pulse), 3
        ),
        "prefer_signature_events": _least_used(
            SIGNATURE_ORDER, recent["signature_events"], set(avoid_signature), 3
        ),
    }
    return {
        "status": "ok",
        "source": selected,
        "history_count": len(records),
        "legacy_count_ignored": legacy,
        "recent": recent,
        "cooldowns": {
            "avoid_form_palette": [list(item) for item in avoid_form_palette],
            "avoid_root_mode": [list(item) for item in avoid_root_mode],
            "avoid_harmony_routes": avoid_routes,
            "avoid_pulse_family": avoid_pulse,
            "avoid_signature_event": avoid_signature,
        },
        "recommendations": recommendations,
        "warnings": warnings,
    }
