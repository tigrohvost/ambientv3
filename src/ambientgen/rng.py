from __future__ import annotations

import hashlib
import random


def derive_seed(seed: int, domain: str, index: int = 0) -> int:
    payload = f"ambientgen:v2:{seed}:{domain}:{index}".encode()
    return int.from_bytes(hashlib.sha256(payload).digest()[:8], "big")


def rng_for(seed: int, domain: str, index: int = 0) -> random.Random:
    return random.Random(derive_seed(seed, domain, index))
