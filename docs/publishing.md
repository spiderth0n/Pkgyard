# Publishing guide

Everything is static files in git. The flow is always: **add** → **commit** → push (or tag) → Actions rebuild Pages.

## Python (PEP 503)
```bash
python -m build                      # in your project; makes dist/*.whl and *.tar.gz
pkgyard add dist/mypkg-1.0.0-py3-none-any.whl
pkgyard add dist/mypkg-1.0.0.tar.gz
git add registry.json packages && git commit -m "Add mypkg 1.0.0" && git push
```
After the Pages workflow finishes:
```bash
pip install --index-url https://<user>.github.io/<repo>/simple/ mypkg
# keep PyPI for dependencies:
pip install --extra-index-url https://<user>.github.io/<repo>/simple/ mypkg
```
The index is `simple/<normalised-name>/index.html` with `#sha256=` fragments and `data-requires-python`, as PEP 503 / 592-style clients expect.

## npm-style metadata
```bash
npm pack                              # produces mypkg-1.0.0.tgz
pkgyard add mypkg-1.0.0.tgz
```
Generates `npm/<name>/index.json` (a packument with `dist-tags`, `versions`, `dist.tarball`, `shasum`, `integrity`) and serves tarballs under `files/npm/`.
Always build with `--base-url` in CI (the Pages workflow does) so tarball URLs are absolute.

**Honest limits:** GitHub Pages cannot do npm's dynamic routes, so `npm install --registry …/npm/ name` is *experimental* (it relies on `GET /npm/<name>/` returning the packument, which Pages does via index.html). The reliable path is installing the tarball URL the catalog shows: `npm install https://<user>.github.io/<repo>/files/npm/mypkg-1.0.0.tgz`. Publishing (`npm publish`) is not supported; you `add` tarballs.

## Docker images on GHCR
Docker layers are not stored in git. Pkgyard records the *reference* so the catalog can show `docker pull`, and `.github/workflows/docker.yml` builds and pushes the image on tag.

1. Tag a release: `git tag v0.1.0 && git push origin v0.1.0`.
2. The workflow logs in to `ghcr.io` with the built-in `GITHUB_TOKEN` (needs `packages: write`, already set) and pushes `ghcr.io/<owner>/<repo>:0.1.0`, `:0.1` and `:latest`.
3. By default a new GHCR package is private. Make it public once under *Your profile → Packages → <package> → Package settings → Change visibility*.
4. Record it: `pkgyard add ghcr.io/<owner>/<repo>:0.1.0 --summary "…"`.

To push any other image manually:
```bash
echo $GITHUB_TOKEN | docker login ghcr.io -u <user> --password-stdin   # token needs write:packages
docker tag myimage ghcr.io/<user>/myimage:1.0.0 && docker push ghcr.io/<user>/myimage:1.0.0
pkgyard add ghcr.io/<user>/myimage:1.0.0
```

## What each workflow does
| Workflow | Trigger | Does |
|---|---|---|
| `ci.yml` | push / PR | ruff, pytest on 3.11–3.13, builds the site |
| `pages.yml` | push to main, `v*` tags | `pkgyard build-index --base-url …` then deploys to GitHub Pages |
| `release.yml` | `v*` tag | builds pkgyard's own wheel/sdist, creates a GitHub Release |
| `docker.yml` | `v*` tag | builds the Docker image and pushes to GHCR |

## Private registries
Pages sites of private repos are only private on Enterprise plans; otherwise assume anything you publish is public.
