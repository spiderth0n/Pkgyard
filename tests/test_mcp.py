from __future__ import annotations

import json
import os
import subprocess
import sys

from pkgyard import mcp_server

from .conftest import REPO

EXPECTED = {"list_packages", "package_info", "add_package", "build_index"}


def _call(root, name, args):
    resp = mcp_server.handle(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
        root,
    )
    return resp["result"]


def test_initialize_and_list():
    init = mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init["result"]["serverInfo"]["name"] == "pkgyard"
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    tools = mcp_server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert {t["name"] for t in tools} == EXPECTED
    assert all(t["inputSchema"]["type"] == "object" for t in tools)


def test_tool_workflow(root, sample_files):
    added = _call(root, "add_package", {"source": str(sample_files[0])})
    assert "isError" not in added
    listing = json.loads(_call(root, "list_packages", {})["content"][0]["text"])
    assert listing[0]["name"] == "hello-pkgyard"
    info = json.loads(
        _call(root, "package_info", {"name": "Hello_Pkgyard", "base_url": "https://x.test"})[
            "content"
        ][0]["text"]
    )
    assert info["latest"] == "0.1.0"
    assert info["install"]["pip"].startswith("pip install --index-url https://x.test/simple/")
    built = json.loads(_call(root, "build_index", {"out": str(root / "s")})["content"][0]["text"])
    assert built["packages"] == 1 and (root / "s" / "catalog.json").is_file()


def test_tool_errors(root):
    res = _call(root, "package_info", {"name": "ghost"})
    assert res["isError"] is True
    res = _call(root, "add_package", {"source": "/no/such/file.whl"})
    assert res["isError"] is True
    bad = mcp_server.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "x"}})
    assert bad["error"]["code"] == -32602
    unknown = mcp_server.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})
    assert unknown["error"]["code"] == -32601


def test_stdio_roundtrip(root):
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    ]
    stdin = "\n".join(json.dumps(m) for m in msgs) + "\nnot json\n"
    proc = subprocess.run(
        [sys.executable, "-m", "pkgyard.mcp_server"],
        input=stdin, capture_output=True, text=True, timeout=30,
        env={**os.environ, "PKGYARD_ROOT": str(root)},
    )
    lines = [json.loads(x) for x in proc.stdout.splitlines()]
    assert [x.get("id") for x in lines] == [1, 2, None]
    assert lines[2]["error"]["code"] == -32700
    assert {t["name"] for t in lines[1]["result"]["tools"]} == EXPECTED


def test_replin_manifest_matches_server():
    manifest = json.loads((REPO / "replin" / "pkgyard-manifest.json").read_text())
    assert {t["name"] for t in manifest["tools"]} == EXPECTED
    by_name = {t["name"]: t for t in mcp_server.TOOLS}
    for tool in manifest["tools"]:
        schema = by_name[tool["name"]]["inputSchema"]
        assert {p["name"] for p in tool["parameters"]} == set(schema["properties"])
        required = {p["name"] for p in tool["parameters"] if p["required"]}
        assert required == set(schema.get("required", []))
