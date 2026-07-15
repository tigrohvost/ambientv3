from __future__ import annotations

import fcntl
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ambientgen.errors import BusyError


@contextmanager
def renderer_lock(output_root: Path) -> Iterator[None]:
    lock_dir = output_root / "lock"
    lock_dir.mkdir(parents=True, exist_ok=True)
    path = lock_dir / "render.lock"
    with path.open("a+") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BusyError() from exc
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
