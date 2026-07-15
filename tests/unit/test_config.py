from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from ambientgen.config import load_config
from ambientgen.errors import ConfigError

ROOT = Path(__file__).resolve().parents[2]


def _write(tmp_path: Path, value: object) -> Path:
    path = tmp_path / "config.json"
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "name", ["demo_melodic_orbit.json", "demo_organic_cloud.json", "demo_two_waves_signal.json"]
)
def test_demo_presets_validate(name: str) -> None:
    assert load_config(ROOT / "presets" / name).effective["schema_version"] == 2


def test_normative_examples_validate() -> None:
    package = ROOT / "ambient-radio-v2-spec-and-guide" / "ambient-radio-v2-package"
    assert load_config(package / "example_melodic_orbit.json").track_id.startswith("ar2-")
    assert load_config(package / "example_organic_echo.json").track_id.startswith("ar2-")


def test_unknown_field_rejected(tmp_path: Path) -> None:
    value = json.loads((ROOT / "presets" / "cosmic_pulse.json").read_text())
    value["command"] = "echo unsafe"
    with pytest.raises(ConfigError, match="unknown fields"):
        load_config(_write(tmp_path, value))


def test_bool_integer_rejected(tmp_path: Path) -> None:
    value = json.loads((ROOT / "presets" / "cosmic_pulse.json").read_text())
    value["seed"] = True
    with pytest.raises(ConfigError, match="expected integer"):
        load_config(_write(tmp_path, value))


def test_nan_rejected(tmp_path: Path) -> None:
    path = tmp_path / "nan.json"
    path.write_text('{"schema_version":2,"seed":NaN}', encoding="utf-8")
    with pytest.raises(ConfigError, match="invalid JSON"):
        load_config(path)


def test_v1_organic_clamps(tmp_path: Path) -> None:
    value = json.loads((ROOT / "presets" / "organic_space.json").read_text())
    value["controls"]["pulse"] = 0.9
    value["controls"]["percussion"] = 0.8
    loaded = load_config(_write(tmp_path, value))
    assert loaded.effective["controls"]["pulse"] == 0.25
    assert loaded.effective["controls"]["percussion"] == 0.10
    assert "PROFILE_VALUE_CLAMPED" in loaded.warnings


def test_metadata_does_not_change_track_id(tmp_path: Path) -> None:
    source = json.loads((ROOT / "presets" / "demo_melodic_orbit.json").read_text())
    first = load_config(_write(tmp_path, source))
    changed = copy.deepcopy(source)
    changed["title"] = "Only metadata changed"
    changed["editorial_note"] = "И это тоже только metadata"
    other = tmp_path / "other.json"
    other.write_text(json.dumps(changed, ensure_ascii=False), encoding="utf-8")
    second = load_config(other)
    assert first.track_id == second.track_id
    assert first.config_sha256 == second.config_sha256


def test_installed_v2_schema_matches_package() -> None:
    installed = json.loads((ROOT / "schemas" / "composition.v2.schema.json").read_text())
    source = json.loads(
        (
            ROOT
            / "ambient-radio-v2-spec-and-guide"
            / "ambient-radio-v2-package"
            / "composition.v2.schema.json"
        ).read_text()
    )
    assert installed == source
