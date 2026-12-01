# AutoTube AI — Revised Pack (100% free stack)

**What this is:** your original blueprint, reviewed, fixed, and turned into build guides that cost ₹0 in software and API fees.

## Verdict (short)
- The original is a good *process* doc: stages, state machine, idempotency, validation, compliance mindset.
- It is over-engineered (Postgres + Redis + Celery + Beat + React + JWT for 1 user, 1 video/day) and **not actually free** (OpenAI option, paid TTS, VPS).
- It missed a few things that would have broken it in production (OAuth 7-day token expiry, human review step, grounded fact-checking, notifications). See `01`.
- As a portfolio project it's strong (OAuth, FFmpeg, resumable uploads, job state machine, LLM fallback chain). As an income plan, it's not: faceless AI Shorts is a saturated, policy-sensitive niche. Build it to learn and ship; don't count on revenue.

## What changed (one-liners)
| Original | Now |
|---|---|
| Postgres + Redis + Celery + Beat | SQLite + DB-backed job states + one `tick` command run by cron |
| React + Vite dashboard + JWT | FastAPI + Jinja2 + HTMX, single admin login |
| OpenAI / paid TTS | Gemini + Groq + OpenRouter free tiers + Ollama fallback; Kokoro TTS (local) |
| Undefined visuals | Pexels / Pixabay free APIs + local text-card fallback + license log |
| Hand-wavy fact-check | Source-grounded script + verifier pass + stored sources |
| Fully automatic | Review mode first (Telegram approve), auto mode after trust is earned |
| Paid VPS | Oracle Always Free / old PC / Raspberry Pi / GitHub Actions |
| 25 days | ~12–14 days with AI-assisted building |

## Files — read/build in this order
1. `01_BLUEPRINT_REVIEW.md` — full analysis and every fix
2. `02_ARCHITECTURE.md` — final design, folders, DB, states
3. `03_FREE_STACK_AND_API_KEYS.md` — every key, where to get it, limits, fallbacks, `.env.example`
4. `04_PHASE1_FOUNDATION.md`
5. `05_PHASE2_CONTENT_ENGINE.md`
6. `06_PHASE3_VIDEO_ENGINE.md`
7. `07_PHASE4_YOUTUBE_INTEGRATION.md`
8. `08_PHASE5_AUTOMATION.md`
9. `09_PHASE6_DASHBOARD_DEPLOY.md`
10. `10_MASTER_PROMPT_ANTIGRAVITY.md` — paste to your AI coding agent
11. `11_COMPLIANCE_AND_LAUNCH_CHECKLIST.md`

## How to use with an AI coding agent
Put all files in the repo under `/docs`, paste the master prompt, then run one phase at a time. Don't move on until that phase's "Definition of done" passes.

## Facts verified (Dec 1, 2026) vs. things you must re-check
Verified from Google's YouTube API revision history: `videos.insert` has its own quota bucket (default 100 calls/day), the "unverified projects upload as private" rule was reversed on Nov 2, 2026, Shorts thumbnails via API arrived Nov 3, 2026, and `hasPaidProductPlacement` no longer defaults to false (Nov 16, 2026).
**Re-check before relying on them:** free-tier limits and model names of Gemini/Groq/OpenRouter (they change monthly), Pexels limits, Oracle free-tier availability, YouTube monetization policy.
