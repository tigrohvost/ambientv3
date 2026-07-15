from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from ambientgen.errors import DependencyError
from ambientgen.process import run_process
from ambientgen.renderer import require_tools

SMOKE_CSD = """<CsoundSynthesizer>
<CsOptions>
-d -m0
</CsOptions>
<CsInstruments>
sr=48000
ksmps=64
nchnls=2
0dbfs=1
giS ftgen 1,0,4096,10,1
instr 1
a1 oscili 0.01,220,giS
outs a1,a1*0.9
endin
</CsInstruments>
<CsScore>
i1 0 0.25
e
</CsScore>
</CsoundSynthesizer>
"""


def doctor(output_root: Path) -> dict[str, object]:
    tools = require_tools()
    output_root = output_root.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    if not os_access_writable(output_root):
        raise DependencyError("output root is not writable", "OUTPUT_NOT_WRITABLE")
    with tempfile.TemporaryDirectory(prefix="ambientgen-doctor.", dir=output_root) as name:
        work = Path(name)
        filters_log = work / "ffmpeg-filters.log"
        filters = run_process(
            [tools["ffmpeg"], "-hide_banner", "-filters"],
            filters_log,
            timeout_s=20,
            home=work,
            nice=False,
        )
        loudnorm = filters.exit_code == 0 and "loudnorm" in filters_log.read_text(
            encoding="utf-8", errors="replace"
        )
        if not loudnorm:
            raise DependencyError("ffmpeg loudnorm filter is unavailable", "LOUDNORM_MISSING")
        csd = work / "smoke.csd"
        wav = work / "smoke.wav"
        csd.write_text(SMOKE_CSD, encoding="utf-8")
        render = run_process(
            [
                tools["csound"],
                "-d",
                "-m0",
                "--format=wav",
                "--format=short",
                f"--output={wav}",
                str(csd),
            ],
            work / "csound-smoke.log",
            timeout_s=30,
            home=work,
        )
        if render.exit_code != 0 or not wav.is_file():
            detail = (work / "csound-smoke.log").read_text(encoding="utf-8", errors="replace")[
                -1200:
            ]
            raise DependencyError(
                f"Csound smoke render failed: {detail.strip()}", "CSOUND_SMOKE_FAILED"
            )
    free = shutil.disk_usage(output_root).free
    return {
        "status": "ok",
        "csound": True,
        "ffmpeg": True,
        "ffprobe": True,
        "loudnorm": True,
        "writable": True,
        "free_bytes": free,
    }


def os_access_writable(path: Path) -> bool:
    try:
        with tempfile.NamedTemporaryFile(dir=path):
            return True
    except OSError:
        return False
