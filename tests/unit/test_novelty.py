from __future__ import annotations

from pathlib import Path

from ambientgen.composer import compose
from ambientgen.config import load_config
from ambientgen.novelty import compare_signatures, evaluate_novelty

ROOT = Path(__file__).resolve().parents[2]


def _signature(name: str):
    loaded = load_config(ROOT / "presets" / name)
    return compose(loaded.effective, loaded.track_id)["creative_signature"]


def test_no_history_is_maximally_novel() -> None:
    report = evaluate_novelty(_signature("demo_melodic_orbit.json"), [], 0.38)
    assert report["score"] == 1.0
    assert report["hard_conflicts"] == []


def test_exact_signature_is_rejected() -> None:
    signature = _signature("demo_melodic_orbit.json")
    report = evaluate_novelty(
        signature, [{"track_id": "old", "creative_signature": signature}], 0.38
    )
    assert report["score"] == 0.0
    assert "SAME_FORM_PALETTE_WITHIN_6" in report["hard_conflicts"]
    assert "SAME_MOTIF_WITHIN_20" in report["hard_conflicts"]


def test_distinct_demo_signatures_differ() -> None:
    left = _signature("demo_melodic_orbit.json")
    right = _signature("demo_organic_cloud.json")
    score, axes = compare_signatures(left, right)
    assert score < 0.62
    assert axes["motif"] == 0.0
    assert axes["palette"] == 0.0
