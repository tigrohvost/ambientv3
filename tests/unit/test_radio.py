from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from ambientgen.config import load_config_value
from ambientgen.errors import ConfigError
from ambientgen.radio import (
    blueprint_from_preset,
    build_radio_blueprint,
    compatible_metadata,
    render_request_to_radio,
)


@pytest.mark.parametrize("level", [0.0, 0.5, 1.0])
@pytest.mark.parametrize(
    "style, expected_form",
    [
        ("organic_lullaby_console", "harmonic_cloud"),
        ("psybient_bell_melody", "two_waves"),
        ("console_theme_ambient", "orbit_return"),
    ],
)
def test_radio_blueprint_grid_is_always_strictly_valid(style, expected_form, level):
    mood = {axis: level for axis in ("energy", "brightness", "density", "glitch", "warmth")}
    blueprint = build_radio_blueprint(seed=8123, duration_s=180, mood=mood, style=style)

    loaded = load_config_value(blueprint)
    assert loaded.effective["creative_direction"]["form"] == expected_form
    assert loaded.effective["seed"] == 8123


def test_radio_mood_changes_macro_composition_not_only_metadata():
    quiet = build_radio_blueprint(
        seed=42,
        mood={"energy": 0.1, "brightness": 0.2, "density": 0.2, "warmth": 0.9},
    )
    active = build_radio_blueprint(
        seed=42,
        mood={"energy": 0.9, "brightness": 0.8, "density": 0.9, "warmth": 0.2},
    )

    assert quiet["creative_direction"]["form"] == "harmonic_cloud"
    assert active["creative_direction"]["form"] == "two_waves"
    assert quiet["bpm"] < active["bpm"]
    assert quiet["sections"] != active["sections"]
    assert quiet["palette"] != active["palette"]


def test_rain_can_choose_safe_high_level_composition_controls():
    blueprint = build_radio_blueprint(
        seed=99,
        mood={"energy": 0.5, "brightness": 0.5, "density": 0.5},
        request={
            "form": "orbit_return",
            "title": "Rain's North Window",
            "root": "F#",
            "mode": "lydian",
            "palette": "soft_mineral",
            "pulse_family": "none",
            "character": ["austere", "luminous"],
            "melodic_presence": 0.7,
            "continuity": 0.88,
            "surprise": 0.2,
            "signature_event": "false_return",
        },
    )

    assert blueprint["title"] == "Rain's North Window"
    assert blueprint["root_midi"] % 12 == 6
    assert blueprint["mode"] == "lydian"
    assert blueprint["palette"]["family"] == "soft_mineral"
    assert blueprint["rhythm"]["pulse_family"] == "none"
    assert all(section["pulse_action"] == "absent" for section in blueprint["sections"])
    assert blueprint["creative_direction"]["signature_event"] == "false_return"


def test_full_blueprint_path_keeps_the_original_strict_contract():
    # A full blueprint gives Rain all v2 controls, but validation remains the
    # same as the public AmbientGen CLI.
    valid = build_radio_blueprint(seed=7, request={"form": "two_waves"})
    assert build_radio_blueprint(seed=1, request={"blueprint": valid}) == valid

    invalid = dict(valid)
    invalid["shell"] = "rm -rf /"
    with pytest.raises(ConfigError):
        build_radio_blueprint(seed=1, request={"blueprint": invalid})


def test_legacy_rain_preset_and_agent_intent_map_without_importing_rain_modules():
    control = SimpleNamespace(style_force="psybient_bell_melody")
    intent = SimpleNamespace(
        requested_mood={
            "energy": 0.7,
            "brightness": 0.4,
            "density": 0.8,
            "glitch": 0.3,
            "warmth": 0.4,
        },
        control=control,
    )
    preset = SimpleNamespace(
        seed=123,
        duration=120,
        root_offset=3,
        mode="dorian",
        generation_intent=intent,
    )

    blueprint = blueprint_from_preset(preset)
    assert blueprint["creative_direction"]["form"] == "two_waves"
    assert blueprint["duration_s"] == 120
    assert blueprint["root_midi"] == 48


def test_compatible_metadata_exposes_the_resolved_mood():
    preset = SimpleNamespace(
        seed=55,
        duration=180,
        mode="dorian",
        requested_mood={"energy": 0.8, "warmth": 0.2},
    )

    blueprint_from_preset(preset)
    metadata = compatible_metadata(preset)

    assert metadata["mood"]["requested"]["energy"] == 0.8
    assert metadata["mood"]["requested"]["warmth"] == 0.2
    assert set(metadata["mood"]["requested"]) == {
        "energy",
        "brightness",
        "density",
        "glitch",
        "warmth",
    }


def test_direct_radio_publish_makes_sidecar_visible_before_mp3(monkeypatch, tmp_path):
    published_with_metadata = []

    def fake_render(preset, destination):
        blueprint_from_preset(preset)
        preset.track_title = "Atomic North"
        preset.melodic_style = "orbit_return"
        preset.melodic_microstyle = "warm_glass"
        preset.melodic_root = "A"
        preset.melodic_mode = "dorian"
        preset.audio_metrics = {}
        preset.composition_metrics = {}
        preset.composition_signature = {}
        preset.ambientgen_track_id = "test-track"
        preset.ambientgen_manifest = str(tmp_path / "manifest.json")
        preset.ambientgen_output_root = str(tmp_path)
        with open(destination, "wb") as handle:
            handle.write(b"MP3")
        return destination

    real_replace = os.replace

    def observing_replace(source, destination):
        destination_text = os.fspath(destination)
        if destination_text.endswith(".mp3"):
            sidecar = destination_text + ".json"
            published_with_metadata.append(os.path.isfile(sidecar))
            assert json.loads(Path(sidecar).read_text(encoding="utf-8"))["title"] == "Atomic North"
        return real_replace(source, destination)

    monkeypatch.setattr("ambientgen.radio.render_track", fake_render)
    monkeypatch.setattr("ambientgen.radio.os.replace", observing_replace)

    result = render_request_to_radio(
        {"seed": 77, "mood": {"energy": 0.7}},
        static_dir=str(tmp_path / "radio_static"),
    )

    assert published_with_metadata == [True]
    assert os.path.isfile(result["mp3"])
    assert result["meta"]["mood"]["requested"]["energy"] == 0.7
