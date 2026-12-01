# Phase 5 — Automation, Retries, Review (Day 12–13)

**Goal:** `tick` run every 15 min by cron does everything, safely, repeatedly, and tells you what happened.

## 5.1 `tick` algorithm (`pipeline/runner.py`)
```
tick():
  s = settings
  if not s.daily_enabled: return
  now = now(tz)
  key = f"main:{now.date()}"
  if now.time() >= CREATE_TIME and no video with idempotency_key=key:
      create video row (UNIQUE key makes double-create impossible) → state TOPIC_SELECTED
  for v in videos where state not in (PUBLISHED, SCHEDULED, FAILED, FAILED_AUTH, CANCELLED, REJECTED)
                    and (next_retry_at is null or next_retry_at <= now):
      advance(v)
advance(v):
  for stage in STAGES:
      if stage.is_done(v): continue
      try: stage.run(v); commit
      except Retryable as e: v.attempts+=1; v.next_retry_at = backoff(v.attempts); state=RETRY_PENDING; log; return
      except NextDay: next_retry_at = tomorrow 06:00; return
      except AuthError: state=FAILED_AUTH; notify; return
      except ContentRejected: pick next topic (max 3) else FAILED; notify
  # after VALIDATED:
  if REVIEW_MODE: state=AWAITING_REVIEW; notify(with preview link); return
  else: upload with publishAt
```
Use a lock so two ticks never run at once: `flock` on `data/tick.lock` (or SQLite `BEGIN IMMEDIATE` row lock).

## 5.2 Backoff
`min(60 * 2**attempts, 1800)` seconds, max 5 attempts, add ±20% jitter. After max → `FAILED` + alert.

## 5.3 Review mode (default ON)
- Telegram message: title, duration, source links, link to dashboard preview.
- Dashboard: **Approve** → upload (`publishAt` = next `PUBLISH_TIME`), **Reject** → `REJECTED` (topic returns to pool as `rejected`), **Regenerate** → new topic.
- If not approved by `PUBLISH_TIME`, do nothing (never auto-publish unreviewed in review mode).
- Plan: stay in review mode for the first ~30 videos. Then optionally set `REVIEW_MODE=false`, keeping the verifier and similarity gates.

## 5.4 Notifications (`notify.py`)
`POST https://api.telegram.org/bot<TOKEN>/sendMessage` with `chat_id`, `text`. Send on: awaiting review, published, failed, auth failure, and a weekly summary (videos, errors, views from `analytics`).

## 5.5 Analytics (light)
Nightly: `videos.list(part="statistics", id=…)` for last 30 videos → `analytics` table. 1 quota unit per call batch (up to 50 ids).

## 5.6 Scheduling options
- **cron (Linux/Pi/Oracle):** `*/15 * * * * cd /opt/autotube-ai && docker compose run --rm app python -m autotube tick >> data/tick.log 2>&1`
- **Compose ticker container:** `command: sh -c "while true; do python -m autotube tick; sleep 900; done"`
- **GitHub Actions (headless):** workflow `on: schedule: - cron: '30 11 * * *'` (UTC; IST = UTC+5:30) running `run-daily`; commit `data/state.json` back to a private repo to remember used topics. Schedules can be delayed and are auto-disabled on inactive repos; use `workflow_dispatch` as a manual backup.

## Tests
- tick twice → one video row
- kill during `render` (simulate exception) → next tick resumes at `render`, TTS not re-run (assert call counts)
- `AuthError` → `FAILED_AUTH`, zero retries
- backoff sequence correct and capped
- review mode never calls upload

## Definition of done
Leave it running 3 days on the real box. Each day: one video, one Telegram review ping, zero duplicates, clean logs.

## Prompt to paste
> Implement Phase 5 from docs/08_PHASE5_AUTOMATION.md. `tick` must be idempotent and restart-safe; use a file lock. Add the listed tests with fakes for LLM, TTS and YouTube so they run offline.
