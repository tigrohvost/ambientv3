from __future__ import annotations

import json
from pathlib import Path

from ambientgen.cli import main

ROOT = Path(__file__).resolve().parents[2]


def test_validate_stdout_is_one_json(capfd) -> None:
    code = main(["validate", "--config", str(ROOT / "presets" / "demo_melodic_orbit.json")])
    output = capfd.readouterr().out
    assert code == 0
    assert len(output.splitlines()) == 1
    assert json.loads(output)["status"] == "valid"


def test_usage_error_is_json(capfd) -> None:
    code = main(["validate"])
    output = capfd.readouterr().out
    assert code == 2
    assert json.loads(output)["code"] == "CLI_USAGE"
