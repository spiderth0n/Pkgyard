# Self-hosted Pkgyard: builds the static site on start and serves it.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY registry.json ./registry.json
COPY packages ./packages
EXPOSE 8080
ENTRYPOINT ["pkgyard", "--root", "/app"]
CMD ["serve", "--host", "0.0.0.0", "--port", "8080"]
