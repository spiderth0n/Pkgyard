# Pkgyard

**A package registry that lives in a GitHub repo.** Drop wheels, sdists and npm tarballs into git, run `pkgyard build-index`, and GitHub Pages serves:

- a **PEP 503 simple index** → `pip install --index-url https://<user>.github.io/Pkgyard/simple/ <pkg>`
- an **npm-style static metadata index** (packuments + tarballs)
- a **responsive, installable PWA catalog** to browse everything on desktop and phone (works offline)
- docs and workflows for publishing **Docker images to GHCR** on tag
- **MCP tools** (`list_packages`, `package_info`, `add_package`, `build_index`) so an AI client can manage the registry

Pure standard library, Python 3.11+, no runtime dependencies. A tiny sample package (`hello-pkgyard`) is included so the index serves something from day one.

## Quick start
```bash
make install            # .venv + pip install -e '.[dev]'
make test               # ruff + pytest (offline)
make demo               # build index, list, pip-install the sample from the local index
make run                # serve the catalog at http://127.0.0.1:8000/
```
Or by hand:
```bash
pkgyard add dist/mypkg-1.0.0-py3-none-any.whl     # also .tar.gz, .tgz or ghcr.io/you/img:tag
pkgyard list [--kind python|npm|docker] [-q text] [--json]
pkgyard build-index --out site --base-url https://<user>.github.io/Pkgyard
pkgyard serve --port 8000
```
Use `--root DIR` or `PKGYARD_ROOT` to point at a registry elsewhere.

## Publishing with GitHub Pages
1. Create a repo from this one (or fork it) and enable **Settings → Pages → Source: GitHub Actions**.
2. `pkgyard add` your files, commit `registry.json` and `packages/`, push.
3. `pages.yml` regenerates the whole static site and deploys it. Tag `vX.Y.Z` to also build a GitHub Release and a GHCR image.

Full walkthrough, npm caveats and GHCR steps: [docs/publishing.md](docs/publishing.md).

## Desktop and mobile
- **Desktop:** CLI + local `pkgyard serve`; the catalog is installable from Chrome/Edge (“Install app”).
- **Mobile:** open the Pages URL on your phone and “Add to Home Screen”. The layout is mobile-first (single column at 360px, 2 and 3 columns on wider screens), touch targets are ≥44px, dark mode and safe-area insets are supported, and a service worker keeps the shell and last catalog available offline.
- **AI clients / plugin:** the MCP server below can be packaged by [Replin](https://github.com/spiderth0n/Replin) for Claude Desktop, generic MCP clients, Android and iOS.

## Architecture
```
 registry.json + packages/            (source of truth, in git)
        │  pkgyard add            ← CLI / MCP add_package
        ▼
   registry.py ── index.py ──► site/
                              ├─ simple/<name>/index.html   PEP 503 (+ #sha256, requires-python)
                              ├─ npm/<name>/index.json      npm-style packument
                              ├─ files/{python,npm}/…       the artifacts
                              ├─ catalog.json               what the PWA reads
                              └─ index.html app.js sw.js manifest.webmanifest   PWA
        ▲
   mcp_server.py (stdio JSON-RPC) · cli.py · GitHub Actions (ci, pages, release, docker)
```
Docker entries only store the image reference (layers live in GHCR).

## MCP server
`pkgyard-mcp` (or `python -m pkgyard.mcp_server`, or `pkgyard mcp`) speaks newline-delimited JSON-RPC over stdio.

| Tool | Arguments | Result |
|---|---|---|
| `list_packages` | `kind?`, `query?` | kind, name, version, summary |
| `package_info` | `name`, `kind?`, `base_url?` | versions, hashes, install commands |
| `add_package` | `source`, `kind?`, `summary?` | the registered entry |
| `build_index` | `out?`, `base_url?` | output dir, package counts |

Claude Desktop config (set `PKGYARD_ROOT` to your registry checkout):
```json
{ "mcpServers": { "pkgyard": { "command": "pkgyard-mcp", "env": { "PKGYARD_ROOT": "/path/to/Pkgyard" } } } }
```

## Replin (desktop and mobile plugin)
[Replin](https://github.com/spiderth0n/Replin) turns this MCP server into an installable plugin. A ready manifest is in [`replin/pkgyard-manifest.json`](replin/pkgyard-manifest.json) (a test keeps it in sync with the server's tools).
```bash
pip install git+https://github.com/spiderth0n/Replin
replin convert . --target claude_desktop --manifest-file replin/pkgyard-manifest.json --out dist/claude
replin convert . --target generic_mcp    --manifest-file replin/pkgyard-manifest.json --out dist/mcp
replin convert . --target android_shell  --manifest-file replin/pkgyard-manifest.json --out dist/android
replin convert . --target ios_shell      --manifest-file replin/pkgyard-manifest.json --out dist/ios
# or probe the live server instead of the static manifest:
replin inspect "python -m pkgyard.mcp_server"
```
Android/iOS output is starter code for a host app (see Replin's docs); phones cannot load plugins on their own, but the PWA works there directly.

## Docker
```bash
docker build -t pkgyard . && docker run -p 8080:8080 pkgyard    # serves this registry
```
The `docker.yml` workflow publishes the same image to `ghcr.io/<owner>/<repo>` on tags.

## Layout
`src/pkgyard/` library, CLI, MCP server and PWA (`web/`) · `samples/hello-pkgyard/` sample package · `scripts/` reproducible stdlib wheel/sdist builder and icon generator · `tests/` offline pytest suite · `docs/` · `replin/` · `.github/workflows/`.

## License and EULA
- [LICENSE](LICENSE) — MIT, for the source code.
- [EULA.md](EULA.md) — for end users of packaged or hosted builds (for example plugins produced with Replin). It is a template, not legal advice.
