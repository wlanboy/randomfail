# Lokaler Betrieb und Docker

## Voraussetzungen

- Python 3.12 oder neuer (das Image nutzt 3.15)
- [uv](https://github.com/astral-sh/uv)

## Start mit uv

```bash
uv sync
uv run --env-file .env uvicorn main:app --host 0.0.0.0 --port 8080
```

Erreichbar unter http://localhost:8080. Zum Testen einen freien Port statt 8080 wählen, falls dieser belegt ist.

## Qualitätsprüfung

```bash
uv run ruff check .
uv run pyright .
uv run pytest
```

Die CI führt dieselben Schritte aus ([ci.yaml](../.github/workflows/ci.yaml)) und prüft zusätzlich, dass `requirements.txt` zum Lockfile passt.

Die Abhängigkeiten aktualisiert man so:

```bash
uv lock --upgrade
uv sync
uv export --format requirements-txt --no-hashes --no-dev --no-emit-project -o requirements.txt
```

`requirements.txt` muss dem Export aus `uv.lock` entsprechen, sonst schlägt der Schritt `Check requirements.txt` in der CI fehl.

## Docker

```bash
docker build -t randomfail .
docker run -p 8080:8080 --env-file .env randomfail
```

Das [Dockerfile](../Dockerfile) arbeitet in zwei Stufen:

1. Builder: virtuelle Umgebung aus `requirements.txt`, nur Binary-Wheels
2. Laufzeit: `python:3.15-slim`, Nutzer `appuser` (UID/GID 1000), kopiert nur `main.py`, `templates/` und `static/`

Der Container startet `uvicorn` auf Port 8080. Die UID 1000 passt zum `securityContext` im Chart.

## Image veröffentlichen

Der Workflow [docker-publish.yml](../.github/workflows/docker-publish.yml) baut `wlanboy/randomfail:latest` und pusht es zu Docker Hub. Er startet bei Tags, die auf `d` enden, oder manuell (`workflow_dispatch`).
