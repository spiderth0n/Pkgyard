from __future__ import annotations

import hashlib
import json
import re
from html.parser import HTMLParser
from pathlib import Path

from pkgyard import index, registry


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[dict[str, str]] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append(dict(attrs))


def _links(path: Path):
    p = _Links()
    p.feed(path.read_text())
    return p.links


def _populate(root, sample_files, npm_tarball):
    registry.add_package(root, str(sample_files[0]))
    registry.add_package(root, str(sample_files[1]))
    registry.add_package(root, str(npm_tarball))
    registry.add_package(root, "ghcr.io/spiderth0n/pkgyard:0.1.0", summary="registry image")


def test_pep503_simple_index(root, sample_files, npm_tarball, tmp_path):
    _populate(root, sample_files, npm_tarball)
    out = tmp_path / "site"
    index.build_index(root, out)
    assert [x["href"] for x in _links(out / "simple" / "index.html")] == ["hello-pkgyard/"]
    links = _links(out / "simple" / "hello-pkgyard" / "index.html")
    assert len(links) == 2
    for link in links:
        href, frag = link["href"].split("#")
        target = (out / "simple" / "hello-pkgyard" / href).resolve()
        assert target.is_file()
        assert frag == "sha256=" + hashlib.sha256(target.read_bytes()).hexdigest()
    assert any(link.get("data-requires-python") == ">=3.9" for link in links)
    assert 'name="pypi:repository-version"' in (out / "simple" / "index.html").read_text()


def test_npm_packument(root, sample_files, npm_tarball, tmp_path):
    _populate(root, sample_files, npm_tarball)
    out = tmp_path / "site"
    index.build_index(root, out, base_url="https://example.test/reg/")
    doc = json.loads((out / "npm" / "tiny" / "index.json").read_text())
    assert doc["name"] == "tiny" and doc["dist-tags"] == {"latest": "1.2.0"}
    dist = doc["versions"]["1.2.0"]["dist"]
    assert dist["tarball"] == "https://example.test/reg/files/npm/tiny-1.2.0.tgz"
    assert dist["integrity"].startswith("sha512-") and len(dist["shasum"]) == 40
    assert (out / "files" / "npm" / "tiny-1.2.0.tgz").is_file()
    assert (out / "npm" / "tiny" / "index.html").read_text() == (
        out / "npm" / "tiny" / "index.json"
    ).read_text()


def test_catalog(root, sample_files, npm_tarball, tmp_path):
    _populate(root, sample_files, npm_tarball)
    cat = index.build_index(root, tmp_path / "site")
    assert cat["counts"] == {"python": 1, "npm": 1, "docker": 1}
    assert cat == json.loads((tmp_path / "site" / "catalog.json").read_text())
    docker = next(p for p in cat["packages"] if p["kind"] == "docker")
    assert index.install_commands(docker)["docker"] == "docker pull ghcr.io/spiderth0n/pkgyard:0.1.0"
    py = next(p for p in cat["packages"] if p["kind"] == "python")
    assert "--index-url https://x.test/simple/ hello-pkgyard" in index.install_commands(
        py, "https://x.test"
    )["pip"]


def test_pwa_assets(root, sample_files, npm_tarball, tmp_path):
    _populate(root, sample_files, npm_tarball)
    out = tmp_path / "site"
    index.build_index(root, out)
    html = (out / "index.html").read_text()
    assert 'name="viewport"' in html and 'rel="manifest"' in html
    manifest = json.loads((out / "manifest.webmanifest").read_text())
    assert manifest["display"] == "standalone" and manifest["start_url"] == "./"
    sizes = {i["sizes"] for i in manifest["icons"]}
    assert {"192x192", "512x512"} <= sizes
    for icon in manifest["icons"]:
        assert (out / icon["src"]).is_file()
    sw = (out / "sw.js").read_text()
    assert "__BUILD__" not in sw
    shell_list = re.search(r"const SHELL = \[(.*?)\];", sw, re.S).group(1)
    for item in re.findall(r'"([^"]+)"', shell_list):
        assert (out / item).exists(), item
    css = (out / "styles.css").read_text()
    assert "min-width: 640px" in css and "grid-template-columns: 1fr" in css
    assert (out / ".nojekyll").exists()


def test_rebuild_is_deterministic_and_prunes(root, sample_files, npm_tarball, tmp_path):
    _populate(root, sample_files, npm_tarball)
    out = tmp_path / "site"
    index.build_index(root, out)
    first = (out / "sw.js").read_text() + (out / "catalog.json").read_text()
    stale = out / "files" / "python" / "stale.whl"
    stale.write_text("x")
    index.build_index(root, out)
    assert not stale.exists()
    assert first == (out / "sw.js").read_text() + (out / "catalog.json").read_text()


def test_missing_file_is_an_error(root, sample_files, tmp_path):
    import pytest

    registry.add_package(root, str(sample_files[0]))
    (root / "packages" / "python" / sample_files[0].name).unlink()
    with pytest.raises(registry.RegistryError):
        index.build_index(root, tmp_path / "site")


def test_empty_registry_builds(root, tmp_path):
    cat = index.build_index(root, tmp_path / "site")
    assert cat["packages"] == []
    assert (tmp_path / "site" / "simple" / "index.html").is_file()
