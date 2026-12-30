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
docker compose up -d --build --wait
docker compose ps
```

```bash
# macOS / Linux
git clone https://github.com/NaskenAI/foundation-sprint-team-b.git
cd foundation-sprint-team-b
docker compose up -d --build --wait
docker compose ps
```

Check the app is running: open <http://localhost:8000/health>. You should see `{"status": "ok"}`.

Stop everything with `docker compose down`. Add `-v` to also delete the database volume.

No `.env` file is needed: every setting has a local-dev-only default. To override
something, for example a port that's already in use, copy `.env.example` to `.env`
and edit it there. Don't edit `docker-compose.yml`.

## Services

| Service    | Image                          | Host port (default) |
|------------|--------------------------------|---------------------|
| `postgres` | `postgres:17.12-alpine3.24`    | 5432                |
| `minio`    | `alpine/minio:RELEASE.2025-10-15T17-29-55Z` (pinned by digest) | 9000 (API) / 9101 (console) |
| `app`      | built from `Dockerfile` (`python:3.12.16-slim-bookworm`) | 8000 |

Ports are bound to `127.0.0.1`, so the services are reachable only from your own
machine. The default credentials (`local-dev-only`) are placeholders, not secrets.
Never reuse them anywhere else, and never commit real credentials. Put overrides in
`.env`, which is git-ignored.

The MinIO console is at <http://localhost:9101>. (Host port 9101 is used instead of 9001 because Windows often reserves 9001.) Log in with `MINIO_ROOT_USER` /
`MINIO_ROOT_PASSWORD` from your `.env`.

### MinIO image

MinIO no longer publishes official container images. `minio/minio` can't be pulled
from Docker Hub or Quay, and the upstream repository is archived. The Tech Lead chose
`alpine/minio:RELEASE.2025-10-15T17-29-55Z`, a community rebuild of the final upstream
release. It's pinned by tag **and** sha256 digest, so every machine pulls exactly the
same image. Because a third party builds it and it won't get updates, review this
choice before production use. The alternatives are building from upstream source or
switching to another S3-compatible store.

## Type checking

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
mypy src
```

mypy is configured in `pyproject.toml` (`strict = true`, `warn_unreachable = true`).

## Tests

With the virtual environment from "Type checking" active:

```powershell
pytest
```

pytest is configured in `pyproject.toml`. Test data must be synthetic: see the
data rules in `CLAUDE.md`.

## Contributing

- Never push directly to `main`. Work on a branch and open a pull request.
- Each PR needs **1 approving review from a code owner** (any teammate other than the
  author) and passing CI checks (`typecheck`, `compose`, `test`). These rules apply to admins too.
- GitHub cannot enforce these rules yet: branch protection and rulesets need GitHub Team
  (or a public repository), and this is a private repository on the Free plan. Until that
  changes, the rules are a team agreement, and whoever merges must check them first.
- Fill in every section of the PR template.
