from __future__ import annotations

from typing import Any

from ambientgen.character import combine_biases
from ambientgen.creative_signature import build_creative_signature
from ambientgen.events import build_events
from ambientgen.harmony_v2 import build_harmony
from ambientgen.motif import build_motif
from ambientgen.palettes import resolve_palette
from ambientgen.plan_qa import validate_plan
from ambientgen.rhythm_v2 import build_rhythm
from ambientgen.sections import allocate_sections, content_end
from ambientgen.signature_events import realize_signature
from ambientgen.theory import SCALES


def compose_v2(
    config: dict[str, Any], track_id: str, config_warnings: tuple[str, ...] = ()
) -> dict[str, Any]:
    sections = allocate_sections(config)
    harmony = build_harmony(config, sections)
    motif_definition, motif_instances = build_motif(config, sections)
    rhythm_plan = build_rhythm(config, sections)
    palette = resolve_palette(config["palette"])
    character_biases = combine_biases(list(config["creative_direction"]["character"]))
    signature = realize_signature(config, sections, harmony, motif_instances)
    events = build_events(
        config,
        sections,
        harmony,
        motif_instances,
        rhythm_plan,
        palette,
        signature,
        character_biases,
    )
    bpm = float(config["bpm"])
    plan: dict[str, Any] = {
        "schema_version": 2,
        "track_id": track_id,
        "seed": int(config["seed"]),
        "duration_s": float(config["duration_s"]),
        "content_end_s": round(content_end(float(config["duration_s"])), 6),
        "sample_rate": 48000,
        "tempo": {
            "bpm": int(config["bpm"]),
            "beat_s": round(60.0 / bpm, 10),
            "bar_s": round(240.0 / bpm, 10),
            "time_signature": [4, 4],
        },
        "key": {
            "root_midi": int(config["root_midi"]),
            "root_pitch_class": int(config["root_midi"]) % 12,
            "mode": config["mode"],
            "scale_intervals": list(SCALES[str(config["mode"])]),
        },
        "creative_direction": config["creative_direction"],
        "applied_character_biases": character_biases,
        "effective_palette": palette,
        "sections": sections,
        "harmony_blocks": harmony,
        "motif_definition": motif_definition,
        "motif_instances": motif_instances,
        "rhythm_plan": rhythm_plan,
        "signature_event": signature,
        "events": events,
        "creative_signature": {},
        "metrics": {},
        "warnings": list(config_warnings),
    }
    plan["creative_signature"] = build_creative_signature(config, plan)
    metrics, qa_warnings = validate_plan(config, plan)
    plan["metrics"] = metrics
    plan["warnings"] = list(dict.fromkeys([*config_warnings, *qa_warnings]))
    return plan
