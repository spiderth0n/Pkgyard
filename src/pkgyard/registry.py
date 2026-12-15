"""Registry data model: the packages directory plus registry.json.

Layout under a registry root::

    registry.json            metadata for every package (checked into git)
    packages/python/*.whl    wheels and sdists
    packages/npm/*.tgz       npm tarballs
    (docker entries only record an image reference; the image lives in GHCR)
"""

from __future__ import annotations

import io
import json
import re
import shutil
import tarfile
import zipfile
from email.parser import Parser
from pathlib import Path
from typing import Any

from . import hashing

KINDS = ("python", "npm", "docker")
REGISTRY_FILE = "registry.json"
PACKAGES_DIR = "packages"

_DOCKER_REF = re.compile(
    r"^(?:[a-z0-9][a-z0-9.-]*(?::\d+)?/)?[a-z0-9][a-z0-9._-]*(?:/[a-z0-9][a-z0-9._-]*)*"
    r"(?::[\w][\w.-]{0,127})?(?:@sha256:[0-9a-f]{64})?$"
)


class RegistryError(ValueError):
    """Raised for any user-facing registry problem."""


def normalize(name: str) -> str:
    """PEP 503 name normalisation."""
    return re.sub(r"[-_.]+", "-", name).lower()


def version_key(version: str) -> tuple[Any, ...]:
    """A forgiving, dependency-free version sort key (numeric parts first)."""
    parts = re.findall(r"\d+|[A-Za-z]+", version)
    return tuple((0, int(p)) if p.isdigit() else (-1, p) for p in parts)


def empty() -> dict[str, Any]:
    return {"schema": 1, "packages": []}


def load(root: Path) -> dict[str, Any]:
    path = Path(root) / REGISTRY_FILE
    if not path.exists():
        return empty()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RegistryError(f"{path} is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("packages"), list):
        raise RegistryError(f"{path} must be an object with a 'packages' list")
    return data


def save(root: Path, data: dict[str, Any]) -> None:
    data["packages"].sort(key=lambda e: (e["kind"], e["name"], version_key(e["version"])))
    path = Path(root) / REGISTRY_FILE
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def entries(root: Path, kind: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
    """All entries, optionally filtered by kind and a case-insensitive substring query."""
    if kind is not None and kind not in KINDS:
        raise RegistryError(f"unknown kind {kind!r}; expected one of {', '.join(KINDS)}")
    out = []
    for entry in load(root)["packages"]:
        if kind and entry["kind"] != kind:
            continue
        if query:
            hay = f"{entry['name']} {entry.get('summary', '')}".lower()
            if query.lower() not in hay:
                continue
        out.append(entry)
    return out


# ---------------------------------------------------------------- inspection


def _inspect_python(path: Path) -> dict[str, str]:
    text: str | None = None
    if path.name.endswith(".whl"):
        try:
            with zipfile.ZipFile(path) as zf:
                for n in zf.namelist():
                    if n.endswith(".dist-info/METADATA") and n.count("/") == 1:
                        text = zf.read(n).decode("utf-8")
                        break
        except zipfile.BadZipFile as exc:
            raise RegistryError(f"{path.name} is not a valid wheel") from exc
    else:
        try:
            with tarfile.open(path) as tf:
                for m in tf.getmembers():
                    if m.name.count("/") == 1 and m.name.endswith("/PKG-INFO"):
                        fh = tf.extractfile(m)
                        text = fh.read().decode("utf-8") if fh else None
                        break
        except tarfile.TarError as exc:
            raise RegistryError(f"{path.name} is not a valid sdist") from exc
    if text is None:
        raise RegistryError(f"{path.name}: no METADATA/PKG-INFO found")
    msg = Parser().parsestr(text)
    name, version = msg.get("Name"), msg.get("Version")
    if not name or not version:
        raise RegistryError(f"{path.name}: metadata lacks Name or Version")
    return {
        "name": normalize(name),
        "version": version,
        "summary": msg.get("Summary") or "",
        "requires_python": msg.get("Requires-Python") or "",
    }


def _read_npm_package_json(path: Path) -> dict[str, Any]:
    try:
        with tarfile.open(path) as tf:
            for m in tf.getmembers():
                if m.name.count("/") == 1 and m.name.endswith("/package.json"):
                    fh = tf.extractfile(m)
                    if fh is not None:
                        return json.load(io.TextIOWrapper(fh, encoding="utf-8"))
    except (tarfile.TarError, json.JSONDecodeError) as exc:
        raise RegistryError(f"{path.name} is not a valid npm tarball: {exc}") from exc
    raise RegistryError(f"{path.name}: no package/package.json inside")


def _inspect_npm(path: Path) -> dict[str, str]:
    pkg = _read_npm_package_json(path)
    if not pkg.get("name") or not pkg.get("version"):
        raise RegistryError(f"{path.name}: package.json lacks name or version")
    return {
        "name": str(pkg["name"]),
        "version": str(pkg["version"]),
        "summary": str(pkg.get("description") or ""),
        "requires_python": "",
    }


def parse_docker_ref(ref: str) -> tuple[str, str]:
    """Split an image reference into (repository, tag-or-digest)."""
    if not _DOCKER_REF.match(ref):
        raise RegistryError(f"{ref!r} is not a valid docker image reference")
    if "@sha256:" in ref:
        repo, digest = ref.split("@", 1)
        return repo, digest
    last = ref.rsplit("/", 1)[-1]
    if ":" in last:
        repo, tag = ref.rsplit(":", 1)
        return repo, tag
    return ref, "latest"


def detect_kind(source: str) -> str:
    path = Path(source)
    if path.is_file():
        name = path.name
        if name.endswith((".whl", ".zip")):
            return "python"
        if name.endswith(".tgz"):
            return "npm"
        if name.endswith(".tar.gz"):
            try:
                with tarfile.open(path) as tf:
                    names = tf.getnames()
            except tarfile.TarError as exc:
                raise RegistryError(f"cannot read {name}: {exc}") from exc
            if any(n.endswith("/PKG-INFO") and n.count("/") == 1 for n in names):
                return "python"
            if "package/package.json" in names:
                return "npm"
        raise RegistryError(f"cannot tell what kind of package {name} is; pass kind=")
    if _DOCKER_REF.match(source) and ("/" in source or ":" in source):
        return "docker"
    raise RegistryError(f"{source!r} is neither an existing file nor a docker image reference")


# ------------------------------------------------------------------- adding


def add_package(
    root: Path, source: str, kind: str | None = None, summary: str | None = None
) -> dict[str, Any]:
    """Register a package file (copied into packages/<kind>/) or a docker image reference."""
    root = Path(root)
    kind = kind or detect_kind(source)
    if kind not in KINDS:
        raise RegistryError(f"unknown kind {kind!r}; expected one of {', '.join(KINDS)}")

    if kind == "docker":
        repo, tag = parse_docker_ref(source)
        entry: dict[str, Any] = {
            "kind": "docker",
            "name": repo,
            "version": tag,
            "image": f"{repo}:{tag}" if not tag.startswith("sha256:") else f"{repo}@{tag}",
            "summary": summary or "",
        }
    else:
        src = Path(source)
        if not src.is_file():
            raise RegistryError(f"{source}: no such file")
        meta = _inspect_python(src) if kind == "python" else _inspect_npm(src)
        dest_dir = root / PACKAGES_DIR / kind
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / src.name
        if src.resolve() != dest.resolve():
            shutil.copyfile(src, dest)
        entry = {
            "kind": kind,
            "name": meta["name"],
            "version": meta["version"],
            "filename": src.name,
            "sha256": hashing.sha256_file(dest),
            "size": dest.stat().st_size,
            "summary": summary or meta["summary"],
            "requires_python": meta["requires_python"],
        }

    data = load(root)
    key = (entry["kind"], entry["name"], entry["version"], entry.get("filename"))
    data["packages"] = [
        e
        for e in data["packages"]
        if (e["kind"], e["name"], e["version"], e.get("filename")) != key
    ]
    data["packages"].append(entry)
    save(root, data)
    return entry
