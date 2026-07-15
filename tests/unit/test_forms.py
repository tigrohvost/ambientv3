from __future__ import annotations

import pytest

from ambientgen.config import _validate_form
from ambientgen.errors import ConfigError


def _section(
    role: str,
    energy: float,
    *,
    weight: float = 0.2,
    focus: str = "pad",
    melody: str = "absent",
    pulse: str = "absent",
    harmony: str = "normal",
):
    return {
        "role": role,
        "weight": weight,
        "energy": energy,
        "brightness": 0.3,
        "motion": 0.2,
        "space": 0.8,
        "focus": focus,
        "melody_action": melody,
        "pulse_action": pulse,
        "harmony_action": harmony,
    }


def test_slow_bloom_form() -> None:
    sections = [
        _section("emergence", 0.1, weight=0.25),
        _section("establish", 0.25, weight=0.3),
        _section("reveal", 0.6, weight=0.3, focus="melody"),
        _section("coda", 0.3, weight=0.15),
    ]
    _validate_form(
        "slow_bloom", sections, {"route": ["home", "color", "open_end"], "cadence": "open"}, True
    )


def test_orbit_return_form() -> None:
    sections = [
        _section("emergence", 0.1),
        _section("wander", 0.5),
        _section("reveal", 0.65),
        _section("return", 0.25, focus="balanced"),
    ]
    sections[-1]["brightness"] = 0.48
    sections[-1]["motion"] = 0.10
    _validate_form(
        "orbit_return", sections, {"route": ["home", "away", "return"], "cadence": "home"}, True
    )


def test_two_waves_form() -> None:
    sections = [
        _section("emergence", 0.1),
        _section("establish", 0.55, melody="hint", pulse="base"),
        _section("suspension", 0.2, focus="texture"),
        _section("reveal", 0.65, melody="full", pulse="mutated"),
        _section("dissolve", 0.2),
    ]
    _validate_form(
        "two_waves", sections, {"route": ["home", "color", "return"], "cadence": "home"}, True
    )


def test_drift_interrupt_form() -> None:
    sections = [
        _section("emergence", 0.3, weight=0.2),
        _section("wander", 0.5, weight=0.2, pulse="base"),
        _section("suspension", 0.15, weight=0.2, focus="texture"),
        _section("reveal", 0.55, weight=0.2, melody="hint"),
        _section("dissolve", 0.25, weight=0.2),
    ]
    _validate_form(
        "drift_interrupt",
        sections,
        {"route": ["home", "float", "open_end"], "cadence": "open"},
        True,
    )


def test_theme_and_echo_form() -> None:
    sections = [
        _section("establish", 0.2, melody="hint"),
        _section("reveal", 0.4, melody="full"),
        _section("suspension", 0.15),
        _section("wander", 0.35),
        _section("return", 0.2, melody="echo"),
    ]
    _validate_form(
        "theme_and_echo",
        sections,
        {"route": ["home", "color", "open_end"], "cadence": "open"},
        True,
    )


def test_through_composed_form() -> None:
    sections = [
        _section("emergence", 0.15, harmony="slow"),
        _section("establish", 0.3, harmony="color"),
        _section("wander", 0.5, harmony="depart"),
        _section("coda", 0.2, harmony="open"),
    ]
    _validate_form(
        "through_composed",
        sections,
        {"route": ["home", "color", "away", "open_end"], "cadence": "open"},
        False,
    )


def test_harmonic_cloud_form() -> None:
    sections = [
        _section("emergence", 0.15),
        _section("suspension", 0.25, focus="texture"),
        _section("wander", 0.3),
        _section("coda", 0.15),
    ]
    _validate_form(
        "harmonic_cloud",
        sections,
        {"route": ["float", "color", "open_end"], "cadence": "open"},
        False,
    )


def test_bad_orbit_rejected() -> None:
    with pytest.raises(ConfigError):
        _validate_form(
            "orbit_return",
            [_section("emergence", 0.1), _section("return", 0.2)],
            {"route": ["home", "return"], "cadence": "home"},
            False,
        )
