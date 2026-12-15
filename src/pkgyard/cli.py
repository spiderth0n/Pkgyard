"""pkgyard command line: add / build-index / list / serve / mcp."""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from . import __version__, index, registry


def _root(value: str | None) -> Path:
    return Path(value or os.environ.get("PKGYARD_ROOT") or ".").resolve()


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pkgyard", description="A package registry served from a GitHub repo."
    )
    p.add_argument("--version", action="version", version=f"pkgyard {__version__}")
    p.add_argument("--root", help="registry root (default: $PKGYARD_ROOT or cwd)")
    sub = p.add_subparsers(dest="command", required=True)

    a = sub.add_parser("add", help="register a wheel/sdist/npm tarball or a docker image ref")
    a.add_argument("source", help="file path or image reference (ghcr.io/owner/name:tag)")
    a.add_argument("--kind", choices=registry.KINDS, help="override auto-detection")
    a.add_argument("--summary", help="one line description")

    b = sub.add_parser("build-index", help="generate the static site (PEP 503 + npm + PWA)")
    b.add_argument("--out", help="output dir (default: <root>/site)")
    b.add_argument("--base-url", default=os.environ.get("PKGYARD_BASE_URL", ""),
                   help="public URL of the site, e.g. https://user.github.io/Pkgyard")

    ls = sub.add_parser("list", help="list registered packages")
    ls.add_argument("--kind", choices=registry.KINDS)
    ls.add_argument("--query", "-q")
    ls.add_argument("--json", action="store_true", help="machine readable output")

    s = sub.add_parser("serve", help="build the site and serve it locally")
    s.add_argument("--out", help="site dir (default: <root>/site)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)

    sub.add_parser("mcp", help="run the MCP server on stdio")
    return p


def _cmd_list(root: Path, args: argparse.Namespace) -> int:
    items = registry.entries(root, args.kind, args.query)
    if args.json:
        print(json.dumps(items, indent=2, sort_keys=True))
        return 0
    if not items:
        print("no packages")
        return 0
    width = max(len(e["name"]) for e in items)
    for e in items:
        print(f"{e['kind']:<7} {e['name']:<{width}}  {e['version']:<10} {e.get('summary', '')}")
    return 0


def _cmd_serve(root: Path, args: argparse.Namespace) -> int:
    out = Path(args.out) if args.out else root / "site"
    base = f"http://{args.host}:{args.port}"
    index.build_index(root, out, base_url=base)
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(out))
    with http.server.ThreadingHTTPServer((args.host, args.port), handler) as httpd:
        print(f"serving {out} at {base}/  (pip install --index-url {base}/simple/ <name>)")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = _root(args.root)
    try:
        if args.command == "add":
            e = registry.add_package(root, args.source, args.kind, args.summary)
            print(f"added {e['kind']} {e['name']} {e['version']}")
        elif args.command == "build-index":
            out = Path(args.out) if args.out else root / "site"
            cat = index.build_index(root, out, args.base_url)
            n = len(cat["packages"])
            print(f"built {n} package(s) into {out}")
        elif args.command == "list":
            return _cmd_list(root, args)
        elif args.command == "serve":
            return _cmd_serve(root, args)
        elif args.command == "mcp":
            from . import mcp_server

            return mcp_server.main()
    except registry.RegistryError as exc:
        print(f"pkgyard: error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
