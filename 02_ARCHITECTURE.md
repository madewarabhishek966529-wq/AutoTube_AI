# Final Architecture (free, single-box)

```
cron (every 15 min) ──► python -m autotube tick
                           │  creates today's job if due; advances any pending/retry jobs
                           ▼
  ┌───────── pipeline (resumable stages, each persists output) ─────────┐
  topic ► script ► quality gate ► voice ► captions ► visuals ► render ► validate ► review/publish
  └──────────────────────────────────────────────────────────────────────┘
        │ SQLite (WAL)         │ storage/YYYY-MM-DD/…        │ Telegram alerts
        ▼                      ▼                              ▼
  FastAPI + Jinja/HTMX dashboard (approve / reject / retry / settings / logs)
                           │
                    YouTube Data API v3 (resumable upload, publishAt)
```

## Why no Celery/Redis
One daily job, ~5–10 min of work. A DB state column + `tick` is restart-safe, debuggable with `sqlite3`, and runs anywhere (cron, systemd timer, GitHub Actions). If you ever need multi-channel scale, swap SQLite→Postgres and `tick`→a queue.

## Repo layout
```
autotube-ai/
├── autotube/
│   ├── __main__.py            # CLI: tick, run-daily, auth, doctor, serve
│   ├── config.py              # pydantic-settings, reads .env
│   ├── db.py  models.py       # SQLAlchemy 2.0
│   ├── pipeline/
│   │   ├── runner.py          # stage loop, retries, state transitions
│   │   ├── topics.py          # RSS / Wikipedia / HN collectors + dedupe
│   │   ├── script.py          # grounded generation + verifier
│   │   ├── quality.py         # length, similarity, banned topics
│   │   ├── voice.py           # Kokoro / Piper
│   │   ├── captions.py        # faster-whisper → ASS
│   │   ├── visuals.py         # Pexels / Pixabay / text-card
│   │   ├── render.py          # FFmpeg
│   │   └── validate.py        # ffprobe checks
│   ├── llm.py                 # provider chain
│   ├── youtube/{auth.py,upload.py,status.py}
│   ├── notify.py              # Telegram
│   └── web/{app.py,templates/,static/}
├── assets/{fonts/,music/,templates/}
├── storage/                   # gitignored
├── data/autotube.db           # gitignored
├── tests/
├── docs/                      # this pack
├── Dockerfile  docker-compose.yml  .env.example  .gitignore  README.md
```

## Database (SQLite; SQLAlchemy models)
- `settings` (single row): niche, language, voice, timezone, create_time, publish_time, review_mode, daily_enabled
- `topics`: id, title, title_hash, source_name, source_url, source_text, status(candidate/used/rejected), created_at
- `scripts`: id, topic_id, json, word_count, similarity_max, verifier_report, version
- `videos`: id, **idempotency_key UNIQUE** (`channel:YYYY-MM-DD`), topic_id, script_id, state, file_path, duration, title, description, tags, publish_at, youtube_video_id, attempts, next_retry_at, last_error, created_at
- `assets`: id, video_id, kind(audio/image/clip/subtitle), path, source_url, license, provider
- `job_events`: id, video_id, stage, level, message, at   ← powers the logs page
- `analytics`: video_id, fetched_at, views, likes, comments

## States
`TOPIC_SELECTED → SCRIPT_READY → VOICE_READY → CAPTIONS_READY → VISUALS_READY → RENDERED → VALIDATED → AWAITING_REVIEW → SCHEDULED/UPLOADING → PUBLISHED`
Side states: `RETRY_PENDING`, `FAILED`, `FAILED_AUTH`, `CANCELLED`, `REJECTED`.
Rule: a stage runs only if its output isn't already recorded → free resumability.

## Error classes
| Class | Examples | Action |
|---|---|---|
| Retryable | network, 5xx, 429, LLM provider down | exponential backoff (1m→2m→4m… cap 30m, max 5), switch LLM provider |
| Next-day | `quotaExceeded`, `uploadLimitExceeded` | `RETRY_PENDING` with `next_retry_at` = tomorrow |
| Fatal-config | `invalid_grant`, 401 | `FAILED_AUTH`, alert, **stop** |
| Fatal-content | verifier rejects 3× | pick next topic (max 3), else `FAILED` + alert |

## Secrets
`.env` only (gitignored). YouTube token stored as `data/yt_token.enc` (Fernet key in `.env`). Never log tokens; logger has a redaction filter for anything matching key patterns.

## Config defaults
```
TIMEZONE=Asia/Kolkata
CREATE_TIME=16:30          # pipeline starts
PUBLISH_TIME=19:00         # YouTube publishAt
REVIEW_MODE=true
TARGET_SECONDS=25-45
LANGUAGE=en                # or hi
```
