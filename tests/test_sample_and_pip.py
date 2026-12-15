from __future__ import annotations

import shutil
import subprocess
import sys

import pytest

from pkgyard import index, registry

from .conftest import REPO, SAMPLE


def test_committed_sample_matches_reproducible_build(builder, tmp_path):
    wheel = builder.build_wheel(SAMPLE, tmp_path)
    committed = REPO / "packages" / "python" / wheel.name
    assert committed.read_bytes() == wheel.read_bytes()
    sdist = builder.build_sdist(SAMPLE, tmp_path)
    assert (REPO / "packages" / "python" / sdist.name).read_bytes() == sdist.read_bytes()


def test_repo_registry_serves_sample(tmp_path):
    names = {e["name"] for e in registry.entries(REPO)}
    assert "hello-pkgyard" in names
    index.build_index(REPO, tmp_path / "site")
    assert (tmp_path / "site" / "simple" / "hello-pkgyard" / "index.html").is_file()


@pytest.mark.skipif(shutil.which("pip") is None and not sys.executable, reason="pip missing")
def test_pip_installs_from_generated_index(root, sample_files, tmp_path):
    registry.add_package(root, str(sample_files[0]))
    out = tmp_path / "site"
    index.build_index(root, out)
    target = tmp_path / "target"
    proc = subprocess.run(
        [
            sys.executable, "-m", "pip", "install", "--no-deps", "--no-cache-dir",
            "--disable-pip-version-check", "--target", str(target),
            "--index-url", (out / "simple").as_uri() + "/", "hello-pkgyard",
        ],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    run = subprocess.run(
        [sys.executable, "-m", "hello_pkgyard", "tests"],
        capture_output=True, text=True, env={"PYTHONPATH": str(target)},
    )
    assert run.stdout.strip() == "Hello, tests, from Pkgyard!"
