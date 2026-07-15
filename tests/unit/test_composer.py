from __future__ import annotations

import copy
from pathlib import Path

from ambientgen.canonical import canonical_bytes
from ambientgen.composer import compose
from ambientgen.config import load_config
from ambientgen.csd_builder import build_csd
from ambientgen.rng import derive_seed, rng_for

ROOT = Path(__file__).resolve().parents[2]


def _loaded(name: str = "demo_melodic_orbit.json"):
    return load_config(ROOT / "presets" / name)


def test_plan_is_byte_deterministic() -> None:
    loaded = _loaded()
    left = compose(loaded.effective, loaded.track_id, loaded.warnings)
    right = compose(loaded.effective, loaded.track_id, loaded.warnings)
    assert canonical_bytes(left) == canonical_bytes(right)


def test_metadata_does_not_change_plan() -> None:
    loaded = _loaded()
    changed = copy.deepcopy(loaded.effective)
    changed["title"] = "Different metadata"
    changed["editorial_note"] = "Different note"
    assert canonical_bytes(compose(loaded.effective, loaded.track_id)) == canonical_bytes(
        compose(changed, loaded.track_id)
    )


def test_events_sorted_and_bounded() -> None:
    loaded = _loaded("demo_two_waves_signal.json")
    plan = compose(loaded.effective, loaded.track_id)
    order = {
        "drone": 10,
        "pad": 20,
        "pulse": 30,
        "melody": 35,
        "shimmer": 40,
        "percussion": 50,
        "texture": 60,
        "master": 900,
    }
    keys = [
        (event["start_s"], order[event["instrument"]], event["stable_index"])
        for event in plan["events"]
    ]
    assert keys == sorted(keys)
    assert all(0 <= event["start_s"] < 180 for event in plan["events"])
    assert all(event["start_s"] + event["duration_s"] <= 180.001 for event in plan["events"])


def test_beatless_plan_has_no_pulse() -> None:
    loaded = _loaded("demo_organic_cloud.json")
    plan = compose(loaded.effective, loaded.track_id)
    assert plan["rhythm_plan"]["family"] == "none"
    assert plan["metrics"]["pulse_onsets"] == 0
    assert plan["motif_definition"] is None


def test_motif_reveal_is_full_and_late() -> None:
    loaded = _loaded("demo_melodic_orbit.json")
    plan = compose(loaded.effective, loaded.track_id)
    full = [item for item in plan["motif_instances"] if item["action"] == "full"]
    assert full
    assert full[0]["start_s"] > plan["content_end_s"] * 0.5
    assert plan["signature_event"]["start_s"] == full[0]["start_s"]


def test_rng_domains_are_stable_and_separate() -> None:
    assert derive_seed(42, "harmony") == derive_seed(42, "harmony")
    assert derive_seed(42, "harmony") != derive_seed(42, "motif")
    assert rng_for(42, "harmony").random() == rng_for(42, "harmony").random()


def test_csd_has_only_numeric_score_and_no_placeholders() -> None:
    loaded = _loaded()
    plan = compose(loaded.effective, loaded.track_id)
    csd = build_csd(loaded.effective["seed"], loaded.effective["duration_s"], plan["events"])
    assert "__" not in csd
    assert "instr 35" in csd
    assert "i 900" in csd


def test_v1_plan_path_is_available() -> None:
    loaded = _loaded("cosmic_pulse.json")
    plan = compose(loaded.effective, loaded.track_id)
    assert plan["schema_version"] == 1
    assert "creative_signature" not in plan
    assert plan["events"]
