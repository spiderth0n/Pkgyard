"""Generate the PNG icons for the PWA with the standard library only (run once, commit output)."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

BG = (15, 118, 110)
FG = (255, 255, 255)


def _inside_hex(x: float, y: float) -> bool:
    """Rough open-box glyph: a hexagon outline with a Y inside, in unit coordinates."""
    import math

    cx, cy = 0.5, 0.5
    dx, dy = abs(x - cx), y - cy
    # hexagon (pointy top) distance
    d = max(dx * 0.866 + abs(dy) * 0.5, abs(dy))
    ring = 0.26 < d < 0.32
    stem = abs(x - cx) < 0.025 and cy < y < 0.78 - 0.0
    left = math.dist((x, y), (0.5, 0.5)) < 0.3 and abs((y - cy) + (x - cx) * 0.577) < 0.03 and x < cx
    right = math.dist((x, y), (0.5, 0.5)) < 0.3 and abs((y - cy) - (x - cx) * 0.577) < 0.03 and x > cx
    return ring or stem or (left and y < cy + 0.01) or (right and y < cy + 0.01)


def png(size: int) -> bytes:
    rows = []
    for j in range(size):
        row = bytearray([0])
        for i in range(size):
            row += bytes(FG if _inside_hex((i + 0.5) / size, (j + 0.5) / size) else BG)
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(
        b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


if __name__ == "__main__":
    dest = Path(__file__).parent.parent / "src" / "pkgyard" / "web" / "icons"
    for size in (192, 512):
        (dest / f"icon-{size}.png").write_bytes(png(size))
        print("wrote", dest / f"icon-{size}.png")
