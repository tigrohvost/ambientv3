from __future__ import annotations

import os
import shutil
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ambientgen.canonical import canonical_bytes, sha256_bytes, sha256_file
from ambientgen.composer import compose
from ambientgen.config import load_config
from ambientgen.csd_builder import build_csd
from ambientgen.errors import AmbientError, PublishError, ResourceError
from ambientgen.locking import renderer_lock
from ambientgen.loudness import normalize
from ambientgen.manifest import build_manifest, utc_now
from ambientgen.models import LoadedConfig
from ambientgen.publisher import publish, quarantine_existing, validate_ready
from ambientgen.qa import inspect_audio
from ambientgen.renderer import render_csound, require_tools


def _write_json(path: Path, value: Any) -> None:
    data = canonical_bytes(value)
    with path.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def _safe_output_root(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    if resolved == Path("/") or resolved == Path.home().resolve():
        raise ResourceError("output_root cannot be / or the user home", "OUTPUT_ROOT_UNSAFE")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def _check_disk(output_root: Path, duration_s: float) -> None:
    required = int(duration_s * 48000 * 2 * 4 * 1.6 + 100 * 1024 * 1024)
    free = shutil.disk_usage(output_root).free
    if free < required:
        raise ResourceError(f"insufficient disk: need {required}, have {free}", "DISK_SPACE_LOW")


def _save_failure(
    work_dir: Path | None,
    output_root: Path,
    loaded: LoadedConfig,
    error: AmbientError,
    keep_failed: bool,
) -> None:
    if work_dir is None or not work_dir.exists():
        return
    if not keep_failed:
        for large in (work_dir / "premaster.float.wav", work_dir / "track.flac"):
            large.unlink(missing_ok=True)
    failure = {
        "schema_version": 1,
        "status": "error",
        "track_id": loaded.track_id,
        "stage": error.stage,
        "code": error.code,
        "message": error.message,
        "created_at_utc": utc_now(),
        "diagnostics": error.details or {},
    }
    _write_json(work_dir / "failure.json", failure)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    failed = output_root / "failed" / f"{loaded.track_id}-{stamp}"
    failed.parent.mkdir(parents=True, exist_ok=True)
    if failed.exists():
        failed = failed.with_name(f"{failed.name}-{os.getpid()}")
    os.replace(work_dir, failed)


def generate_loaded(
    loaded: LoadedConfig,
    output_root: Path,
    *,
    novelty: dict[str, Any] | None = None,
    keep_work: bool = False,
    keep_failed: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    output_root = _safe_output_root(output_root)
    start = time.monotonic()
    work_dir: Path | None = None
    with renderer_lock(output_root):
        existing = validate_ready(output_root, loaded.track_id, loaded.config_sha256)
        if existing and not force:
            return existing
        ready_path = output_root / "ready" / loaded.track_id
        if ready_path.exists() and not existing:
            quarantine_existing(output_root, loaded.track_id, "corrupt")
        require_tools()
        _check_disk(output_root, float(loaded.effective["duration_s"]))
        work_root = output_root / "work"
        work_root.mkdir(parents=True, exist_ok=True)
        work_dir = Path(tempfile.mkdtemp(prefix=f"{loaded.track_id}.{os.getpid()}.", dir=work_root))
        (work_dir / "home").mkdir()
        try:
            _write_json(work_dir / "input.original.json", loaded.original)
            _write_json(work_dir / "input.effective.json", loaded.effective)
            plan = compose(loaded.effective, loaded.track_id, loaded.warnings)
            plan_data = canonical_bytes(plan)
            plan_path = work_dir / "plan.json"
            plan_path.write_bytes(plan_data)
            csd = build_csd(
                int(loaded.effective["seed"]), float(loaded.effective["duration_s"]), plan["events"]
            )
            csd_path = work_dir / "render.csd"
            csd_path.write_text(csd, encoding="utf-8", newline="\n")
            premaster = work_dir / "premaster.float.wav"
            render_metrics = render_csound(
                csd_path,
                premaster,
                work_dir / "csound.log",
                float(loaded.effective["duration_s"]),
                work_dir / "home",
            )
            final_audio = work_dir / "track.flac"
            normalize_metrics = normalize(
                premaster,
                final_audio,
                loaded.effective["master"],
                work_dir,
                float(loaded.effective["duration_s"]),
            )
            audio_info, qa_metrics = inspect_audio(
                final_audio,
                float(loaded.effective["duration_s"]),
                float(plan["content_end_s"]),
                loaded.effective["master"],
                work_dir,
            )
            hashes = {
                "config_sha256": loaded.config_sha256,
                "plan_sha256": sha256_bytes(plan_data),
                "csd_sha256": sha256_file(csd_path),
                "audio_sha256": sha256_file(final_audio),
            }
            if keep_work:
                hashes["premaster_sha256"] = sha256_file(premaster)
            warnings = (
                list(loaded.warnings)
                + plan.get("warnings", [])
                + normalize_metrics["warnings"]
                + qa_metrics["warnings"]
            )
            total_wall = round(time.monotonic() - start, 6)
            render_info = {
                "csound_wall_s": render_metrics["wall_s"],
                "normalize_wall_s": normalize_metrics["wall_s"],
                "qa_wall_s": qa_metrics["wall_s"],
                "total_wall_s": total_wall,
                "max_child_rss_kib": max(
                    int(render_metrics["max_child_rss_kib"]),
                    int(normalize_metrics["max_child_rss_kib"]),
                    int(qa_metrics["max_child_rss_kib"]),
                ),
                "normalization_type": normalize_metrics["normalization_type"],
            }
            manifest = build_manifest(
                loaded.effective,
                loaded.track_id,
                hashes,
                audio_info,
                render_info,
                plan,
                warnings,
                novelty,
                work_dir / "home",
            )
            manifest_path = work_dir / "manifest.json"
            _write_json(manifest_path, manifest)
            config_path = work_dir / "config.json"
            _write_json(config_path, loaded.effective)
            destination = publish(
                output_root,
                loaded.track_id,
                {
                    "track.flac": final_audio,
                    "config.json": config_path,
                    "plan.json": plan_path,
                    "render.csd": csd_path,
                    "manifest.json": manifest_path,
                },
                force=force,
            )
            result = {
                "status": "ready",
                "track_id": loaded.track_id,
                "audio_path": str((destination / "track.flac").resolve()),
                "manifest_path": str((destination / "manifest.json").resolve()),
                "existing": False,
            }
            if not keep_work:
                shutil.rmtree(work_dir)
            return result
        except AmbientError as caught:
            _save_failure(work_dir, output_root, loaded, caught, keep_failed)
            raise
        except Exception as exc:
            wrapped = PublishError(str(exc), "INTERNAL_PIPELINE_ERROR")
            _save_failure(work_dir, output_root, loaded, wrapped, keep_failed)
            raise wrapped from exc


def generate_track(
    config_path: Path,
    output_root: Path,
    *,
    keep_work: bool = False,
    keep_failed: bool = False,
    force: bool = False,
) -> dict[str, Any]:
    return generate_loaded(
        load_config(config_path),
        output_root,
        keep_work=keep_work,
        keep_failed=keep_failed,
        force=force,
    )
