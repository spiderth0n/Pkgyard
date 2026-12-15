"""Static index generation: PEP 503 simple index, npm-style metadata, catalog and PWA."""

from __future__ import annotations

import hashlib
import html
import json
import shutil
from pathlib import Path
from typing import Any

from . import hashing, registry

WEB_DIR = Path(__file__).parent / "web"
_GENERATED_DIRS = ("simple", "npm", "files")


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def _group(items: list[dict[str, Any]]) -> dict[tuple[str, str], list[dict[str, Any]]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for e in items:
        grouped.setdefault((e["kind"], e["name"]), []).append(e)
    return grouped


def install_commands(entry: dict[str, Any], base_url: str = "") -> dict[str, str]:
    """Human-friendly install commands for a catalog entry."""
    base = base_url.rstrip("/") or "<INDEX_URL>"
    kind = entry["kind"]
    if kind == "python":
        return {"pip": f"pip install --index-url {base}/simple/ {entry['name']}"}
    if kind == "npm":
        latest = next((v for v in entry["versions"] if v["version"] == entry["latest"]), {})
        return {"npm": f"npm install {base}/files/npm/{latest.get('filename', '')}"}
    return {"docker": f"docker pull {entry.get('image') or entry['name']}"}


def build_catalog(root: Path, base_url: str = "") -> dict[str, Any]:
    items = registry.entries(root)
    packages: list[dict[str, Any]] = []
    for (kind, name), group in sorted(_group(items).items()):
        group.sort(key=lambda e: registry.version_key(e["version"]))
        latest = group[-1]
        versions = [
            {
                k: e[k]
                for k in ("version", "filename", "sha256", "size", "requires_python")
                if k in e
            }
            for e in group
        ]
        entry: dict[str, Any] = {
            "kind": kind,
            "name": name,
            "latest": latest["version"],
            "summary": latest.get("summary", ""),
            "versions": versions,
        }
        if kind == "docker":
            entry["image"] = latest["image"]
            entry["versions"] = [{"version": e["version"], "image": e["image"]} for e in group]
        packages.append(entry)
    counts = {k: sum(1 for p in packages if p["kind"] == k) for k in registry.KINDS}
    return {"schema": 1, "base_url": base_url.rstrip("/"), "counts": counts, "packages": packages}


def _simple_index(root: Path, out: Path) -> None:
    py = [e for e in registry.entries(root, "python")]
    names = sorted({e["name"] for e in py})
    links = "\n".join(f'    <a href="{html.escape(n)}/">{html.escape(n)}</a><br/>' for n in names)
    _write(
        out / "simple" / "index.html",
        "<!DOCTYPE html>\n<html>\n  <head>\n"
        '    <meta name="pypi:repository-version" content="1.0">\n'
        "    <title>Simple index</title>\n  </head>\n  <body>\n"
        f"{links}\n  </body>\n</html>\n",
    )
    for name in names:
        rows = []
        for e in sorted(
            (x for x in py if x["name"] == name), key=lambda x: registry.version_key(x["version"])
        ):
            attrs = ""
            if e.get("requires_python"):
                attrs = f' data-requires-python="{html.escape(e["requires_python"], quote=True)}"'
            href = f"../../files/python/{html.escape(e['filename'])}#sha256={e['sha256']}"
            rows.append(f'    <a href="{href}"{attrs}>{html.escape(e["filename"])}</a><br/>')
        body = "\n".join(rows)
        _write(
            out / "simple" / name / "index.html",
            "<!DOCTYPE html>\n<html>\n  <head>\n"
            '    <meta name="pypi:repository-version" content="1.0">\n'
            f"    <title>Links for {html.escape(name)}</title>\n  </head>\n  <body>\n"
            f"    <h1>Links for {html.escape(name)}</h1>\n{body}\n  </body>\n</html>\n",
        )


def _npm_index(root: Path, out: Path, base_url: str) -> None:
    base = base_url.rstrip("/")
    for (_, name), group in sorted(_group(registry.entries(root, "npm")).items()):
        group.sort(key=lambda e: registry.version_key(e["version"]))
        depth = name.count("/") + 1  # scoped names live one directory deeper
        versions: dict[str, Any] = {}
        for e in group:
            tgz = root / registry.PACKAGES_DIR / "npm" / e["filename"]
            if base:
                tarball = f"{base}/files/npm/{e['filename']}"
            else:
                tarball = "../" * (depth + 1) + f"files/npm/{e['filename']}"
            versions[e["version"]] = {
                "name": name,
                "version": e["version"],
                "description": e.get("summary", ""),
                "dist": {
                    "tarball": tarball,
                    "shasum": hashing.sha1_file(tgz),
                    "integrity": hashing.sri_sha512(tgz),
                },
            }
        packument = {
            "name": name,
            "description": group[-1].get("summary", ""),
            "dist-tags": {"latest": group[-1]["version"]},
            "versions": versions,
        }
        text = json.dumps(packument, indent=2, sort_keys=True) + "\n"
        _write(out / "npm" / name / "index.json", text)
        # Same document at index.html so a static host answering GET /npm/<name>/ returns it.
        _write(out / "npm" / name / "index.html", text)


def _copy_files(root: Path, out: Path) -> None:
    for kind in ("python", "npm"):
        for e in registry.entries(root, kind):
            src = root / registry.PACKAGES_DIR / kind / e["filename"]
            if not src.is_file():
                raise registry.RegistryError(f"registry lists {e['filename']} but {src} is missing")
            dest = out / "files" / kind / e["filename"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)


def _copy_web(out: Path, build_id: str) -> None:
    for src in sorted(WEB_DIR.rglob("*")):
        if not src.is_file():
            continue
        dest = out / src.relative_to(WEB_DIR)
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.name == "sw.js":
            dest.write_text(
                src.read_text(encoding="utf-8").replace("__BUILD__", build_id), encoding="utf-8"
            )
        else:
            shutil.copyfile(src, dest)


def build_index(root: Path, out: Path | None = None, base_url: str = "") -> dict[str, Any]:
    """Generate the whole static site into 'out' (default: <root>/site). Returns the catalog."""
    root = Path(root)
    out = Path(out) if out else root / "site"
    out.mkdir(parents=True, exist_ok=True)
    for sub in _GENERATED_DIRS:
        shutil.rmtree(out / sub, ignore_errors=True)

    catalog = build_catalog(root, base_url)
    catalog_text = json.dumps(catalog, indent=2, sort_keys=True) + "\n"
    build_id = hashlib.sha256(catalog_text.encode()).hexdigest()[:12]

    _copy_files(root, out)
    _simple_index(root, out)
    _npm_index(root, out, base_url)
    _copy_web(out, build_id)
    _write(out / "catalog.json", catalog_text)
    _write(out / ".nojekyll", "")
    return catalog
