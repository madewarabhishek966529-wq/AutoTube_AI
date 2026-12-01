# Free Stack & API Keys (₹0)

> Limits and model names change often. Treat numbers as "roughly"; check each dashboard. The code must read model names from `.env`, never hardcode them.

## 1. Keys you need (all free)
| Service | Used for | Get it | Notes |
|---|---|---|---|
| Google AI Studio (Gemini) | Scripts, verifier | aistudio.google.com → Get API key | Free tier, rate-limited per *project*. Free-tier data may be used to improve Google products. Pick a current Flash model shown in AI Studio. |
| Groq | LLM fallback #1 | console.groq.com → API Keys | OpenAI-compatible: `https://api.groq.com/openai/v1` |
| OpenRouter | LLM fallback #2 | openrouter.ai/keys | Use models ending in `:free`. Lower daily caps. |
| Ollama (no key) | LLM fallback #3, offline | ollama.com | Local. Small model (3B–7B) needs ≥8 GB RAM. Slow on CPU, fine as last resort. |
| Pexels | Stock vertical video/photos | pexels.com/api | Instant key. Default ≈200 req/hour. |
| Pixabay | Visual fallback | pixabay.com/api/docs | Free key after login. |
| Google Cloud project | YouTube Data API v3 | console.cloud.google.com | **No billing needed.** OAuth client of type *Desktop app*. |
| Telegram Bot | Alerts + approvals | Telegram → @BotFather → `/newbot` | Get chat id: message the bot, open `https://api.telegram.org/bot<TOKEN>/getUpdates`. |

## 2. Needs no key
- **Topics:** Wikipedia REST API (set a real `User-Agent`), Hacker News Firebase API, public RSS (NASA, ScienceDaily, Space.com, etc. — check each feed's terms; use for *topic discovery*, not copying text).
- **TTS:** Kokoro (Apache-2.0, `pip install kokoro soundfile`, `apt install espeak-ng`). Fallback: Piper. Models download from Hugging Face without a key.
- **Captions:** faster-whisper (MIT) — word timestamps, CPU `int8`.
- **Render:** FFmpeg (`apt install ffmpeg`).
- **Dashboard access:** Tailscale or Cloudflare Tunnel (free tiers).

## 3. LLM provider chain (one client, many base URLs)
```python
# autotube/llm.py  (reference skeleton)
import os, json
from openai import OpenAI

PROVIDERS = [
    ("gemini",     "https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY",     "GEMINI_MODEL"),
    ("groq",       "https://api.groq.com/openai/v1",                           "GROQ_API_KEY",       "GROQ_MODEL"),
    ("openrouter", "https://openrouter.ai/api/v1",                             "OPENROUTER_API_KEY", "OPENROUTER_MODEL"),
    ("ollama",     "http://localhost:11434/v1",                                None,                 "OLLAMA_MODEL"),
]

def chat_json(system: str, user: str, temperature=0.7) -> dict:
    last = None
    for name, base, key_env, model_env in PROVIDERS:
        key = os.getenv(key_env) if key_env else "ollama"
        model = os.getenv(model_env)
        if not key or not model:
            continue
        try:
            c = OpenAI(base_url=base, api_key=key, timeout=90)
            r = c.chat.completions.create(
                model=model, temperature=temperature,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}])
            return json.loads(r.choices[0].message.content)
        except Exception as e:          # rate limit, bad JSON, outage → next provider
            last = e
    raise RuntimeError(f"all LLM providers failed: {last}")
```
Some free models ignore `response_format`; keep a "strip code fences then `json.loads`" fallback and validate with pydantic.

## 4. Hosting (pick one)
| Option | Cost | Pros | Cons |
|---|---|---|---|
| **Old PC / Raspberry Pi 4–5 / mini PC at home** | ₹0 | Fully free, full control | Needs power + internet 24/7 |
| **Oracle Cloud Always Free (ARM VM)** | ₹0 | 24/7, plenty of RAM | Card verification at signup; ARM capacity sometimes unavailable; read their current free-tier rules |
| **GitHub Actions cron** | ₹0 | No server at all | No dashboard; scheduled runs can lag; state must be committed back; heavy-ish for CPU TTS. Good for "headless" mode |
| Personal laptop | ₹0 | Easy | Fails your "unattended" goal; fine for development |

Recommendation: develop on laptop → deploy to whatever 24/7 box you have, with Docker Compose.

## 5. `.env.example`
```
# --- app ---
APP_ENV=dev
ADMIN_PASSWORD_HASH=          # argon2 hash, see phase 6
SESSION_SECRET=               # random 32+ chars
FERNET_KEY=                   # python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"
DATABASE_URL=sqlite:///data/autotube.db
TIMEZONE=Asia/Kolkata
CREATE_TIME=16:30
PUBLISH_TIME=19:00
REVIEW_MODE=true
NICHE=science and space explainers
LANGUAGE=en
# --- llm (set what you have; chain skips empty ones) ---
GEMINI_API_KEY=
GEMINI_MODEL=
GROQ_API_KEY=
GROQ_MODEL=
OPENROUTER_API_KEY=
OPENROUTER_MODEL=
OLLAMA_MODEL=
# --- media ---
PEXELS_API_KEY=
PIXABAY_API_KEY=
TTS_ENGINE=kokoro
KOKORO_VOICE=af_heart
WHISPER_MODEL=base
# --- youtube ---
YT_CLIENT_SECRET_FILE=data/client_secret.json
YT_TOKEN_FILE=data/yt_token.enc
YT_CATEGORY_ID=28
YT_CONTAINS_SYNTHETIC_MEDIA=false
# --- notify ---
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
```
`.gitignore` must include: `.env`, `data/`, `storage/`, `client_secret*.json`, `*.enc`.

## 6. Python deps (requirements.txt)
```
fastapi uvicorn[standard] jinja2 python-multipart itsdangerous
sqlalchemy alembic pydantic-settings
openai httpx feedparser rapidfuzz tenacity
kokoro soundfile numpy faster-whisper pillow
google-api-python-client google-auth-oauthlib google-auth-httplib2
cryptography argon2-cffi pytest
```
Install torch CPU-only to keep the image small: `pip install torch --index-url https://download.pytorch.org/whl/cpu`.
