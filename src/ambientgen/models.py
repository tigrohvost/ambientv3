from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any, TypeAlias

Number: TypeAlias = int | float


class Form(StrEnum):
    SLOW_BLOOM = "slow_bloom"
    ORBIT_RETURN = "orbit_return"
    TWO_WAVES = "two_waves"
    DRIFT_INTERRUPT = "drift_interrupt"
    THEME_AND_ECHO = "theme_and_echo"
    THROUGH_COMPOSED = "through_composed"
    HARMONIC_CLOUD = "harmonic_cloud"


class Instrument(StrEnum):
    DRONE = "drone"
    PAD = "pad"
    PULSE = "pulse"
    MELODY = "melody"
    SHIMMER = "shimmer"
    PERCUSSION = "percussion"
    TEXTURE = "texture"
    MASTER = "master"


@dataclass(frozen=True)
class CreativeDirection:
    form: str
    character: tuple[str, ...]
    melodic_presence: float
    continuity: float
    surprise: float
    signature_event: str


@dataclass(frozen=True)
class SectionBlueprint:
    id: str
    role: str
    weight: float
    energy: float
    brightness: float
    motion: float
    space: float
    focus: str
    melody_action: str
    pulse_action: str
    harmony_action: str
    percussion_action: str


@dataclass(frozen=True)
class MotifBlueprint:
    scale_steps: tuple[int, ...]
    durations_beats: tuple[float, ...]
    register: str
    character: str
    recurrence: float
    transformations: tuple[str, ...]
    harmonic_anchor: str


@dataclass(frozen=True)
class Event:
    instrument: Instrument
    start_s: float
    duration_s: float
    params: tuple[tuple[str, Number], ...]
    stable_index: int
    section_id: str | None = None

    def param_dict(self) -> dict[str, Number]:
        return dict(self.params)


@dataclass(frozen=True)
class LoadedConfig:
    original: dict[str, Any]
    effective: dict[str, Any]
    warnings: tuple[str, ...]
    track_id: str
    config_sha256: str
