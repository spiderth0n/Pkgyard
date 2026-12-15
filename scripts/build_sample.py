"""Reproducibly build a wheel and sdist for a pure-Python project using only the stdlib.

Used to produce the committed sample package (so no network or build isolation is needed) and by
the tests. Output is byte-for-byte deterministic.

    python scripts/build_sample.py samples/hello-pkgyard --out build-sample
"""

from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import tarfile
import tomllib
import zipfile
from pathlib import Path

EPOCH = (2020, 1, 1, 0, 0, 0)


def _meta(project: Path) -> dict:
    return tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))["project"]


def _metadata_text(meta: dict) -> str:
    lines = [
        "Metadata-Version: 2.1",
        f"Name: {meta['name']}",
        f"Version: {meta['version']}",
        f"Summary: {meta.get('description', '')}",
    ]
    if meta.get("requires-python"):
        lines.append(f"Requires-Python: {meta['requires-python']}")
    if meta.get("license", {}).get("text"):
        lines.append(f"License: {meta['license']['text']}")
    return "\n".join(lines) + "\n"


def _sources(project: Path) -> list[tuple[str, bytes]]:
    src = project / "src"
    return [
        (p.relative_to(src).as_posix(), p.read_bytes())
        for p in sorted(src.rglob("*"))
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    ]


def build_wheel(project: Path, out: Path) -> Path:
    meta = _meta(project)
    dist = meta["name"].replace("-", "_").replace(".", "_")
    tag = f"{dist}-{meta['version']}"
    info = f"{tag}.dist-info"
    files = _sources(project) + [
        (f"{info}/METADATA", _metadata_text(meta).encode()),
        (
            f"{info}/WHEEL",
            b"Wheel-Version: 1.0\nGenerator: pkgyard-build-sample\nRoot-Is-Purelib: true\n"
            b"Tag: py3-none-any\n",
        ),
    ]
    record = []
    for name, data in files:
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
        record.append(f"{name},sha256={digest},{len(data)}")
    record.append(f"{info}/RECORD,,")
    files.append((f"{info}/RECORD", ("\n".join(record) + "\n").encode()))

    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{tag}-py3-none-any.whl"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files:
            zi = zipfile.ZipInfo(name, EPOCH)
            zi.external_attr = 0o644 << 16
            zi.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zi, data)
    return path


def build_sdist(project: Path, out: Path) -> Path:
    meta = _meta(project)
    dist = meta["name"].replace("-", "_").replace(".", "_")
    base = f"{dist}-{meta['version']}"
    members = [(f"{base}/PKG-INFO", _metadata_text(meta).encode())]
    members.append((f"{base}/pyproject.toml", (project / "pyproject.toml").read_bytes()))
    members += [(f"{base}/src/{n}", d) for n, d in _sources(project)]

    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{base}.tar.gz"
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name, data in members:
            ti = tarfile.TarInfo(name)
            ti.size, ti.mtime, ti.mode = len(data), 1577836800, 0o644
            ti.uid = ti.gid = 0
            ti.uname = ti.gname = ""
            tf.addfile(ti, io.BytesIO(data))
    with open(path, "wb") as fh, gzip.GzipFile(fileobj=fh, mode="wb", mtime=0) as gz:
        gz.write(raw.getvalue())
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("project", type=Path)
    ap.add_argument("--out", type=Path, default=Path("build-sample"))
    args = ap.parse_args()
    for path in (build_wheel(args.project, args.out), build_sdist(args.project, args.out)):
        print(path)


if __name__ == "__main__":
    main()
