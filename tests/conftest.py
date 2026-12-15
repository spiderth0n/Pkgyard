from __future__ import annotations

import importlib.util
import io
import json
import tarfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SAMPLE = REPO / "samples" / "hello-pkgyard"


def _load_builder():
    spec = importlib.util.spec_from_file_location("build_sample", REPO / "scripts" / "build_sample.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def builder():
    return _load_builder()


@pytest.fixture()
def sample_files(builder, tmp_path):
    out = tmp_path / "dist"
    return builder.build_wheel(SAMPLE, out), builder.build_sdist(SAMPLE, out)


@pytest.fixture()
def npm_tarball(tmp_path):
    path = tmp_path / "tiny-1.2.0.tgz"
    pkg = json.dumps({"name": "tiny", "version": "1.2.0", "description": "A tiny npm pkg"}).encode()
    with tarfile.open(path, "w:gz") as tf:
        ti = tarfile.TarInfo("package/package.json")
        ti.size = len(pkg)
        tf.addfile(ti, io.BytesIO(pkg))
    return path


@pytest.fixture()
def root(tmp_path):
    r = tmp_path / "registry"
    r.mkdir()
    return r
