# Phase 1 — Foundation (Day 1–2)

**Goal:** a runnable skeleton: config, DB, CLI, logging, health check, tests. No AI, no video yet.

## Tasks
1. Create repo `autotube-ai` (private on GitHub) with the layout in `02_ARCHITECTURE.md`. Add `.gitignore` first.
2. `config.py` with `pydantic-settings`; fail fast with a clear message when a required var is missing.
3. `db.py` + `models.py`: tables from doc 02. SQLite with `PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON`.
   - `videos.idempotency_key` **UNIQUE**.
4. CLI (`argparse` or `typer`): `doctor`, `tick`, `run-daily`, `auth`, `serve`. Only `doctor` and stubs now.
5. `doctor` checks and prints OK/FAIL for: Python ≥3.11, `ffmpeg`/`ffprobe` on PATH, `espeak-ng`, writable `data/` and `storage/`, each configured API key present (don't call APIs yet), timezone valid.
6. Logging: JSON lines to stdout + `job_events` table helper `log_event(video_id, stage, level, msg)`. Add a redaction filter for anything resembling `key|token|secret|authorization`.
7. Helper `today_key(tz)` → `"main:2026-12-02"` style idempotency key.
8. Dockerfile (python:3.11-slim + ffmpeg + espeak-ng) and a minimal compose with one `app` service — can be finished in phase 6.

## Tests (pytest)
- creating two videos with the same idempotency key raises `IntegrityError`
- `today_key` respects timezone around midnight IST
- redaction filter hides a fake API key
- `doctor` returns non-zero when ffmpeg is missing (mock `shutil.which`)

## Definition of done
- `python -m autotube doctor` runs and reports honestly
- `pytest` green
- First commit pushed, `.env` NOT in history (`git log -p | grep -i key` is empty)

## Prompt to paste
> Implement Phase 1 from docs/04_PHASE1_FOUNDATION.md using the layout in docs/02_ARCHITECTURE.md. SQLite only, no Redis/Celery. Write the tests listed. Stop when `doctor` and `pytest` pass and show me the output.
