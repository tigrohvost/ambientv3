from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class AmbientError(Exception):
    code: str
    message: str
    exit_code: int
    stage: str
    details: dict[str, Any] | None = None

    def __str__(self) -> str:
        return self.message


class ConfigError(AmbientError):
    def __init__(self, message: str, code: str = "INVALID_CONFIG") -> None:
        super().__init__(code, message, 2, "validation")


class ComposeError(AmbientError):
    def __init__(self, message: str, code: str = "COMPOSE_FAILED") -> None:
        super().__init__(code, message, 4, "compose")


class DependencyError(AmbientError):
    def __init__(self, message: str, code: str = "DEPENDENCY_MISSING") -> None:
        super().__init__(code, message, 3, "doctor")


class RenderError(AmbientError):
    def __init__(self, message: str, code: str = "RENDER_FAILED") -> None:
        super().__init__(code, message, 5, "render")


class NormalizeError(AmbientError):
    def __init__(self, message: str, code: str = "NORMALIZATION_FAILED") -> None:
        super().__init__(code, message, 6, "normalization")


class QAError(AmbientError):
    def __init__(self, message: str, code: str = "QA_FAILED") -> None:
        super().__init__(code, message, 7, "qa")


class ResourceError(AmbientError):
    def __init__(self, message: str, code: str = "RESOURCE_LIMIT") -> None:
        super().__init__(code, message, 8, "resource")


class BusyError(AmbientError):
    def __init__(self) -> None:
        super().__init__("RENDERER_BUSY", "another render is active", 9, "lock")


class PublishError(AmbientError):
    def __init__(self, message: str, code: str = "PUBLISH_FAILED") -> None:
        super().__init__(code, message, 10, "publish")


class NoveltyError(AmbientError):
    def __init__(self, message: str, details: dict[str, Any]) -> None:
        super().__init__("NOVELTY_REJECTED", message, 11, "novelty", details)
