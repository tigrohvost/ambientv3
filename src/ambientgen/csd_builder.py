from __future__ import annotations

from importlib.resources import files
from typing import Any

from ambientgen.errors import ComposeError
from ambientgen.score import build_score

PLACEHOLDERS = ("__CSOUND_SEED__", "__TRACK_DURATION__", "__SCORE_EVENTS__")


def build_csd(seed: int, duration_s: float, events: list[dict[str, Any]]) -> str:
    template = (
        files("ambientgen.resources").joinpath("orchestra.csd.template").read_text(encoding="utf-8")
    )
    for placeholder in PLACEHOLDERS:
        if template.count(placeholder) != 1:
            raise ComposeError(
                f"template must contain {placeholder} exactly once", "CSD_TEMPLATE_INVALID"
            )
    safe_seed = seed % 2_147_483_646 + 1
    output = template.replace("__CSOUND_SEED__", str(safe_seed))
    output = output.replace("__TRACK_DURATION__", format(duration_s, ".6f"))
    output = output.replace("__SCORE_EVENTS__", build_score(events))
    if "__" in output:
        raise ComposeError("unresolved CSD placeholder", "CSD_TEMPLATE_INVALID")
    return output.replace("\r\n", "\n")
