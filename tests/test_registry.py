from __future__ import annotations

import json

import pytest

from pkgyard import registry


def test_normalize():
    assert registry.normalize("Hello_World.pkg") == "hello-world-pkg"


def test_version_key_orders_numerically():
    vs = ["1.10.0", "1.2.0", "1.9.3"]
    assert sorted(vs, key=registry.version_key) == ["1.2.0", "1.9.3", "1.10.0"]


def test_add_wheel_and_sdist(root, sample_files):
    wheel, sdist = sample_files
    e1 = registry.add_package(root, str(wheel))
    e2 = registry.add_package(root, str(sdist))
    assert e1["name"] == "hello-pkgyard" and e1["version"] == "0.1.0"
    assert e1["requires_python"] == ">=3.9"
    assert e2["kind"] == "python"
    assert (root / "packages" / "python" / wheel.name).is_file()
    data = json.loads((root / "registry.json").read_text())
    assert len(data["packages"]) == 2


def test_add_is_idempotent(root, sample_files):
    wheel, _ = sample_files
    registry.add_package(root, str(wheel))
    registry.add_package(root, str(wheel), summary="changed")
    items = registry.entries(root)
    assert len(items) == 1 and items[0]["summary"] == "changed"


def test_add_npm(root, npm_tarball):
    e = registry.add_package(root, str(npm_tarball))
    assert (e["kind"], e["name"], e["version"]) == ("npm", "tiny", "1.2.0")
    assert e["summary"] == "A tiny npm pkg"


@pytest.mark.parametrize(
    "ref,expected",
    [
        ("ghcr.io/spiderth0n/pkgyard:1.0.0", ("ghcr.io/spiderth0n/pkgyard", "1.0.0")),
        ("ghcr.io/spiderth0n/pkgyard", ("ghcr.io/spiderth0n/pkgyard", "latest")),
        ("localhost:5000/app:dev", ("localhost:5000/app", "dev")),
    ],
)
def test_docker_refs(ref, expected):
    assert registry.parse_docker_ref(ref) == expected


def test_add_docker(root):
    e = registry.add_package(root, "ghcr.io/spiderth0n/pkgyard:0.1.0", summary="registry image")
    assert e["kind"] == "docker" and e["image"] == "ghcr.io/spiderth0n/pkgyard:0.1.0"


def test_filtering(root, sample_files, npm_tarball):
    registry.add_package(root, str(sample_files[0]))
    registry.add_package(root, str(npm_tarball))
    assert [e["name"] for e in registry.entries(root, "npm")] == ["tiny"]
    assert [e["name"] for e in registry.entries(root, query="HELLO")] == ["hello-pkgyard"]
    with pytest.raises(registry.RegistryError):
        registry.entries(root, "gem")


def test_errors(root, tmp_path):
    with pytest.raises(registry.RegistryError):
        registry.add_package(root, str(tmp_path / "missing.whl"))
    bad = tmp_path / "bad.whl"
    bad.write_text("not a zip")
    with pytest.raises(registry.RegistryError):
        registry.add_package(root, str(bad))
    with pytest.raises(registry.RegistryError):
        registry.add_package(root, "NOT A REF!", kind="docker")


def test_corrupt_registry_json(root):
    (root / "registry.json").write_text("{nope")
    with pytest.raises(registry.RegistryError):
        registry.load(root)
