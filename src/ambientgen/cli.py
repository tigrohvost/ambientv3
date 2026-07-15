from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path
from typing import Any, NoReturn

from ambientgen.canonical import canonical_bytes
from ambientgen.config import load_config
from ambientgen.context import build_context
from ambientgen.doctor import doctor
from ambientgen.errors import AmbientError, ConfigError
from ambientgen.evaluation import evaluate_loaded
from ambientgen.history import record_play
from ambientgen.pipeline import generate_loaded


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise ConfigError(message, "CLI_USAGE")


def _parser() -> JsonArgumentParser:
    parser = JsonArgumentParser(prog="ambientgen")
    subcommands = parser.add_subparsers(dest="command", required=True)

    doctor_parser = subcommands.add_parser("doctor")
    doctor_parser.add_argument("--output-root", type=Path, default=Path("var"))

    validate_parser = subcommands.add_parser("validate")
    validate_parser.add_argument("--config", type=Path, required=True)

    context_parser = subcommands.add_parser("context")
    context_parser.add_argument("--output-root", type=Path, required=True)
    context_parser.add_argument("--limit", type=int, default=24)
    context_parser.add_argument("--source", choices=("auto", "played", "ready"), default="auto")

    evaluate_parser = subcommands.add_parser("evaluate")
    evaluate_parser.add_argument("--config", type=Path, required=True)
    evaluate_parser.add_argument("--output-root", type=Path, required=True)
    evaluate_parser.add_argument("--history-limit", type=int, default=24)
    evaluate_parser.add_argument("--min-novelty", type=float, default=0.38)

    generate_parser = subcommands.add_parser("generate")
    generate_parser.add_argument("--config", type=Path, required=True)
    generate_parser.add_argument("--output-root", type=Path, required=True)
    generate_parser.add_argument("--enforce-novelty", action="store_true")
    generate_parser.add_argument("--history-limit", type=int, default=24)
    generate_parser.add_argument("--min-novelty", type=float, default=0.38)
    generate_parser.add_argument("--keep-work", action="store_true")
    generate_parser.add_argument("--keep-failed", action="store_true")
    generate_parser.add_argument("--force", action="store_true")
    generate_parser.add_argument("--debug", action="store_true")

    history_parser = subcommands.add_parser("history")
    history_commands = history_parser.add_subparsers(dest="history_command", required=True)
    record_parser = history_commands.add_parser("record")
    record_parser.add_argument("--manifest", type=Path, required=True)
    record_parser.add_argument("--output-root", type=Path, required=True)
    record_parser.add_argument("--played-at-utc")
    return parser


def _validate_novelty_args(history_limit: int, threshold: float) -> None:
    if not 1 <= history_limit <= 50:
        raise ConfigError("history-limit must be in 1..50", "CLI_USAGE")
    if not 0.20 <= threshold <= 0.80:
        raise ConfigError("min-novelty must be in 0.20..0.80", "CLI_USAGE")


def _dispatch(args: argparse.Namespace) -> tuple[dict[str, Any], int]:
    if args.command == "doctor":
        return doctor(args.output_root), 0
    if args.command == "validate":
        loaded = load_config(args.config)
        return {
            "status": "valid",
            "track_id": loaded.track_id,
            "effective_config": loaded.effective,
            "warnings": list(loaded.warnings),
        }, 0
    if args.command == "context":
        if not 1 <= args.limit <= 50:
            raise ConfigError("limit must be in 1..50", "CLI_USAGE")
        return build_context(args.output_root, args.limit, args.source), 0
    if args.command == "evaluate":
        _validate_novelty_args(args.history_limit, args.min_novelty)
        payload, _manifest_novelty = evaluate_loaded(
            load_config(args.config),
            args.output_root,
            history_limit=args.history_limit,
            min_novelty=args.min_novelty,
        )
        return payload, 11 if payload["status"] == "reject" else 0
    if args.command == "generate":
        _validate_novelty_args(args.history_limit, args.min_novelty)
        loaded = load_config(args.config)
        novelty_manifest = None
        if loaded.effective["schema_version"] == 2:
            evaluation, novelty_manifest = evaluate_loaded(
                loaded,
                args.output_root,
                history_limit=args.history_limit,
                min_novelty=args.min_novelty,
            )
            if novelty_manifest is not None:
                novelty_manifest["enforced"] = bool(args.enforce_novelty)
            if args.enforce_novelty and evaluation["status"] == "reject":
                return evaluation, 11
        result = generate_loaded(
            loaded,
            args.output_root,
            novelty=novelty_manifest,
            keep_work=args.keep_work,
            keep_failed=args.keep_failed,
            force=args.force,
        )
        return result, 0
    if args.command == "history" and args.history_command == "record":
        return record_play(args.manifest, args.output_root, args.played_at_utc), 0
    raise ConfigError("unknown command", "CLI_USAGE")


def _error_payload(error: AmbientError) -> dict[str, Any]:
    if error.code == "RENDERER_BUSY":
        return {"status": "busy", "code": error.code}
    payload: dict[str, Any] = {
        "status": "error",
        "stage": error.stage,
        "code": error.code,
        "message": error.message,
    }
    if error.details:
        payload["details"] = error.details
    return payload


def main(argv: list[str] | None = None) -> int:
    os.umask(0o027)
    try:
        args = _parser().parse_args(argv)
        payload, exit_code = _dispatch(args)
    except AmbientError as error:
        payload, exit_code = _error_payload(error), error.exit_code
        if "args" in locals() and getattr(args, "debug", False):
            traceback.print_exc(file=sys.stderr)
    except Exception as error:
        payload = {
            "status": "error",
            "stage": "internal",
            "code": "INTERNAL_ERROR",
            "message": str(error),
        }
        exit_code = 70
        if "args" in locals() and getattr(args, "debug", False):
            traceback.print_exc(file=sys.stderr)
    sys.stdout.buffer.write(canonical_bytes(payload) + b"\n")
    return exit_code
