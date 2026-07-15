from __future__ import annotations

import json
from pathlib import Path

import pytest

from ambientgen.config import load_config
from ambientgen.doctor import doctor
from ambientgen.evaluation import evaluate_loaded
from ambientgen.pipeline import generate_loaded

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.integration
def test_doctor(tmp_path: Path) -> None:
    assert doctor(tmp_path)["status"] == "ok"


@pytest.mark.integration
def test_smoke_render_and_idempotency(tmp_path: Path) -> None:
    loaded = load_config(ROOT / "tests" / "fixtures" / "smoke_v2.json")
    first = generate_loaded(loaded, tmp_path)
    second = generate_loaded(loaded, tmp_path)
    assert first["status"] == "ready"
    assert second["existing"] is True
    manifest = json.loads(Path(first["manifest_path"]).read_text())
    assert manifest["audio"]["codec"] == "flac"
    assert manifest["audio"]["sample_rate"] == 48000
    assert manifest["audio"]["channels"] == 2
    evaluation, _novelty = evaluate_loaded(loaded, tmp_path)
    assert evaluation["status"] == "existing"
    assert evaluation["novelty"]["score"] == 1.0
    assert evaluation["novelty"]["hard_conflicts"] == []
