"""Small hashing helpers shared by the registry and the index builder."""

from __future__ import annotations

import base64
import hashlib
from pathlib import Path
from typing import Any


def _digest(path: Path, algo: str) -> Any:
    h = hashlib.new(algo)
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h


def sha256_file(path: Path) -> str:
    return _digest(path, "sha256").hexdigest()


def sha1_file(path: Path) -> str:
    return _digest(path, "sha1").hexdigest()


def sri_sha512(path: Path) -> str:
    """npm 'integrity' string (Subresource Integrity, sha512)."""
    return "sha512-" + base64.b64encode(_digest(path, "sha512").digest()).decode("ascii")
