# Foundation Sprint – Team B

Nasken AI Foundation Sprint, Team B. This repository currently covers
**Milestone 1: Repository and Environment**.

Team: Manya (Tech Lead, `@manyaa2004`), Medhini (`@Medhini2005`),
Likhitha (`@LikhithaNT`), Siddartha (`@sidda2026-star`).

## Prerequisites

- Git
- Docker Desktop (Windows/macOS) or Docker Engine + Compose v2 (Linux).
  On Windows, use the WSL 2 backend.
- Python 3.12+ (only needed to run mypy locally)

## Quick start

```powershell
# Windows (PowerShell)
git clone https://github.com/NaskenAI/foundation-sprint-team-b.git
cd foundation-sprint-team-b
Copy-Item .env.example .env
docker compose up -d --build --wait
docker compose ps
```

```bash
# macOS / Linux
git clone https://github.com/NaskenAI/foundation-sprint-team-b.git
cd foundation-sprint-team-b
cp .env.example .env
docker compose up -d --build --wait
docker compose ps
```

Check the app is running: open <http://localhost:8000/health>. You should see `{"status": "ok"}`.

Stop everything with `docker compose down`. Add `-v` to also delete the database volume.

If a port is already in use (for example, you have PostgreSQL installed locally), change
`POSTGRES_HOST_PORT` / `APP_HOST_PORT` in your `.env`. Don't edit `docker-compose.yml`.

## Services

| Service    | Image                          | Host port (default) |
|------------|--------------------------------|---------------------|
| `postgres` | `postgres:17.12-alpine3.24`    | 5432                |
| `minio`    | **not yet enabled – see below**| 9000 / 9001         |
| `app`      | built from `Dockerfile` (`python:3.12.16-slim-bookworm`) | 8000 |

All configuration and secrets come from `.env`, which is git-ignored. Never commit real credentials.

### Open decision: MinIO image

MinIO no longer publishes official container images. `minio/minio` can't be pulled
from Docker Hub or Quay, and the upstream repository is archived. The `minio` service
is already written in `docker-compose.yml`, but it's commented out until the team
agrees on a source. The options are:

1. A community rebuild of the last upstream release, pinned by tag and digest
   (for example `alpine/minio:RELEASE.2025-10-15T17-29-55Z`).
2. Build MinIO from the pinned upstream source tag in our own Dockerfile.
3. Use an S3-compatible alternative, if the sprint requirements allow it.

## Type checking

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
mypy src
```

mypy is configured in `pyproject.toml` (`strict = true`, `warn_unreachable = true`).

## Contributing

- `main` is protected. Never push directly to it. Work on a branch and open a pull request.
- Each PR needs **1 approving review from a code owner** (any teammate other than the
  author) and passing CI checks (`typecheck`, `compose`). These rules apply to admins too.
- Fill in every section of the PR template.
