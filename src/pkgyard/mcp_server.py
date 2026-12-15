"""Minimal MCP server (stdio, newline-delimited JSON-RPC 2.0) exposing Pkgyard actions."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from . import __version__, index, registry

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_packages",
        "description": "List packages in the registry, optionally filtered by kind or query.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": list(registry.KINDS)},
                "query": {"type": "string", "description": "Substring of name or summary."},
            },
        },
    },
    {
        "name": "package_info",
        "description": "Full details for one package: all versions, hashes and install commands.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "kind": {"type": "string", "enum": list(registry.KINDS)},
                "base_url": {"type": "string", "description": "Public URL of the site."},
            },
            "required": ["name"],
        },
    },
    {
        "name": "add_package",
        "description": (
            "Register a wheel/sdist/npm tarball (local file path) or a docker image reference."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "description": "File path or image reference."},
                "kind": {"type": "string", "enum": list(registry.KINDS)},
                "summary": {"type": "string"},
            },
            "required": ["source"],
        },
    },
    {
        "name": "build_index",
        "description": "Regenerate the static PEP 503 / npm index, catalog and PWA site.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "out": {"type": "string", "description": "Output dir (default <root>/site)."},
                "base_url": {"type": "string"},
            },
        },
    },
]


def _root() -> Path:
    return Path(os.environ.get("PKGYARD_ROOT") or ".").resolve()


def call_tool(name: str, args: dict[str, Any], root: Path | None = None) -> Any:
    """Run one tool and return a JSON-serialisable result. Raises RegistryError on bad input."""
    root = root or _root()
    if name == "list_packages":
        return [
            {k: e.get(k) for k in ("kind", "name", "version", "summary")}
            for e in registry.entries(root, args.get("kind"), args.get("query"))
        ]
    if name == "package_info":
        requested = str(args.get("name", ""))
        wanted = {requested, registry.normalize(requested)}
        catalog = index.build_catalog(root, args.get("base_url", ""))
        for pkg in catalog["packages"]:
            if pkg["name"] in wanted and args.get("kind") in (None, pkg["kind"]):
                return {**pkg, "install": index.install_commands(pkg, args.get("base_url", ""))}
        raise registry.RegistryError(f"package {requested!r} not found")
    if name == "add_package":
        if not args.get("source"):
            raise registry.RegistryError("'source' is required")
        return registry.add_package(root, args["source"], args.get("kind"), args.get("summary"))
    if name == "build_index":
        out = Path(args["out"]) if args.get("out") else root / "site"
        cat = index.build_index(root, out, args.get("base_url", ""))
        return {"out": str(out), "packages": len(cat["packages"]), "counts": cat["counts"]}
    raise KeyError(name)


def handle(message: dict[str, Any], root: Path | None = None) -> dict[str, Any] | None:
    """Handle one JSON-RPC message; returns a response dict or None for notifications."""
    method = message.get("method")
    msg_id = message.get("id")
    params = message.get("params") or {}

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code: int, text: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": text}}

    if msg_id is None:  # notification (e.g. notifications/initialized)
        return None
    if method == "initialize":
        return ok(
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pkgyard", "version": __version__},
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        tool = params.get("name")
        if tool not in {t["name"] for t in TOOLS}:
            return err(-32602, f"unknown tool: {tool}")
        try:
            result = call_tool(tool, params.get("arguments") or {}, root)
            return ok({"content": [{"type": "text", "text": json.dumps(result, indent=2)}]})
        except (registry.RegistryError, OSError) as exc:
            return ok({"content": [{"type": "text", "text": str(exc)}], "isError": True})
    return err(-32601, f"method not found: {method}")


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
            if not isinstance(message, dict):
                raise ValueError("not an object")
        except ValueError:
            reply: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            reply = handle(message)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
