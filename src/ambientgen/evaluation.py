from __future__ import annotations

from pathlib import Path
from typing import Any

from ambientgen.canonical import canonical_bytes, sha256_bytes
from ambientgen.composer import compose
from ambientgen.history import history_records
from ambientgen.models import LoadedConfig
from ambientgen.novelty import evaluate_novelty
from ambientgen.publisher import validate_ready


def evaluate_loaded(
    loaded: LoadedConfig,
    output_root: Path,
    *,
    history_limit: int = 24,
    min_novelty: float = 0.38,
) -> tuple[dict[str, Any], dict[str, Any]]:
    plan = compose(loaded.effective, loaded.track_id, loaded.warnings)
    plan_hash = sha256_bytes(canonical_bytes(plan))
    existing = validate_ready(output_root, loaded.track_id, loaded.config_sha256)
    records, source, _legacy, history_warnings = history_records(output_root, history_limit, "auto")
    # Idempotent or forced regeneration must not compare a track against itself.
    records = [record for record in records if record.get("track_id") != loaded.track_id]
    if loaded.effective["schema_version"] == 2:
        signature = plan["creative_signature"]
        novelty = evaluate_novelty(signature, records, min_novelty)
    else:
        signature = None
        novelty = {
            "score": 1.0,
            "threshold": min_novelty,
            "nearest_track_id": None,
            "nearest_similarity": 0.0,
            "hard_conflicts": [],
            "axis_similarity": {},
        }
    novelty_manifest = {
        "history_source": source,
        "history_count": len(records),
        "score": novelty["score"],
        "threshold": min_novelty,
        "enforced": False,
        "nearest_track_id": novelty["nearest_track_id"],
        "hard_conflicts": novelty["hard_conflicts"],
    }
    warnings = list(dict.fromkeys([*loaded.warnings, *plan.get("warnings", []), *history_warnings]))
    if novelty["score"] < 0.50:
        warnings.append("NOVELTY_BELOW_RECOMMENDED")
    if existing:
        payload = {
            "status": "existing",
            "track_id": loaded.track_id,
            "plan_sha256": plan_hash,
            "signature": signature,
            "plan_metrics": plan.get("metrics", {}),
            "novelty": novelty,
            "warnings": list(dict.fromkeys(warnings)),
            "audio_path": existing["audio_path"],
            "manifest_path": existing["manifest_path"],
        }
        return payload, novelty_manifest
    rejected = loaded.effective["schema_version"] == 2 and (
        novelty["score"] < min_novelty or bool(novelty["hard_conflicts"])
    )
    payload = {
        "status": "reject" if rejected else "acceptable",
        "track_id": loaded.track_id,
        "plan_sha256": plan_hash,
        "signature": signature,
        "plan_metrics": plan.get("metrics", {}),
        "novelty": novelty,
        "warnings": list(dict.fromkeys(warnings)),
    }
    if rejected:
        payload["code"] = "NOVELTY_REJECTED"
    return payload, novelty_manifest
