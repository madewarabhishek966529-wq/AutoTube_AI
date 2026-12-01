# Blueprint Review — what's good, what's wrong, what I changed

## Keep (already good)
- Explicit job states, per-stage persistence, idempotency key (`channel + date`).
- Validate the MP4 before upload; verify status *after* upload.
- Resumable upload, bounded backoff, don't retry permanent errors.
- Compliance section, non-goals, acceptance criteria.

## Problems and fixes

| # | Problem in v1 | Why it matters | Fix |
|---|---|---|---|
| 1 | Postgres + Redis + Celery + Beat + React + JWT/Argon2 | 1 user, 1 channel, 1 video/day. Five moving services = more failure points, more RAM, harder free hosting. | SQLite (WAL) + a `jobs`/`videos` state table + a single `tick` command from cron. SQLAlchemy keeps Postgres a one-line swap later. |
| 2 | Not free: OpenAI option, "commercial TTS", paid VPS, `oauth_credentials` encryption in DB | You asked for free. | Free-tier LLM chain, local Kokoro TTS, local faster-whisper, Pexels/Pixabay, free hosting options (doc 03). |
| 3 | Edge TTS recommended | Unofficial endpoint (reverse-engineered Edge read-aloud). Can break or violate terms. | Kokoro (Apache-2.0, local) primary, Piper fallback. Edge TTS only as a personal, non-monetized last resort. |
| 4 | OAuth setup silent on consent-screen status | External apps left in **Testing** status get refresh tokens that expire in ~7 days → your "daily" job dies weekly. | Set consent screen to **In production** (you'll see an "unverified app" warning for your own account; that's fine for personal use). Re-verify in Cloud Console. |
| 5 | Quota/private-upload notes were "check docs" | Now verifiable. | `videos.insert`: own bucket, default 100 calls/day, 1 unit each. Unverified-project private lock was lifted Nov 2, 2026. Still test one upload and check the resulting visibility. |
| 6 | "Check factual claims against sources" with no mechanism | LLMs hallucinate. Wrong facts = strikes, bad channel. | Ground every script in fetched source text, force JSON with `sources[]`, run a second *verifier* LLM pass listing unsupported claims, reject on any. Store source URLs. |
| 7 | Fully automatic publish from day 1 | One bad video is public. Also raises "inauthentic/mass-produced" risk. | `AWAITING_REVIEW` state. First ~30 videos: upload private/scheduled, approve via Telegram/dashboard. Flip to auto later. |
| 8 | Visuals "create or retrieve licensed" (undefined) | Biggest unknown in the whole project. | Pexels → Pixabay → local Pillow text-card + Ken Burns fallback. Log source URL + license per asset. |
| 9 | Background music allowed "when licensed" | Content ID claims, strikes. | No music by default. Optional: hand-pick CC0 tracks into `assets/music/`. |
| 10 | Dedupe only by "not recently used" | Weak. | Normalized title hash + rapidfuzz similarity vs last 60 scripts + DB unique `(channel, date)`. |
| 11 | No notifications | Unattended system that fails silently. | Telegram bot (free): success, failure, approval request. |
| 12 | No backup/cleanup plan | Disk fills with intermediates. | Keep final MP4 30 days, delete intermediates on success, nightly SQLite backup (`.backup`). |
| 13 | Timezone only mentioned | Missed publish windows. | Store `Asia/Kolkata`, convert with `zoneinfo`, send `publishAt` in UTC RFC3339. |
| 14 | Duration "30–60s" | Shorts can now be longer, but retention favors short. | Target 25–45 s; validator hard-fails > 59 s and < 15 s. |
| 15 | Missing newer API fields | Policy/API drift. | Set `selfDeclaredMadeForKids`, `containsSyntheticMedia` (config-driven), `hasPaidProductPlacement=false` explicitly. Optional Shorts thumbnail via `thumbnails.set`. |
| 16 | 25-day plan | Padded for hand-coding. | 12–14 days with an AI agent + these docs (assumption; real time varies). |
| 17 | Users/JWT tables | Multi-tenant leftovers contradicting your own non-goals. | One admin password hash in `.env`, session cookie, bind behind Tailscale/Cloudflare Tunnel. |
| 18 | Niche not chosen | Everything downstream depends on it. | Default: daily "science/space/tech explainer" from Wikipedia + NASA/science RSS. Avoid health, finance, politics/news (high policy + accuracy risk). |

## Risks that remain (be honest with yourself)
- **Policy:** YouTube demonetizes repetitive, template-only, low-effort channels. Mitigation: varied templates, genuine angle per video, human review, no mass upload.
- **Free-tier fragility:** limits/models change; free Gemini traffic may be used to improve Google products (fine for public facts, don't send private data). The provider chain exists for this reason.
- **Compute:** Kokoro + Whisper need ~2–4 GB RAM. A 1 GB box won't do; use `whisper base` and keep one render at a time.
- **Results:** No tool guarantees views, subs, or income.

## Acceptance criteria (updated)
1. `python -m autotube run-daily --dry-run` produces a valid 1080×1920 MP4 locally, no upload.
2. Same command run twice the same day creates **one** video row.
3. Kill the process mid-render → next `tick` resumes without redoing TTS.
4. Revoked token → job marked FAILED_AUTH, Telegram alert, **no retry loop**.
5. Review mode: nothing goes public until you approve.
6. No secret appears in logs, git history, or the dashboard.
