# Phase 6 — Dashboard & Deployment (Day 13–14)

## 6.1 Dashboard (FastAPI + Jinja2 + HTMX — no Node build)
Pages:
- `/` today's status card, next run time, last 7 videos with state badges
- `/videos` table; `/videos/{id}` player (`<video controls>`), script, sources, asset licenses, event log, buttons **Approve / Reject / Regenerate / Retry**
- `/settings` niche, language, voice, create/publish time, review mode, pause toggle
- `/logs` latest `job_events` with level filter
- `/health` → `{"db":"ok","ffmpeg":"ok","token":"ok|expired"}`

Security (single user):
- Login with one password; store **argon2** hash in `.env` (`python -c "from argon2 import PasswordHasher as P;print(P().hash('yourpass'))"`); signed session cookie (`itsdangerous`), `HttpOnly`, `SameSite=Lax`, `Secure` in prod.
- CSRF token on POST forms; rate-limit login (5/min).
- Serve media only via `/media/{video_id}` that resolves the path from the DB and checks `resolved.is_relative_to(STORAGE_ROOT)` — no user-supplied paths.
- Don't expose to the open internet. Use **Tailscale** or **Cloudflare Tunnel** (both free).

## 6.2 Docker
`Dockerfile`:
```
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng fonts-noto-core && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn","autotube.web.app:app","--host","0.0.0.0","--port","8000"]
```
`docker-compose.yml`:
```
services:
  web:
    build: .
    env_file: .env
    ports: ["127.0.0.1:8000:8000"]
    volumes: ["./data:/app/data", "./storage:/app/storage", "./hf-cache:/root/.cache/huggingface"]
    restart: unless-stopped
  ticker:
    build: .
    env_file: .env
    command: sh -c "while true; do python -m autotube tick; sleep 900; done"
    volumes: ["./data:/app/data", "./storage:/app/storage", "./hf-cache:/root/.cache/huggingface"]
    restart: unless-stopped
```
Mounting the Hugging Face cache avoids re-downloading Kokoro/Whisper models.

## 6.3 Deploy steps (any 24/7 Linux box)
1. Install Docker + Compose; clone repo; copy `.env` and `data/yt_token.enc` + `client_secret.json` via `scp` (never via git).
2. `docker compose up -d --build`; run `docker compose run --rm web python -m autotube doctor`.
3. Reach the dashboard through Tailscale/Cloudflare Tunnel.
4. Do a `--dry-run`, then one private upload, then enable the daily schedule in review mode.

## 6.4 Backups & cleanup
- Nightly cron: `sqlite3 data/autotube.db ".backup 'data/backup/autotube-$(date +%F).db'"`, keep 14. Copy backups plus `yt_token.enc` somewhere off-box (e.g. a private cloud folder you already have).
- Cleanup job: delete `storage/<date>/` intermediates right after `PUBLISHED`; delete final MP4 after 30 days (YouTube holds the master).

## 6.5 Monitoring (free)
- Telegram alerts (already built) are your main monitor.
- Optional: healthchecks.io free ping at the end of every successful `tick` → alerts you if cron stops.

## Definition of done
All MVP acceptance criteria in `01_BLUEPRINT_REVIEW.md` pass on the deployed box; reboot the machine and confirm everything comes back by itself.

## Prompt to paste
> Implement Phase 6 from docs/09_PHASE6_DASHBOARD_DEPLOY.md. Jinja2 + HTMX only, no JS build. Enforce the media path check and login rate limit. Provide Dockerfile and compose exactly as specified and a `scripts/backup.sh`.
