from __future__ import annotations

import json

from pkgyard import cli


def test_add_list_build(root, sample_files, capsys):
    base = ["--root", str(root)]
    assert cli.main([*base, "add", str(sample_files[0])]) == 0
    assert cli.main([*base, "add", "ghcr.io/spiderth0n/pkgyard:0.1.0"]) == 0
    capsys.readouterr()

    assert cli.main([*base, "list"]) == 0
    text = capsys.readouterr().out
    assert "hello-pkgyard" in text and "docker" in text

    assert cli.main([*base, "list", "--kind", "docker", "--json"]) == 0
    assert [e["name"] for e in json.loads(capsys.readouterr().out)] == ["ghcr.io/spiderth0n/pkgyard"]

    assert cli.main([*base, "build-index", "--out", str(root / "out")]) == 0
    assert (root / "out" / "simple" / "hello-pkgyard" / "index.html").is_file()


def test_error_exit_code(root, capsys):
    assert cli.main(["--root", str(root), "add", str(root / "nope.whl")]) == 1
    assert "error" in capsys.readouterr().err


def test_list_empty(root, capsys):
    assert cli.main(["--root", str(root), "list"]) == 0
    assert "no packages" in capsys.readouterr().out
